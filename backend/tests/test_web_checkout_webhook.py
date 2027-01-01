# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stripe webhooks for web checkout: grants, refunds, disputes, and events that arrive late, early or twice."""

import uuid

import pytest
from sqlalchemy import func, select

from app.models.billing_event import BillingEvent
from app.schemas.user import Licence, LicenceSource
from tests.factories import user_row
from tests.stripe_helpers import post_event


async def test_a_duplicate_webhook_grants_the_licence_once(client, buyer, checkout, fake_stripe, db_session):
    fake_stripe.complete(checkout.stripe_session_id)
    session = fake_stripe.sessions[checkout.stripe_session_id]

    for _ in range(2):
        response = await post_event(client, "checkout.session.completed", session, event_id="evt_duplicate")
        assert response.status_code == 204

    user = await user_row(db_session, buyer.id)
    assert (user.licence, user.licence_source) == (Licence.PERPETUAL, LicenceSource.STRIPE)
    assert user.arcana_step == 1
    count = select(func.count()).select_from(BillingEvent).where(BillingEvent.event_id == "evt_duplicate")
    assert await db_session.scalar(count) == 1


async def test_a_late_older_webhook_does_not_undo_a_purchase(client, buyer, checkout, fake_stripe, db_session):
    stale = dict(fake_stripe.sessions[checkout.stripe_session_id])
    fake_stripe.complete(checkout.stripe_session_id)
    await post_event(client, "checkout.session.completed", fake_stripe.sessions[checkout.stripe_session_id])

    await post_event(client, "checkout.session.async_payment_failed", stale)

    assert checkout.status == "paid"
    assert (await user_row(db_session, buyer.id)).licence is Licence.PERPETUAL


async def test_a_webhook_arriving_before_the_session_id_is_saved_attaches_it(
    client, buyer, checkout, fake_stripe, db_session
):
    session_id = checkout.stripe_session_id
    checkout.stripe_session_id = None
    await db_session.commit()
    fake_stripe.complete(session_id)

    response = await post_event(client, "checkout.session.completed", fake_stripe.sessions[session_id])

    assert response.status_code == 204
    assert (checkout.stripe_session_id, checkout.status) == (session_id, "paid")


async def test_a_payment_that_succeeds_after_failing_is_recorded(client, buyer, checkout, fake_stripe):
    session_id = checkout.stripe_session_id
    fake_stripe.complete(session_id, payment_status="unpaid", intent_status="requires_payment_method")
    await post_event(client, "checkout.session.async_payment_failed", fake_stripe.sessions[session_id])
    assert checkout.status == "failed"
    fake_stripe.complete(session_id)

    await post_event(client, "checkout.session.async_payment_succeeded", fake_stripe.sessions[session_id])

    assert checkout.status == "paid"


@pytest.mark.parametrize(("step_before", "step_owned"), [(0, 1), (1, 1), (2, 2)])
async def test_a_refund_revokes_the_licence_and_restores_the_step(
    client, buyer, checkout, fake_stripe, db_session, step_before, step_owned
):
    buyer.arcana_months_banked = step_before
    await db_session.commit()
    fake_stripe.complete(checkout.stripe_session_id)
    await buyer.read(checkout.id)
    assert buyer.arcana_step == step_owned
    fake_stripe.complete(checkout.stripe_session_id, refunded=True)
    fake_stripe.charge_metadata = {"checkout_id": str(checkout.id)}
    charge = {"id": "ch_test", "object": "charge"}

    assert (await post_event(client, "charge.refunded", charge)).status_code == 204

    assert checkout.status == "refunded"
    user = await user_row(db_session, buyer.id)
    assert (user.licence, user.arcana_step) == (Licence.NONE, step_before)


@pytest.mark.parametrize(
    ("dispute_status", "expected", "expected_licence"),
    [
        ("under_review", "paid", Licence.PERPETUAL),
        ("won", "paid", Licence.PERPETUAL),
        ("lost", "disputed", Licence.NONE),
    ],
)
async def test_only_a_lost_dispute_revokes_the_licence(
    client, buyer, checkout, fake_stripe, db_session, dispute_status, expected, expected_licence
):
    fake_stripe.complete(checkout.stripe_session_id)
    await buyer.read(checkout.id)
    fake_stripe.dispute_status = dispute_status
    fake_stripe.charge_metadata = {"checkout_id": str(checkout.id)}
    fake_stripe.complete(checkout.stripe_session_id)
    dispute = {"id": "dp_test", "object": "dispute", "charge": "ch_test"}

    assert (await post_event(client, "charge.dispute.closed", dispute)).status_code == 204
    await buyer.read(checkout.id)

    assert checkout.status == expected
    assert (await user_row(db_session, buyer.id)).licence is expected_licence


async def test_webhook_ignores_a_dispute_on_an_unrelated_charge(client, fake_stripe):
    dispute = {"id": "dp_test", "object": "dispute", "charge": "ch_other"}

    assert (await post_event(client, "charge.dispute.closed", dispute)).status_code == 204


async def test_webhook_rejects_a_session_that_is_not_the_stored_one(client, buyer, checkout, fake_stripe):
    session = {**fake_stripe.sessions[checkout.stripe_session_id], "id": "cs_other"}

    assert (await post_event(client, "checkout.session.completed", session)).status_code == 409


async def test_webhook_rejects_a_bad_signature(client, fake_stripe):
    assert (await post_event(client, "checkout.session.completed", {}, secret="whsec_wrong")).status_code == 400


@pytest.mark.parametrize("reference", [None, "not-a-uuid", str(uuid.uuid4())])
async def test_webhook_ignores_sessions_it_did_not_create(client, fake_stripe, reference):
    session = {"id": "cs_foreign", "object": "checkout.session", "client_reference_id": reference}

    assert (await post_event(client, "checkout.session.completed", session)).status_code == 204
