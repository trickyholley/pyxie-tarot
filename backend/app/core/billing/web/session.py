# SPDX-License-Identifier: AGPL-3.0-or-later
"""Calls to Stripe's Checkout Sessions API, and how a session maps to a `CheckoutStatus`."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import stripe
from fastapi import HTTPException, status

from app.config import settings
from app.core.billing.web import stripe_client
from app.models.checkout import Checkout
from app.schemas.checkout import CheckoutStatus, SupportPath

SESSION_LIFETIME = timedelta(hours=23)
REVERSED_STATUSES = (CheckoutStatus.REFUNDED, CheckoutStatus.DISPUTED)


def price_id(path: SupportPath) -> str | None:
    return settings.STRIPE_MONTHLY_PRICE_ID if path == SupportPath.MONTHLY else settings.STRIPE_PERPETUAL_PRICE_ID


def build_session_params(checkout_id: uuid.UUID, email: str, path: SupportPath) -> dict[str, Any]:
    reference = str(checkout_id)
    is_monthly = path == SupportPath.MONTHLY
    return_url = f"{settings.FRONTEND_APP_URL}/settings/supporter?checkout={reference}"
    return {
        "mode": "subscription" if is_monthly else "payment",
        "managed_payments": {"enabled": True},
        "line_items": [{"price": price_id(path), "quantity": 1}],
        "client_reference_id": reference,
        "subscription_data" if is_monthly else "payment_intent_data": {"metadata": {"checkout_id": reference}},
        "customer_email": email,
        "success_url": return_url,
        "cancel_url": return_url,
        "expires_at": int((datetime.now(UTC) + SESSION_LIFETIME).timestamp()),
    }


async def create_session(checkout: Checkout) -> str:
    session = await stripe_client().v1.checkout.sessions.create_async(
        checkout.session_params, {"idempotency_key": str(checkout.id)}
    )
    return session.id


async def expire_session(session_id: str) -> None:
    await stripe_client().v1.checkout.sessions.expire_async(session_id)


async def retrieve_session(checkout: Checkout, session_id: str) -> stripe.checkout.Session:
    session = await stripe_client().v1.checkout.sessions.retrieve_async(
        session_id, {"expand": ["payment_intent.latest_charge"]}
    )
    if session.client_reference_id != str(checkout.id):
        raise HTTPException(status.HTTP_409_CONFLICT)
    return session


def has_expected_amount(checkout: Checkout, session: stripe.checkout.Session) -> bool:
    return (session.amount_subtotal, session.currency) == (checkout.amount, checkout.currency)


async def session_status(session: stripe.checkout.Session) -> CheckoutStatus:
    if session.status != "complete":
        return CheckoutStatus(session.status)
    payment = session.payment_intent
    if session.payment_status == "paid":
        return await charge_status(payment.latest_charge)
    if payment.status in ("requires_payment_method", "canceled"):
        return CheckoutStatus.FAILED
    return CheckoutStatus.PROCESSING


async def charge_status(charge: stripe.Charge) -> CheckoutStatus:
    if charge.refunded:
        return CheckoutStatus.REFUNDED
    if charge.disputed:
        disputes = await stripe_client().v1.disputes.list_async({"charge": charge.id})
        if any(dispute.status == "lost" for dispute in disputes.data):
            return CheckoutStatus.DISPUTED
    return CheckoutStatus.PAID


async def retrieve_charge_reference(charge_id: str) -> str | None:
    """Finds the checkout a charge belongs to. Only one-time charges carry it themselves; a subscription's is on the
    invoice the charge paid."""
    charge = await stripe_client().v1.charges.retrieve_async(charge_id)
    if "checkout_id" in charge.metadata:
        return charge.metadata["checkout_id"]
    if charge.payment_intent is None:
        return None
    payments = await stripe_client().v1.invoice_payments.list_async(
        {
            "payment": {"type": "payment_intent", "payment_intent": charge.payment_intent},
            "expand": ["data.invoice"],
        }
    )
    return invoice_reference(payments.data[0].invoice.to_dict()) if payments.data else None


def invoice_reference(invoice: dict[str, Any]) -> str | None:
    details = (invoice.get("parent") or {}).get("subscription_details") or {}
    return (details.get("metadata") or {}).get("checkout_id")
