# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import UTC, datetime

from app.schemas.user import LicenceSource

MONTHLY_PRODUCT_ID = "arcana_monthly"
PERPETUAL_PRODUCT_ID = "arcana_perpetual"
LICENCE_ENTITLEMENT = "pyxie_path"
PAYMENT_EVENTS = ("INITIAL_PURCHASE", "RENEWAL", "REFUND_REVERSED")
STORE_SOURCES = (LicenceSource.APP_STORE, LicenceSource.PLAY_STORE)


def licence_source(store: str | None) -> LicenceSource | None:
    source = (store or "").lower()
    return LicenceSource(source) if source in STORE_SOURCES else None


def subscription_id(store_identifier: str) -> str:
    return store_identifier.split("..")[0]


def from_milliseconds(milliseconds: int) -> datetime:
    return datetime.fromtimestamp(milliseconds / 1000, UTC)
