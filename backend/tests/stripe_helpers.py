# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import stripe

from app.config import settings
from app.models.checkout import Checkout

TEST_WEBHOOK_SECRET = "whsec_test"
PERIOD = timedelta(days=30)
CHECKOUTS_URL = "/api/v1/billing/checkouts"
WEBHOOK_URL = "/api/v1/billing/stripe/webhook"


class FakeStripe:
    def __init__(self):
        self.sessions = {}
        self.ids_by_key = {}
        self.create_async = AsyncMock(side_effect=self._create)
        self.retrieve_async = AsyncMock(side_effect=self._retrieve)
        self.expire_async = AsyncMock(side_effect=lambda session_id: self.set(session_id, status="expired", url=None))
        self.charge_metadata = {}
        self.charged_at = int(time.time())
        self.charge_fields = {"refunded": False}
        self.dispute_status = None
        charges = SimpleNamespace(retrieve_async=AsyncMock(side_effect=self._retrieve_charge))
        disputes = SimpleNamespace(list_async=AsyncMock(side_effect=self._list_disputes))
        self.subscriptions = {}
        self.paid_invoices = set()
        self.cancel_async = AsyncMock(side_effect=lambda sub_id: self.subscriptions[sub_id].update(status="canceled"))
        self.create_portal_async = AsyncMock(return_value=SimpleNamespace(url="https://billing.stripe.test/portal"))
        self.v1 = SimpleNamespace(
            checkout=SimpleNamespace(sessions=self),
            charges=charges,
            disputes=disputes,
            subscriptions=SimpleNamespace(
                retrieve_async=AsyncMock(side_effect=self._retrieve_subscription), cancel_async=self.cancel_async
            ),
            invoices=SimpleNamespace(list_async=AsyncMock(side_effect=self._list_paid_invoices)),
            invoice_payments=SimpleNamespace(list_async=AsyncMock(side_effect=self._list_invoice_payments)),
            billing_portal=SimpleNamespace(sessions=SimpleNamespace(create_async=self.create_portal_async)),
        )

    async def _create(self, params, options):
        session_id = self.ids_by_key.setdefault(options["idempotency_key"], f"cs_test_{uuid.uuid4().hex}")
        self.sessions.setdefault(
            session_id,
            {
                "id": session_id,
                "object": "checkout.session",
                "mode": params["mode"],
                "status": "open",
                "payment_status": "unpaid",
                "payment_intent": None,
                "client_reference_id": params["client_reference_id"],
                "amount_subtotal": 200 if params["mode"] == "subscription" else 2500,
                "currency": "usd",
                "url": f"https://checkout.stripe.test/{session_id}",
            },
        )
        return await self._retrieve(session_id)

    async def _retrieve(self, session_id, params=None):
        return stripe.checkout.Session.construct_from(self.sessions[session_id], None)

    async def _retrieve_charge(self, charge_id):
        charge = {"id": charge_id, "metadata": self.charge_metadata, "payment_intent": "pi_test"}
        charge |= {"disputed": False, **self.charge_fields}
        return stripe.Charge.construct_from(charge, None)

    async def _list_disputes(self, params):
        return stripe.ListObject.construct_from({"data": [{"status": self.dispute_status}]}, None)

    async def _retrieve_subscription(self, subscription_id, params=None):
        return stripe.Subscription.construct_from(self.subscriptions[subscription_id], None)

    async def _list_invoice_payments(self, params):
        payments = [
            {"invoice": self.invoice(sub), "payment": {"payment_intent": {"latest_charge": sub["charge"]}}}
            for sub in self.subscriptions.values()
            if "payment" in params or (sub["charge"] and params["invoice"] == sub["latest_invoice"]["id"])
        ]
        return stripe.ListObject.construct_from({"data": payments}, None)

    async def _list_paid_invoices(self, params):
        later = [created for created in self.paid_invoices if created > params["created"]["gt"]]
        return stripe.ListObject.construct_from({"data": [{"created": created} for created in later]}, None)

    @staticmethod
    def invoice(subscription):
        details = {"subscription_details": {"metadata": subscription["metadata"]}}
        return {"id": subscription["latest_invoice"]["id"], "object": "invoice", "parent": details}

    def subscribe(self, checkout, *, starts_at, paid=True, refunded=False, **fields):
        """Puts a completed checkout's subscription in a one-month period from `starts_at`."""
        sub_id = f"sub_{checkout.stripe_session_id}"
        period = {
            "current_period_start": int(starts_at.timestamp()),
            "current_period_end": int((starts_at + PERIOD).timestamp()),
        }
        charge = {"id": "ch_sub", "refunded": refunded, "disputed": self.dispute_status is not None}
        self.subscriptions[sub_id] = {
            "id": sub_id,
            "object": "subscription",
            "status": "active",
            "customer": "cus_test",
            "metadata": {"checkout_id": str(checkout.id)},
            "cancel_at": None,
            "cancel_at_period_end": False,
            "items": {"object": "list", "data": [period]},
            "latest_invoice": {"id": f"in_{period['current_period_start']}", "status": "paid" if paid else "draft"},
            "charge": {**charge, "created": period["current_period_start"]} if paid else None,
            **fields,
        }
        if paid:
            self.paid_invoices.add(period["current_period_start"])
        self.set(checkout.stripe_session_id, status="complete", payment_status="paid", subscription=sub_id, url=None)
        return self.subscriptions[sub_id]

    def set(self, session_id, **fields):
        self.sessions[session_id].update(fields)

    def complete(self, session_id, *, payment_status="paid", intent_status="succeeded", refunded=False):
        charge = {"id": "ch_test", "object": "charge", "refunded": refunded, "created": self.charged_at}
        charge["disputed"] = self.dispute_status is not None
        intent = {"id": f"pi_{session_id}", "status": intent_status, "latest_charge": charge}
        self.set(session_id, status="complete", payment_status=payment_status, payment_intent=intent, url=None)


@pytest.fixture
def fake_stripe(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "STRIPE_PERPETUAL_PRICE_ID", "price_test")
    monkeypatch.setattr(settings, "STRIPE_MONTHLY_PRICE_ID", "price_monthly")
    fake = FakeStripe()
    monkeypatch.setattr("app.core.billing.web.session.stripe_client", lambda: fake)
    monkeypatch.setattr("app.core.billing.web.subscription.stripe_client", lambda: fake)
    return fake


@pytest.fixture
async def buyer(client, make_user, auth_headers, fake_stripe):
    user = await make_user()
    headers = auth_headers(user)

    async def start(checkout_id=None, path="perpetual"):
        body = {"id": str(checkout_id or uuid.uuid4()), "path": path}
        return await client.post(CHECKOUTS_URL, json=body, headers=headers)

    async def read(checkout_id):
        return await client.get(f"{CHECKOUTS_URL}/{checkout_id}", headers=headers)

    user.start, user.read, user.headers = start, read, headers
    return user


@pytest.fixture
async def checkout(buyer, db_session):
    response = await buyer.start()
    return await db_session.get(Checkout, uuid.UUID(response.json()["id"]))


async def post_event(client, event_type, stripe_object, *, event_id=None, secret=TEST_WEBHOOK_SECRET):
    event = {"id": event_id or f"evt_{uuid.uuid4().hex}", "object": "event", "type": event_type}
    body = json.dumps({**event, "data": {"object": stripe_object}})
    timestamp = int(time.time())
    signature = hmac.new(secret.encode(), f"{timestamp}.{body}".encode(), hashlib.sha256).hexdigest()
    return await client.post(WEBHOOK_URL, content=body, headers={"Stripe-Signature": f"t={timestamp},v1={signature}"})
