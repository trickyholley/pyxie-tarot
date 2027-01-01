# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.billing.revenuecat import LICENCE_ENTITLEMENT, sync, webhook
from app.models.user import User
from tests.revenuecat_helpers import milliseconds, revenuecat_event

SETTLE_SECONDS = 0.5
FIRST_EXPIRY = datetime.now(UTC).replace(microsecond=0) + timedelta(days=30)
SECOND_EXPIRY = FIRST_EXPIRY + timedelta(days=30)


@pytest.fixture
async def session_factory(db_engine):
    return async_sessionmaker(bind=db_engine, expire_on_commit=False)


@pytest.fixture
async def committed_user_id(session_factory):
    suffix = uuid.uuid4().hex[:8]
    user = User(username=f"race_{suffix}", email=f"race_{suffix}@example.com", password="unused")
    async with session_factory() as session:
        session.add(user)
        await session.commit()
    yield user.id
    async with session_factory() as session:
        await session.execute(delete(User).where(User.id == user.id))
        await session.commit()


@pytest.fixture
def start_second_payment(session_factory, committed_user_id):
    async def deliver() -> None:
        async with session_factory() as session:
            await webhook.sync_from_webhook(session, play_event("RENEWAL", committed_user_id, SECOND_EXPIRY))

    async def start() -> asyncio.Task:
        task = asyncio.create_task(deliver())
        await asyncio.sleep(SETTLE_SECONDS)
        return task

    return start


def play_event(event_type: str, user_id: uuid.UUID, expires_at: datetime) -> dict:
    return revenuecat_event(event_type, user_id, store="PLAY_STORE", expiration_at_ms=milliseconds(expires_at))


async def assert_both_payments_counted(session_factory, user_id: uuid.UUID) -> None:
    async with session_factory() as session:
        user = await session.get(User, user_id)
        assert (user.licence_expires_at, user.arcana_step) == (SECOND_EXPIRY, 2)


async def test_overlapping_webhooks_count_both_payments(session_factory, committed_user_id, start_second_payment):
    async with session_factory() as session:
        original_commit = session.commit
        second_payment = None

        async def commit_during_second_payment() -> None:
            nonlocal second_payment
            second_payment = await start_second_payment()
            await original_commit()

        session.commit = commit_during_second_payment
        await webhook.sync_from_webhook(session, play_event("INITIAL_PURCHASE", committed_user_id, FIRST_EXPIRY))
        await second_payment

    await assert_both_payments_counted(session_factory, committed_user_id)


async def test_a_renewal_arriving_during_sync_is_not_overwritten(
    session_factory, committed_user_id, start_second_payment, monkeypatch
):
    second_payment = None

    async def fetch_during_second_payment(app_user_id: str) -> dict:
        nonlocal second_payment
        second_payment = await start_second_payment()
        subscription = {
            "gives_access": True,
            "store": "play_store",
            "store_subscription_identifier": "GPA.3300-0000-0000-00000",
            "ends_at": milliseconds(FIRST_EXPIRY),
            "auto_renewal_status": "will_renew",
            "entitlements": {"items": [{"lookup_key": LICENCE_ENTITLEMENT}]},
        }
        return {"subscriptions": [subscription], "purchases": []}

    monkeypatch.setattr(sync, "fetch_customer", fetch_during_second_payment)

    async with session_factory() as session:
        user = await session.get(User, committed_user_id)
        await sync.sync_from_revenuecat(session, user)
        await second_payment

    await assert_both_payments_counted(session_factory, committed_user_id)
