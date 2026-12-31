# SPDX-License-Identifier: AGPL-3.0-or-later
"""Monthly web subscriptions, from subscribing to renewing, cancelling and refunding, with Stripe faked."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import stripe

from app.core.account_deletion import delete_user_and_photos
from app.models.checkout import Checkout
from app.schemas.user import Licence, LicenceSource
from tests.factories import user_row
from tests.stripe_helpers import PERIOD, post_event

NOW = datetime.now(UTC).replace(microsecond=0)
PORTAL_URL = "/api/v1/billing/portal"


@pytest.fixture
async def subscribed(buyer, fake_stripe, db_session):
    response = await buyer.start(path="monthly")
    checkout = await db_session.get(Checkout, uuid.UUID(response.json()["id"]))
    fake_stripe.subscribe(checkout, starts_at=NOW)
    await buyer.read(checkout.id)
    return checkout


async def test_subscribing_grants_the_licence_until_the_period_ends(buyer, subscribed, fake_stripe, db_session):
    params, _ = fake_stripe.create_async.await_args.args
    assert params["mode"] == "subscription"
    assert params["line_items"] == [{"price": "price_monthly", "quantity": 1}]
    assert params["subscription_data"] == {"metadata": {"checkout_id": str(subscribed.id)}}
    user = await user_row(db_session, buyer.id)
    assert (user.licence, user.licence_source) == (Licence.SUBSCRIPTION, LicenceSource.STRIPE)
    assert (user.licence_expires_at, user.arcana_step) == (NOW + PERIOD, 1)


@pytest.mark.parametrize(("overdue_by", "is_active"), [(timedelta(hours=1), True), (timedelta(days=2), False)])
async def test_an_unpaid_renewal_lapses_after_a_day_and_blocks_a_second_subscription(
    client, buyer, subscribed, fake_stripe, db_session, overdue_by, is_active
):
    buyer.licence_expires_at = NOW - overdue_by
    await db_session.commit()
    unpaid = fake_stripe.subscribe(subscribed, starts_at=NOW - overdue_by, paid=False, status="past_due")

    await post_event(client, "customer.subscription.updated", unpaid)

    assert (buyer.licence_expires_at, buyer.licence_is_active) == (NOW - overdue_by, is_active)
    assert buyer.arcana_step == 1
    assert (await buyer.start(path="monthly")).status_code == 409


@pytest.mark.parametrize("scheduled", [{"cancel_at_period_end": True}, {"cancel_at": int(NOW.timestamp())}])
async def test_cancelling_keeps_the_licence_until_the_period_ends(client, buyer, subscribed, fake_stripe, scheduled):
    cancelling = fake_stripe.subscribe(subscribed, starts_at=NOW, **scheduled)
    await post_event(client, "customer.subscription.updated", cancelling)
    assert (buyer.licence_is_active, buyer.licence_cancels_at_period_end) == (True, True)

    ended = fake_stripe.subscribe(subscribed, starts_at=NOW, status="canceled")
    await post_event(client, "customer.subscription.deleted", ended)

    assert (buyer.licence, buyer.stripe_subscription_id, subscribed.status) == (Licence.NONE, None, "ended")


async def test_the_21st_payment_makes_the_licence_permanent_and_stops_billing(client, buyer, fake_stripe, db_session):
    checkout = await db_session.get(Checkout, uuid.UUID((await buyer.start(path="monthly")).json()["id"]))
    for month in range(1, 22):
        assert buyer.licence is not Licence.PERPETUAL
        starts_at = NOW - PERIOD * (22 - month)
        if month > 1:
            draft = fake_stripe.subscribe(checkout, starts_at=starts_at, paid=False)
            await post_event(client, "customer.subscription.updated", draft)
        paid = fake_stripe.subscribe(checkout, starts_at=starts_at)
        for _ in range(2):
            await post_event(client, "invoice.paid", fake_stripe.invoice(paid))
        assert buyer.arcana_step == month

    assert (buyer.licence, buyer.stripe_subscription_id) == (Licence.PERPETUAL, None)
    fake_stripe.cancel_async.assert_awaited_once_with(paid["id"])


async def test_buying_the_lifetime_licence_stops_the_subscription(buyer, subscribed, fake_stripe, db_session):
    subscription_id = buyer.stripe_subscription_id
    lifetime = await db_session.get(Checkout, uuid.UUID((await buyer.start()).json()["id"]))
    fake_stripe.complete(lifetime.stripe_session_id)
    working_cancel = fake_stripe.cancel_async.side_effect
    fake_stripe.cancel_async.side_effect = stripe.APIConnectionError("timeout")

    assert (await buyer.read(lifetime.id)).status_code == 502
    await db_session.rollback()
    await db_session.refresh(buyer)
    assert (buyer.licence, buyer.stripe_subscription_id) == (Licence.PERPETUAL, subscription_id)

    fake_stripe.cancel_async.side_effect = working_cancel
    assert (await buyer.read(lifetime.id)).json()["status"] == "paid"
    assert buyer.stripe_subscription_id is None
    assert fake_stripe.subscriptions[subscription_id]["status"] == "canceled"


@pytest.mark.parametrize(("dispute_status", "expected"), [(None, "refunded"), ("lost", "disputed")])
async def test_reversing_the_latest_payment_ends_the_subscription(
    client, buyer, subscribed, fake_stripe, dispute_status, expected
):
    fake_stripe.dispute_status = dispute_status
    subscription = fake_stripe.subscribe(subscribed, starts_at=NOW, refunded=dispute_status is None)

    response = await post_event(client, "charge.refunded", {"id": "ch_sub", "object": "charge"})

    assert response.status_code == 204
    assert (subscribed.status, subscription["status"]) == (expected, "canceled")
    assert (buyer.licence, buyer.arcana_step, buyer.stripe_subscription_id) == (Licence.NONE, 0, None)


async def test_reversing_an_older_payment_takes_back_only_paid_months(client, buyer, fake_stripe, db_session):
    checkout = await db_session.get(Checkout, uuid.UUID((await buyer.start(path="monthly")).json()["id"]))
    for months_ago in (6, 5, 4, 3):
        paid = fake_stripe.subscribe(checkout, starts_at=NOW - PERIOD * months_ago)
        await post_event(client, "invoice.paid", fake_stripe.invoice(paid))
    assert buyer.arcana_step == 4
    declined = fake_stripe.subscribe(checkout, starts_at=NOW - PERIOD, paid=False, status="past_due")
    await post_event(client, "customer.subscription.updated", declined)
    fake_stripe.charge_fields = {"refunded": True, "created": int((NOW - PERIOD * 4).timestamp())}

    await post_event(client, "charge.refunded", {"id": "ch_older", "object": "charge"})
    await post_event(client, "customer.subscription.deleted", declined)

    assert (checkout.status, declined["status"]) == ("refunded", "canceled")
    assert (buyer.licence, buyer.stripe_subscription_id) == (Licence.NONE, None)
    assert buyer.arcana_step == 2


async def test_the_portal_opens_only_for_the_users_own_subscription(
    client, buyer, subscribed, fake_stripe, make_user, auth_headers
):
    response = await client.post(PORTAL_URL, headers=buyer.headers)

    assert response.json() == {"url": "https://billing.stripe.test/portal"}
    params = fake_stripe.create_portal_async.await_args.args[0]
    assert params["customer"] == "cus_test"
    assert params["return_url"].endswith(f"/settings/supporter?managed={subscribed.id}")
    assert (await client.post(PORTAL_URL, headers=auth_headers(await make_user()))).status_code == 404
    assert (await client.post(PORTAL_URL)).status_code == 401


async def test_deleting_an_account_stops_its_subscription(buyer, subscribed, fake_stripe, db_session):
    subscription_id = buyer.stripe_subscription_id

    await delete_user_and_photos(buyer, db_session)

    fake_stripe.cancel_async.assert_awaited_once_with(subscription_id)


async def test_deleting_an_account_closes_its_open_checkout(buyer, fake_stripe, db_session):
    response = await buyer.start(path="monthly")
    checkout = await db_session.get(Checkout, uuid.UUID(response.json()["id"]))
    session_id = checkout.stripe_session_id

    await delete_user_and_photos(buyer, db_session)

    fake_stripe.expire_async.assert_awaited_once_with(session_id)


async def test_deleting_an_account_cancels_a_subscription_still_processing(buyer, fake_stripe, db_session):
    checkout = await db_session.get(Checkout, uuid.UUID((await buyer.start(path="monthly")).json()["id"]))
    processing = fake_stripe.subscribe(checkout, starts_at=NOW, paid=False, status="incomplete")

    await delete_user_and_photos(buyer, db_session)

    assert processing["status"] == "canceled"
