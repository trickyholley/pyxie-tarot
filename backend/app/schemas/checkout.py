# SPDX-License-Identifier: AGPL-3.0-or-later
import enum
import uuid

from pydantic import BaseModel


class CheckoutStatus(enum.StrEnum):
    OPEN = "open"
    PROCESSING = "processing"
    PAID = "paid"
    FAILED = "failed"
    EXPIRED = "expired"
    REFUNDED = "refunded"
    DISPUTED = "disputed"
    ENDED = "ended"


class SupportPath(enum.StrEnum):
    MONTHLY = "monthly"
    PERPETUAL = "perpetual"


class CheckoutCreate(BaseModel):
    id: uuid.UUID
    path: SupportPath = SupportPath.PERPETUAL


class CheckoutRead(BaseModel):
    id: uuid.UUID
    path: SupportPath
    status: CheckoutStatus
    url: str | None = None


class PortalRead(BaseModel):
    url: str
