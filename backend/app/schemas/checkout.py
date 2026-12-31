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


class CheckoutCreate(BaseModel):
    id: uuid.UUID


class CheckoutRead(BaseModel):
    id: uuid.UUID
    status: CheckoutStatus
    url: str | None = None
