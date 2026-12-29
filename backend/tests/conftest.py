# SPDX-License-Identifier: AGPL-3.0-or-later
import os

os.environ.setdefault("SECRET_KEY", "test-secret-key-do-not-use-in-production")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://localhost:5432/pyxie_tarot_test")
# Redis db 15 rather than dev's default db 0 (app/config.py), so reset_rate_limits' flushdb() below can't
# wipe out rate-limit counters from a real dev-session request happening to run alongside the test suite.
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from dotenv import dotenv_values  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.database import get_db_session  # noqa: E402
from app.main import app  # noqa: E402

pytest_plugins = ["tests.factories", "tests.gumroad_helpers", "tests.revenuecat_helpers"]

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def _real_database_url() -> str | None:
    """Reads DATABASE_URL straight from backend/.env, bypassing the fake value set above.

    The module-level setdefault() exists so DB-independent tests never accidentally touch a
    real database. DB-backed tests need a real connection, so they read backend/.env directly
    instead of going through app.config.settings (which already cached the fake value).
    """
    return dotenv_values(_ENV_PATH).get("DATABASE_URL")


@pytest.fixture(scope="session")
def db_url() -> str:
    url = _real_database_url()
    if not url:
        pytest.skip("backend/.env has no DATABASE_URL; skipping DB-backed tests.")
    return url


@pytest.fixture
async def db_engine(db_url: str):
    engine = create_async_engine(db_url)
    try:
        async with engine.connect():
            pass
    except Exception as exc:  # noqa: BLE001 - any connection failure means "skip", not "fail"
        pytest.skip(f"Could not connect to Postgres (DATABASE_URL in backend/.env): {exc}")
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine):
    """A session bound to a connection whose outer transaction is always rolled back.

    Route handlers call db.commit(); with join_transaction_mode="create_savepoint" that commits
    a SAVEPOINT and opens a new one rather than the outer transaction, so nothing written during
    a test is ever visible outside it, and the dev database (there's no separate test DB) is
    left untouched.
    """
    connection = await db_engine.connect()
    transaction = await connection.begin()
    session_factory = async_sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    session = session_factory()
    try:
        yield session
    finally:
        await session.close()
        await transaction.rollback()
        await connection.close()


@pytest.fixture
async def client(db_session):
    async def _override_get_db_session():
        yield db_session

    app.dependency_overrides[get_db_session] = _override_get_db_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def no_real_emails(monkeypatch):
    """Prevents tests from sending real emails through Resend, regardless of a real RESEND_KEY in .env."""
    monkeypatch.setattr("app.core.email.resend.Emails.send", lambda params: {"id": "test-email-id"})


@pytest.fixture(autouse=True)
def no_real_s3(monkeypatch):
    """Prevents tests from making real S3 calls (issue #146), regardless of AWS_S3_DIARY_PHOTOS_BUCKET
    being set in .env. Patched at each importing module's own name (not app.core.s3's), since
    `from app.core.s3 import x` binds a separate local reference that patching the origin module alone
    wouldn't reach.
    """
    monkeypatch.setattr(
        "app.api.v1.diary_entry_shared.generate_presigned_get",
        lambda key, *args, **kwargs: f"https://s3.test/{key}",
    )
    # Both diary_entries.py and admin/diary_entries.py's delete routes go through
    # diary_entry_shared.delete_entry_and_photos, which calls this same module-local name - no
    # separate patch needed for either router module.
    monkeypatch.setattr("app.api.v1.diary_entry_shared.delete_object", lambda key: None)
    monkeypatch.setattr("app.api.v1.diary_photos.put_object", lambda key, body, content_type: None)
    monkeypatch.setattr("app.api.v1.diary_photos.delete_object", lambda key: None)
    monkeypatch.setattr("app.core.account_deletion.delete_prefix", lambda prefix: None)


@pytest.fixture(autouse=True)
async def reset_rate_limits():
    """Rate-limit counters (app.core.rate_limit) live in Redis, and every test client shares the same
    IP, so without this, unrelated tests hitting the same endpoint would trip each other's limits.
    flushdb() is safe here because REDIS_URL above points tests at db 15, not dev's db 0.
    """
    from app.redis_client import redis_client

    await redis_client.flushdb()
    yield
    await redis_client.flushdb()
