# SPDX-License-Identifier: AGPL-3.0-or-later
"""Web purchases: starts a Stripe checkout and applies its outcome to the buyer's licence."""

import uuid
from datetime import UTC, datetime

import stripe
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.billing import licence, require_configured
from app.core.billing.web import AMOUNTS, CURRENCY, stripe_errors_as_bad_gateway
from app.core.billing.web.session import (
    REVERSED_STATUSES,
    build_session_params,
    create_session,
    expire_session,
    has_expected_amount,
    price_id,
    retrieve_session,
    session_status,
)
from app.core.billing.web.subscription import cancel_subscription, sync_subscription
from app.models.checkout import Checkout
from app.models.user import User
from app.schemas.checkout import CheckoutRead, CheckoutStatus, SupportPath
from app.schemas.user import Licence, LicenceSource

_UNFINISHED = (CheckoutStatus.OPEN, CheckoutStatus.PROCESSING, CheckoutStatus.PAID)


async def start_checkout(db: AsyncSession, user: User, checkout_id: uuid.UUID, path: SupportPath) -> CheckoutRead:
    """Starts a checkout, or resumes it if the client is retrying `checkout_id`. A new one replaces any the user
    left open. If an earlier payment is still processing, that checkout is returned instead, and if they already have
    a permanent licence, or want a second subscription, it's refused with 409."""
    require_configured(settings.STRIPE_SECRET_KEY, price_id(path))
    await db.refresh(user, with_for_update=True)
    checkout = await db.get(Checkout, checkout_id)
    if checkout is None:
        processing = await settle_checkouts(db, user)
        if processing is not None:
            await db.commit()
            return CheckoutRead(id=processing.id, path=processing.path, status=processing.status)
        is_subscribed = user.licence_is_active or user.stripe_subscription_id is not None
        if user.licence_is_permanent or (path == SupportPath.MONTHLY and is_subscribed):
            await db.commit()
            raise HTTPException(status.HTTP_409_CONFLICT)
        checkout = Checkout(
            id=checkout_id,
            user_id=user.id,
            status=CheckoutStatus.OPEN,
            amount=AMOUNTS[path],
            currency=CURRENCY,
            session_params=build_session_params(checkout_id, user.email, path),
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
    return CheckoutRead(id=checkout.id, path=checkout.path, status=checkout.status, url=url)


async def sync_checkout(db: AsyncSession, checkout: Checkout, user: User, charge_id: str | None = None) -> str | None:
    """Applies the Stripe session's current state and returns its URL while payable. The user's row stays locked
    from before the read, so a slower, older read can't overwrite a newer one. A permanent licence is saved before
    cancelling the subscription it replaces, so a failure there can't lose it. The caller commits."""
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
    if checkout.path == SupportPath.MONTHLY and session.status == "complete":
        current = await sync_subscription(user, session.subscription, charge_id)
        # A reversal ends the subscription too, but stays the reason it ended.
        if current != CheckoutStatus.ENDED or checkout.status not in REVERSED_STATUSES:
            checkout.status = current
    else:
        _apply_status(checkout, user, await session_status(session), session.payment_intent)
    if user.licence_is_permanent and user.stripe_subscription_id is not None:
        await db.commit()
        await cancel_subscription(user.stripe_subscription_id)
        user.stripe_subscription_id = None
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
        current in REVERSED_STATUSES
        and user.licence is Licence.PERPETUAL
        and user.licence_source is LicenceSource.STRIPE
        and user.perpetual_purchase_id == payment.id
    ):
        licence.revoke_perpetual(user, datetime.fromtimestamp(payment.latest_charge.created, UTC))
    checkout.status = current


async def settle_checkouts(db: AsyncSession, user: User) -> Checkout | None:
    """Syncs the user's existing checkouts, restoring a paid licence they've lost and expiring any still open. Returns
    one whose payment is processing, if any."""
    unfinished = await db.scalars(select(Checkout).where(Checkout.user_id == user.id, Checkout.status.in_(_UNFINISHED)))
    processing = None
    with stripe_errors_as_bad_gateway():
        for checkout in unfinished.all():
            await sync_checkout(db, checkout, user)
            if checkout.status == CheckoutStatus.PROCESSING:
                processing = checkout
            elif checkout.status == CheckoutStatus.OPEN:
                await expire_session(checkout.stripe_session_id)
                checkout.status = CheckoutStatus.EXPIRED
    return processing
