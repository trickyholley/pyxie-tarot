# SPDX-License-Identifier: AGPL-3.0-or-later
"""Monthly web subscriptions: applies a Stripe subscription's current state to the subscriber's licence."""

from datetime import UTC, datetime

import stripe
from fastapi import HTTPException, status

from app.config import settings
from app.core.billing import licence
from app.core.billing.web import stripe_client, stripe_errors_as_bad_gateway
from app.core.billing.web.session import REVERSED_STATUSES, charge_status
from app.models.user import User
from app.schemas.checkout import CheckoutStatus
from app.schemas.user import Licence, LicenceSource

_ENDED_STATUSES = ("canceled", "incomplete_expired")


async def sync_subscription(user: User, subscription_id: str, charge_id: str | None = None) -> CheckoutStatus:
    """Applies the subscription's current state to the user, whose row the caller has locked. A refund or lost
    dispute on the latest payment, or on `charge_id` if an event named one, ends the subscription and takes the
    licence back."""
    subscription = await stripe_client().v1.subscriptions.retrieve_async(
        subscription_id, {"expand": ["latest_invoice"]}
    )
    is_backing = _is_backing(user, subscription_id)
    charges = [await _latest_charge(subscription.latest_invoice)]
    if charge_id is not None:
        charges.append(await stripe_client().v1.charges.retrieve_async(charge_id))
    for charge in filter(None, charges):
        payment_status = await charge_status(charge)
        if payment_status in REVERSED_STATUSES:
            if is_backing:
                licence.revoke_paid_months(user, 1 + await _payments_after(subscription_id, charge))
            await cancel_subscription(subscription_id)
            _forget_subscription(user, subscription_id)
            return payment_status

    if subscription.status in _ENDED_STATUSES:
        if is_backing:
            licence.end_subscription(user)
        _forget_subscription(user, subscription_id)
        return CheckoutStatus.ENDED if subscription.status == "canceled" else CheckoutStatus.FAILED

    user.stripe_subscription_id = subscription_id
    if subscription.status == "incomplete":
        return CheckoutStatus.PROCESSING
    if not user.licence_is_permanent:
        _extend_licence(user, subscription, is_backing)
    return CheckoutStatus.PAID


async def cancel_subscription(subscription_id: str) -> None:
    """Stops a subscription from billing again, without a refund. Does nothing if it has already ended."""
    subscriptions = stripe_client().v1.subscriptions
    subscription = await subscriptions.retrieve_async(subscription_id)
    if subscription.status not in _ENDED_STATUSES:
        await subscriptions.cancel_async(subscription_id)


async def create_portal_url(user: User) -> str:
    """Opens Stripe's page for cancelling the user's own subscription or changing how they pay for it."""
    if user.stripe_subscription_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    with stripe_errors_as_bad_gateway():
        subscription = await stripe_client().v1.subscriptions.retrieve_async(user.stripe_subscription_id)
        return_url = f"{settings.FRONTEND_APP_URL}/settings/supporter?managed={subscription.metadata['checkout_id']}"
        portal = await stripe_client().v1.billing_portal.sessions.create_async(
            {"customer": subscription.customer, "return_url": return_url}
        )
    return portal.url


async def _latest_charge(invoice: stripe.Invoice) -> stripe.Charge | None:
    payments = await stripe_client().v1.invoice_payments.list_async(
        {"invoice": invoice.id, "status": "paid", "expand": ["data.payment.payment_intent.latest_charge"]}
    )
    return payments.data[0].payment.payment_intent.latest_charge if payments.data else None


async def _payments_after(subscription_id: str, charge: stripe.Charge) -> int:
    invoices = await stripe_client().v1.invoices.list_async(
        {"subscription": subscription_id, "status": "paid", "created": {"gt": charge.created}, "limit": 100}
    )
    return len(invoices.data)


def _is_backing(user: User, subscription_id: str) -> bool:
    return (
        user.licence is Licence.SUBSCRIPTION
        and user.licence_source is LicenceSource.STRIPE
        and user.stripe_subscription_id == subscription_id
    )


def _forget_subscription(user: User, subscription_id: str) -> None:
    if user.stripe_subscription_id == subscription_id:
        user.stripe_subscription_id = None


def _extend_licence(user: User, subscription: stripe.Subscription, is_backing: bool) -> None:
    if subscription.latest_invoice.status == "paid":
        expires_at = datetime.fromtimestamp(subscription["items"].data[0].current_period_end, UTC)
        if not is_backing or user.licence_expires_at < expires_at:
            licence.pay_for_month(user, LicenceSource.STRIPE, expires_at)
    if _is_backing(user, subscription.id):
        user.licence_cancels_at_period_end = subscription.cancel_at_period_end or subscription.cancel_at is not None
