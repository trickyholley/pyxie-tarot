# SPDX-License-Identifier: AGPL-3.0-or-later
"""Starting, retrying and reading web checkouts, with Stripe faked."""

import uuid

import pytest
import stripe

from app.core.billing.licence import grant_comp, revoke_comp
from app.schemas.user import Licence, LicenceSource
from tests.factories import user_row
from tests.stripe_helpers import CHECKOUTS_URL


async def test_starting_a_checkout_creates_a_managed_payments_session(buyer, fake_stripe):
    checkout_id = uuid.uuid4()

    response = await buyer.start(checkout_id)

    assert response.status_code == 200
    assert response.json()["status"] == "open"
    assert response.json()["url"].startswith("https://checkout.stripe.test/")
    params, options = fake_stripe.create_async.await_args.args
    assert params["managed_payments"] == {"enabled": True}
    assert params["mode"] == "payment"
    assert params["line_items"] == [{"price": "price_test", "quantity": 1}]
    assert options == {"idempotency_key": str(checkout_id)}


async def test_retrying_after_a_timeout_sends_stripe_the_same_request(buyer, fake_stripe):
    checkout_id = uuid.uuid4()
    working_create = fake_stripe.create_async.side_effect
    fake_stripe.create_async.side_effect = stripe.APIConnectionError("timeout")
    assert (await buyer.start(checkout_id)).status_code == 502
    fake_stripe.create_async.side_effect = working_create

    response = await buyer.start(checkout_id)

    assert response.json()["status"] == "open"
    first, second = fake_stripe.create_async.await_args_list
    assert first == second


async def test_retrying_a_paid_checkout_returns_it_instead_of_starting_another(buyer, checkout, fake_stripe):
    fake_stripe.complete(checkout.stripe_session_id)

    response = await buyer.start(checkout.id)

    assert response.json() == {"id": str(checkout.id), "path": "perpetual", "status": "paid", "url": None}
    assert fake_stripe.create_async.await_count == 1


async def test_starting_a_checkout_expires_the_previous_open_one(buyer, checkout, fake_stripe):
    response = await buyer.start()

    assert response.json()["status"] == "open"
    fake_stripe.expire_async.assert_awaited_once_with(checkout.stripe_session_id)
    assert checkout.status == "expired"


@pytest.mark.parametrize(("payment_status", "expected_code"), [("paid", 409), ("unpaid", 200)])
async def test_a_second_purchase_is_not_started_once_paid_or_processing(
    buyer, checkout, fake_stripe, payment_status, expected_code
):
    fake_stripe.complete(checkout.stripe_session_id, payment_status=payment_status, intent_status="processing")

    response = await buyer.start()

    assert response.status_code == expected_code
    assert fake_stripe.create_async.await_count == 1
    if expected_code == 200:
        assert response.json() == {"id": str(checkout.id), "path": "perpetual", "status": "processing", "url": None}


async def test_a_checkout_stripe_rejects_is_marked_failed(buyer, fake_stripe):
    fake_stripe.create_async.side_effect = stripe.InvalidRequestError("rejected", "price")

    assert (await buyer.start()).json()["status"] == "failed"


async def test_a_session_with_the_wrong_amount_fails_without_blocking_the_next(buyer, checkout, fake_stripe):
    fake_stripe.set(checkout.stripe_session_id, amount_subtotal=1)

    response = await buyer.start(checkout.id)

    assert response.json() == {"id": str(checkout.id), "path": "perpetual", "status": "failed", "url": None}
    fake_stripe.expire_async.assert_awaited_once_with(checkout.stripe_session_id)
    assert (await buyer.start()).json()["status"] == "open"


async def test_a_payment_made_while_comped_is_restored_after_the_comp_ends(buyer, checkout, fake_stripe, db_session):
    grant_comp(buyer)
    fake_stripe.complete(checkout.stripe_session_id)
    await buyer.read(checkout.id)
    revoke_comp(buyer)
    await db_session.commit()

    response = await buyer.start()

    assert response.status_code == 409
    assert fake_stripe.create_async.await_count == 1
    user = await user_row(db_session, buyer.id)
    assert (user.licence, user.licence_source) == (Licence.PERPETUAL, LicenceSource.STRIPE)


async def test_a_checkout_is_only_visible_to_its_buyer(client, checkout, make_user, auth_headers):
    headers = auth_headers(await make_user())

    assert (await client.get(f"{CHECKOUTS_URL}/{checkout.id}", headers=headers)).status_code == 404
    assert (await client.post(CHECKOUTS_URL, json={"id": str(checkout.id)}, headers=headers)).status_code == 404
    assert (await client.get(f"{CHECKOUTS_URL}/{checkout.id}")).status_code == 401


@pytest.mark.parametrize(
    ("intent_status", "expected"), [("processing", "processing"), ("requires_payment_method", "failed")]
)
async def test_an_unpaid_checkout_reports_its_state_without_granting_a_licence(
    buyer, checkout, fake_stripe, db_session, intent_status, expected
):
    fake_stripe.complete(checkout.stripe_session_id, payment_status="unpaid", intent_status=intent_status)

    assert (await buyer.read(checkout.id)).json()["status"] == expected
    assert (await user_row(db_session, buyer.id)).licence is Licence.NONE


@pytest.mark.parametrize("dispute_status", [None, "lost"])
async def test_reversing_another_payment_keeps_the_licence(buyer, checkout, fake_stripe, db_session, dispute_status):
    fake_stripe.complete(checkout.stripe_session_id)
    await buyer.read(checkout.id)
    buyer.perpetual_purchase_id = "pi_other"
    await db_session.commit()
    fake_stripe.dispute_status = dispute_status
    fake_stripe.complete(checkout.stripe_session_id, refunded=dispute_status is None)

    await buyer.read(checkout.id)

    assert (await user_row(db_session, buyer.id)).licence is Licence.PERPETUAL
