# SPDX-License-Identifier: AGPL-3.0-or-later
"""One-time web purchases: starts a Stripe checkout and applies its outcome to the buyer's licence."""

import uuid
from datetime import UTC, datetime

import stripe
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.billing import licence, require_configured
from app.core.billing.web import PERPETUAL_AMOUNT, PERPETUAL_CURRENCY, stripe_errors_as_bad_gateway
from app.core.billing.web.session import (
    build_session_params,
    create_session,
    expire_session,
    has_expected_amount,
    retrieve_session,
    session_status,
)
from app.models.checkout import Checkout
from app.models.user import User
from app.schemas.checkout import CheckoutRead, CheckoutStatus
from app.schemas.user import Licence, LicenceSource

_UNFINISHED = (CheckoutStatus.OPEN, CheckoutStatus.PROCESSING, CheckoutStatus.PAID)
_REVERSED = (CheckoutStatus.REFUNDED, CheckoutStatus.DISPUTED)


async def start_checkout(db: AsyncSession, user: User, checkout_id: uuid.UUID) -> CheckoutRead:
    """Starts a checkout, or resumes it if the client is retrying `checkout_id`. A new one replaces any the user
    left open. If an earlier payment is still processing, that checkout is returned instead, and if they already have
    a permanent licence it's refused with 409."""
    require_configured(settings.STRIPE_SECRET_KEY, settings.STRIPE_PERPETUAL_PRICE_ID)
    await db.refresh(user, with_for_update=True)
    checkout = await db.get(Checkout, checkout_id)
    if checkout is None:
        processing = await _settle_earlier_checkouts(db, user)
        if processing is not None:
            await db.commit()
            return CheckoutRead(id=processing.id, status=processing.status)
        if user.licence_is_permanent:
            await db.commit()
            raise HTTPException(status.HTTP_409_CONFLICT)
        checkout = Checkout(
            id=checkout_id,
            user_id=user.id,
            status=CheckoutStatus.OPEN,
            amount=PERPETUAL_AMOUNT,
            currency=PERPETUAL_CURRENCY,
            session_params=build_session_params(checkout_id, user.email),
        )
        db.add(checkout)
    await db.commit()
    return await read_checkout(db, user, checkout_id)


async def read_checkout(db: AsyncSession, user: User, checkout_id: uuid.UUID) -> CheckoutRead:
    """Returns the user's own checkout, refreshed from Stripe first."""
    checkout = await db.scalar(select(Checkout).where(Checkout.id == checkout_id, Checkout.user_id == user.id))
    if checkout is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    with stripe_errors_as_bad_gateway():
        url = await sync_checkout(db, checkout, user)
    await db.commit()
    return CheckoutRead(id=checkout.id, status=checkout.status, url=url)


async def sync_checkout(db: AsyncSession, checkout: Checkout, user: User) -> str | None:
    """Applies the Stripe session's current state and returns its URL while payable. The user's row stays locked
    from before the read, so a slower, older read can't overwrite a newer one. The caller commits."""
    await lock_checkout(db, checkout, user)
    if checkout.stripe_session_id is None:
        if checkout.status != CheckoutStatus.OPEN:
            return None
        if checkout.session_params["expires_at"] <= datetime.now(UTC).timestamp():
            checkout.status = CheckoutStatus.EXPIRED
            return None
        try:
            checkout.stripe_session_id = await create_session(checkout)
        except stripe.InvalidRequestError:
            checkout.status = CheckoutStatus.FAILED
            return None
        await db.commit()
        await lock_checkout(db, checkout, user)

    session = await retrieve_session(checkout, checkout.stripe_session_id)
    if not has_expected_amount(checkout, session):
        if session.status == "complete":
            raise HTTPException(status.HTTP_409_CONFLICT)
        if session.status == "open":
            await expire_session(session.id)
        checkout.status = CheckoutStatus.FAILED
        return None
    _apply_status(checkout, user, await session_status(session), session.payment_intent)
    return session.url


async def lock_checkout(db: AsyncSession, checkout: Checkout, user: User) -> None:
    await db.refresh(user, with_for_update=True)
    await db.refresh(checkout)


def _apply_status(
    checkout: Checkout, user: User, current: CheckoutStatus, payment: stripe.PaymentIntent | None
) -> None:
    if current == CheckoutStatus.PAID and not user.licence_is_permanent:
        licence.grant_perpetual(user, LicenceSource.STRIPE, payment.id)
    elif (
        current in _REVERSED
        and user.licence is Licence.PERPETUAL
        and user.licence_source is LicenceSource.STRIPE
        and user.perpetual_purchase_id == payment.id
    ):
        licence.revoke_licence(user, datetime.fromtimestamp(payment.latest_charge.created, UTC))
    checkout.status = current


async def _settle_earlier_checkouts(db: AsyncSession, user: User) -> Checkout | None:
    """Syncs the user's earlier checkouts, restoring a paid licence they've lost and expiring any still open. Returns
    one whose payment is processing, if any."""
    unfinished = await db.scalars(select(Checkout).where(Checkout.user_id == user.id, Checkout.status.in_(_UNFINISHED)))
    with stripe_errors_as_bad_gateway():
        for checkout in unfinished.all():
            await sync_checkout(db, checkout, user)
            if checkout.status == CheckoutStatus.PROCESSING:
                return checkout
            if checkout.status == CheckoutStatus.OPEN:
                await expire_session(checkout.stripe_session_id)
                checkout.status = CheckoutStatus.EXPIRED
    return None
