# SPDX-License-Identifier: AGPL-3.0-or-later
from fastapi import HTTPException, status


def require_configured(*values: str | None) -> None:
    if not all(values):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="Billing is not configured")
