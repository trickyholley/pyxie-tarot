# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stripe webhook: verifies events, then re-reads the checkout they refer to."""

import json
import uuid
from typing import Any

import stripe
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.billing import events, require_configured
from app.core.billing.web import stripe_errors_as_bad_gateway
from app.core.billing.web.checkout import lock_checkout, sync_checkout
from app.core.billing.web.session import invoice_reference, retrieve_charge_reference
from app.models.checkout import Checkout
from app.models.user import User
from app.schemas.user import LicenceSource


def verify_webhook_payload(signature: str | None, body: bytes) -> dict[str, Any]:
    require_configured(settings.STRIPE_SECRET_KEY, settings.STRIPE_WEBHOOK_SECRET)
    try:
        stripe.Webhook.construct_event(body, signature or "", settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.SignatureVerificationError) as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST) from error
    return json.loads(body)


async def sync_from_webhook(db: AsyncSession, event: dict[str, Any]) -> None:
    """Syncs the checkout an event refers to, treating the event only as a prompt to re-read Stripe. Events for
    anything else on the Stripe account are ignored."""
    stripe_object = event["data"]["object"]
    checkout = await _checkout_for_object(db, stripe_object)
    if checkout is None:
        return

    user = await db.get(User, checkout.user_id)
    await lock_checkout(db, checkout, user)
    is_session = stripe_object["object"] == "checkout.session"
    if is_session and checkout.stripe_session_id is None:
        checkout.stripe_session_id = stripe_object["id"]
    if checkout.stripe_session_id is None or (is_session and stripe_object["id"] != checkout.stripe_session_id):
        raise HTTPException(status.HTTP_409_CONFLICT)

    with stripe_errors_as_bad_gateway():
        await sync_checkout(db, checkout, user, _charge_id(stripe_object))
    await events.record_event(
        db, LicenceSource.STRIPE, event["id"], event["type"], user, {"object_id": stripe_object["id"]}
    )
    await db.commit()


async def _checkout_for_object(db: AsyncSession, stripe_object: dict[str, Any]) -> Checkout | None:
    try:
        return await db.get(Checkout, uuid.UUID(await _checkout_reference(stripe_object)))
    except (TypeError, ValueError):
        return None


async def _checkout_reference(stripe_object: dict[str, Any]) -> str | None:
    match stripe_object["object"]:
        case "checkout.session":
            return stripe_object.get("client_reference_id")
        case "subscription":
            return stripe_object["metadata"].get("checkout_id")
        case "invoice":
            return invoice_reference(stripe_object)
        case "charge" | "dispute":
            with stripe_errors_as_bad_gateway():
                return await retrieve_charge_reference(_charge_id(stripe_object))
    return None


def _charge_id(stripe_object: dict[str, Any]) -> str | None:
    return {"charge": stripe_object["id"], "dispute": stripe_object.get("charge")}.get(stripe_object["object"])
