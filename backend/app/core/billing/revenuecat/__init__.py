# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import UTC, datetime

from fastapi import HTTPException, status

from app.schemas.user import LicenceSource

MONTHLY_PRODUCT_ID = "arcana_monthly"
PERPETUAL_PRODUCT_ID = "arcana_perpetual"
LICENCE_ENTITLEMENT = "pyxie_path"


def require_configured(*values: str | None) -> None:
    if not all(values):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="Billing is not configured")


def licence_source(store: str | None) -> LicenceSource | None:
    try:
        return LicenceSource((store or "").lower())
    except ValueError:
        return None


def from_milliseconds(milliseconds: int) -> datetime:
    return datetime.fromtimestamp(milliseconds / 1000, UTC)
