# SPDX-License-Identifier: AGPL-3.0-or-later
"""How App Store and Play Store payments move the journey: one step each, however late they're reported."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.billing.revenuecat import PERPETUAL_PRODUCT_ID
from app.schemas.user import Licence
from tests.factories import user_row
from tests.revenuecat_helpers import milliseconds, post_event, revenuecat_event

pytestmark = pytest.mark.usefixtures("configure_revenuecat")

PERIOD = timedelta(days=30)


@pytest.fixture
def expires_at():
    return datetime.now(UTC).replace(microsecond=0) + PERIOD


@pytest.mark.parametrize("lateness", [-timedelta(hours=6), timedelta(seconds=90)], ids=["early", "late"])
async def test_the_21st_payment_makes_the_licence_permanent(client, make_user, db_session, lateness):
    user = await make_user()
    for month in range(1, 22):
        row = await user_row(db_session, user.id)
        assert row.licence is not Licence.PERPETUAL
        if month > 1:
            row.licence_expires_at = datetime.now(UTC) - lateness
            await db_session.commit()

        await post_event(client, revenuecat_event("INITIAL_PURCHASE" if month == 1 else "RENEWAL", user.id))

        assert (await user_row(db_session, user.id)).arcana_step == month

    assert (await user_row(db_session, user.id)).licence is Licence.PERPETUAL


@pytest.mark.parametrize(
    ("event_type", "extra_days", "expected_step"),
    [("RENEWAL", 0, 1), ("RENEWAL", 30, 2), ("UNCANCELLATION", 0, 1), ("SUBSCRIPTION_EXTENDED", 7, 1)],
)
async def test_only_a_newly_paid_month_adds_a_step(
    client, make_user, db_session, expires_at, event_type, extra_days, expected_step
):
    user = await make_user()
    await post_event(client, revenuecat_event("INITIAL_PURCHASE", user.id, expiration_at_ms=milliseconds(expires_at)))
    new_expiry = expires_at + timedelta(days=extra_days)

    await post_event(client, revenuecat_event(event_type, user.id, expiration_at_ms=milliseconds(new_expiry)))

    row = await user_row(db_session, user.id)
    assert (row.licence_expires_at, row.arcana_step) == (new_expiry, expected_step)


async def test_refunding_a_month_keeps_the_ones_paid_before_a_lapse(client, make_user, db_session):
    user = await make_user(arcana_months_banked=1)
    await post_event(client, revenuecat_event("INITIAL_PURCHASE", user.id))
    assert (await user_row(db_session, user.id)).arcana_step == 2

    await post_event(client, revenuecat_event("CANCELLATION", user.id, cancel_reason="CUSTOMER_SUPPORT"))

    row = await user_row(db_session, user.id)
    assert (row.licence, row.arcana_step) == (Licence.NONE, 1)


@pytest.mark.parametrize(("is_reported", "expected_step"), [(True, 1), (False, 2)])
async def test_restoring_adds_a_step_only_for_an_unreported_month(
    client, make_user, auth_headers, db_session, monkeypatch, expires_at, is_reported, expected_step
):
    user = await make_user()
    await post_event(client, revenuecat_event("INITIAL_PURCHASE", user.id, expiration_at_ms=milliseconds(expires_at)))
    perpetual = {"product_id": PERPETUAL_PRODUCT_ID, "expiration_at_ms": None}
    await post_event(client, revenuecat_event("NON_RENEWING_PURCHASE", user.id, **perpetual))
    await post_event(client, revenuecat_event("CANCELLATION", user.id, cancel_reason="CUSTOMER_SUPPORT", **perpetual))
    subscription = {
        "gives_access": True,
        "store": "app_store",
        "store_subscription_identifier": "2000000123456791",
        "ends_at": milliseconds(expires_at if is_reported else expires_at + PERIOD),
        "auto_renewal_status": "will_renew",
        "entitlements": {"items": [{"lookup_key": "pyxie_path"}]},
    }

    async def fetch_customer(app_user_id):
        return {"subscriptions": [subscription], "purchases": []}

    monkeypatch.setattr("app.core.billing.revenuecat.sync.fetch_customer", fetch_customer)

    for _ in range(2):
        await client.post("/api/v1/billing/revenuecat/sync", headers=auth_headers(user))
        row = await user_row(db_session, user.id)
        assert (row.licence_is_active, row.arcana_step) == (True, expected_step)

    late_report = revenuecat_event("RENEWAL", user.id, expiration_at_ms=subscription["ends_at"])
    await post_event(client, late_report)
    assert (await user_row(db_session, user.id)).arcana_step == expected_step
