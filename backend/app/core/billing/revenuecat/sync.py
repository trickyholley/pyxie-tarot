# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pulls a user's licence from RevenueCat's REST API v2, for purchases whose webhook never arrived."""

import asyncio
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.billing import events, licence, require_configured
from app.core.billing.revenuecat import (
    LICENCE_ENTITLEMENT,
    PAYMENT_EVENTS,
    from_milliseconds,
    licence_source,
    subscription_id,
)
from app.models.billing_event import BillingEvent
from app.models.user import User
from app.schemas.user import Licence, LicenceSource

REVENUECAT_API_URL = "https://api.revenuecat.com/v2"
SYNC_EVENT_TYPE = "SYNC"


async def fetch_customer(app_user_id: str) -> dict[str, list[dict[str, Any]]]:
    require_configured(settings.REVENUECAT_SECRET_API_KEY, settings.REVENUECAT_PROJECT_ID)

    customer_url = f"{REVENUECAT_API_URL}/projects/{settings.REVENUECAT_PROJECT_ID}/customers/{app_user_id}"
    headers = {"Authorization": f"Bearer {settings.REVENUECAT_SECRET_API_KEY}"}
    try:
        async with httpx.AsyncClient(timeout=10, headers=headers) as client:
            subscriptions, purchases = await asyncio.gather(
                _list(client, f"{customer_url}/subscriptions"), _list(client, f"{customer_url}/purchases")
            )
    except httpx.HTTPError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY) from error
    return {"subscriptions": subscriptions, "purchases": purchases}


async def _list(client: httpx.AsyncClient, url: str) -> list[dict[str, Any]]:
    response = await client.get(url)
    if response.status_code == status.HTTP_404_NOT_FOUND:
        return []
    response.raise_for_status()
    return response.json()["items"]


async def sync_from_revenuecat(db: AsyncSession, user: User) -> None:
    """Grants what RevenueCat says this user is entitled to but the backend is missing; never revokes."""
    await db.refresh(user, with_for_update=True)
    customer = await fetch_customer(str(user.id))
    purchase = _licence_item(customer["purchases"], lambda item: item["status"] == "owned")
    subscription = _licence_item(customer["subscriptions"], lambda item: item["gives_access"])
    item = purchase or subscription
    if item is None:
        return

    source = licence_source(item["store"])
    await events.record_event(db, source, None, SYNC_EVENT_TYPE, user, customer)
    if purchase is not None:
        if not user.licence_is_permanent:
            licence.grant_perpetual(user, source, purchase["store_purchase_identifier"])
    else:
        await _sync_subscription(db, user, source, item)
    await db.commit()


def _licence_item(items: list[dict[str, Any]], is_current: Callable[[dict], bool]) -> dict[str, Any] | None:
    return next(
        (
            item
            for item in items
            if is_current(item)
            and licence_source(item["store"]) is not None
            and any(entitlement["lookup_key"] == LICENCE_ENTITLEMENT for entitlement in item["entitlements"]["items"])
        ),
        None,
    )


async def _sync_subscription(db: AsyncSession, user: User, source: LicenceSource, subscription: dict[str, Any]) -> None:
    if user.licence_is_permanent:
        return
    expires_at = from_milliseconds(subscription["ends_at"])
    backed_here = user.licence is Licence.SUBSCRIPTION and user.licence_source is source
    if user.licence_is_active and not backed_here:
        return
    if backed_here and user.licence_expires_at is not None and user.licence_expires_at >= expires_at:
        return
    if not backed_here:
        user.set_subscription_id(source, subscription_id(subscription["store_subscription_identifier"]))
    if await _is_month_counted(db, user, source, subscription["ends_at"]):
        licence.set_subscription(user, source, expires_at)
    else:
        licence.pay_for_month(user, source, expires_at)
    user.licence_cancels_at_period_end = subscription["auto_renewal_status"] == "will_not_renew"


async def _is_month_counted(db: AsyncSession, user: User, source: LicenceSource, expires_at_ms: int) -> bool:
    """Whether a webhook already reported the payment for the month ending then. The licence alone can't tell, since
    refunding a perpetual one leaves the subscription's access to be restored here."""
    counted = select(BillingEvent.id).where(
        BillingEvent.user_id == user.id,
        BillingEvent.source == source,
        BillingEvent.event_type.in_(PAYMENT_EVENTS),
        BillingEvent.payload["event"]["expiration_at_ms"].astext == str(expires_at_ms),
    )
    return await db.scalar(counted.limit(1)) is not None
