# SPDX-License-Identifier: AGPL-3.0-or-later
import uuid

from sqlalchemy import ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.mixins import TimestampedModel
from app.schemas.checkout import SupportPath


class Checkout(TimestampedModel):
    """One attempt to buy a licence on the web. Its `id` is the client's request key and Stripe's idempotency key,
    and `session_params` is kept so that a retry sends exactly the same request."""

    __tablename__ = "checkouts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(Text)
    amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(Text)
    session_params: Mapped[dict] = mapped_column(JSONB)
    stripe_session_id: Mapped[str | None] = mapped_column(Text, unique=True)

    @property
    def path(self) -> SupportPath:
        return SupportPath.MONTHLY if self.session_params["mode"] == "subscription" else SupportPath.PERPETUAL
