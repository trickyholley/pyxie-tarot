# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import hmac
import json
import time
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import stripe

from app.config import settings
from app.models.checkout import Checkout

TEST_WEBHOOK_SECRET = "whsec_test"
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
        self.dispute_status = None
        charges = SimpleNamespace(retrieve_async=AsyncMock(side_effect=self._retrieve_charge))
        disputes = SimpleNamespace(list_async=AsyncMock(side_effect=self._list_disputes))
        self.v1 = SimpleNamespace(checkout=SimpleNamespace(sessions=self), charges=charges, disputes=disputes)

    async def _create(self, params, options):
        session_id = self.ids_by_key.setdefault(options["idempotency_key"], f"cs_test_{uuid.uuid4().hex}")
        self.sessions.setdefault(
            session_id,
            {
                "id": session_id,
                "object": "checkout.session",
                "status": "open",
                "payment_status": "unpaid",
                "payment_intent": None,
                "client_reference_id": params["client_reference_id"],
                "amount_subtotal": 2500,
                "currency": "usd",
                "url": f"https://checkout.stripe.test/{session_id}",
            },
        )
        return await self._retrieve(session_id)

    async def _retrieve(self, session_id, params=None):
        return stripe.checkout.Session.construct_from(self.sessions[session_id], None)

    async def _retrieve_charge(self, charge_id):
        return stripe.Charge.construct_from({"id": charge_id, "metadata": self.charge_metadata}, None)

    async def _list_disputes(self, params):
        return stripe.ListObject.construct_from({"data": [{"status": self.dispute_status}]}, None)

    def set(self, session_id, **fields):
        self.sessions[session_id].update(fields)

    def complete(self, session_id, *, payment_status="paid", intent_status="succeeded", refunded=False):
        charge = {"id": "ch_test", "object": "charge", "refunded": refunded, "created": int(time.time())}
        charge["disputed"] = self.dispute_status is not None
        intent = {"id": f"pi_{session_id}", "status": intent_status, "latest_charge": charge}
        self.set(session_id, status="complete", payment_status=payment_status, payment_intent=intent, url=None)


@pytest.fixture
def fake_stripe(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "STRIPE_PERPETUAL_PRICE_ID", "price_test")
    fake = FakeStripe()
    monkeypatch.setattr("app.core.billing.web.session.stripe_client", lambda: fake)
    return fake


@pytest.fixture
async def buyer(client, make_user, auth_headers, fake_stripe):
    user = await make_user()
    headers = auth_headers(user)

    async def start(checkout_id=None):
        return await client.post(CHECKOUTS_URL, json={"id": str(checkout_id or uuid.uuid4())}, headers=headers)

    async def read(checkout_id):
        return await client.get(f"{CHECKOUTS_URL}/{checkout_id}", headers=headers)

    user.start, user.read = start, read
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
