# SPDX-License-Identifier: AGPL-3.0-or-later
"""User model - auth, per-user settings, and the arcana licence/progression fields.

The licence/arcana_* fields (see app/core/billing/licence.py for how billing writes them) are an entitlement
model built to survive a missed webhook: every derived property below reads from stored state as of
"now" rather than trusting a webhook to have already applied its effect, so a webhook that never
arrives just means access lapses on schedule instead of staying open or closing early.

`licence_is_active` treats reaching the World (`arcana_step >= MAX_ARCANA_STEP`) as active even
before `licence` has been flipped to `perpetual`, so a missed renewal or expiration webhook can't take
away a licence the journey has already earned.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Boolean, DateTime, Integer, Text
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.mixins import TimestampedModel
from app.schemas.tarot import MAJOR_ARCANA, MAX_ARCANA_STEP, TarotCard
from app.schemas.user import Licence, LicenceSource, Role

LICENCE_SOURCE_ENUM = SQLAlchemyEnum(
    LicenceSource, name="licence_source", values_callable=lambda enum_cls: [e.value for e in enum_cls]
)

# How long a self-requested account deletion waits before the purge job hard-deletes it (issue #345).
ACCOUNT_DELETION_GRACE = timedelta(hours=24)

# Stripe charges for a renewal about an hour after the old period ends, so access outlasts it by this much.
WEB_RENEWAL_GRACE = timedelta(days=1)


def whole_months_between(start: datetime, end: datetime) -> int:
    """Calendar months fully elapsed from `start` to `end`, never negative. Day-of-month decides the
    final month; a shorter target month can leave the last month short (31 Jan -> 28 Feb counts as 0)."""
    months = (end.year - start.year) * 12 + end.month - start.month
    if (end.day, end.hour, end.minute) < (start.day, start.hour, start.minute):
        months -= 1
    return max(0, months)


class User(TimestampedModel):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(Text, unique=True)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password: Mapped[str] = mapped_column(Text)
    role: Mapped[Role] = mapped_column(
        SQLAlchemyEnum(Role, name="user_role", values_callable=lambda r: [e.value for e in r]),
        nullable=False,
        server_default="user",
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    # Per-user preferences, keyed by domain - see schemas.user.UserSettings for the validated shape.
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    licence: Mapped[Licence] = mapped_column(
        SQLAlchemyEnum(Licence, name="user_licence", values_callable=lambda enum_cls: [e.value for e in enum_cls]),
        nullable=False,
        server_default="none",
    )
    licence_source: Mapped[LicenceSource | None] = mapped_column(LICENCE_SOURCE_ENUM)
    licence_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    licence_cancels_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    arcana_months_banked: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    arcana_anchor_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    app_store_subscription_id: Mapped[str | None] = mapped_column(Text)
    play_store_subscription_id: Mapped[str | None] = mapped_column(Text)
    stripe_subscription_id: Mapped[str | None] = mapped_column(Text)
    perpetual_purchase_id: Mapped[str | None] = mapped_column(Text)
    deletion_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def deletion_scheduled_for(self) -> datetime | None:
        """When the purge job will hard-delete this account, or None if no deletion is pending."""
        if self.deletion_requested_at is None:
            return None
        return self.deletion_requested_at + ACCOUNT_DELETION_GRACE

    @property
    def licence_is_active(self) -> bool:
        """Whether supporter features are unlocked right now."""
        if self.licence is Licence.NONE:
            return False
        if self.licence in (Licence.PERPETUAL, Licence.COMP):
            return True
        if self.licence is Licence.SUBSCRIPTION and self.arcana_step >= MAX_ARCANA_STEP:
            return True
        if self.licence_expires_at is None:
            return True
        renews_on_web = self.licence_source is LicenceSource.STRIPE and not self.licence_cancels_at_period_end
        grace = WEB_RENEWAL_GRACE if renews_on_web else timedelta(0)
        return self.licence_expires_at + grace > datetime.now(UTC)

    @property
    def stretch_end(self) -> datetime:
        """Effective "now" for measuring the current stretch - capped at `licence_expires_at` for an
        active subscription; uncapped for perpetual/comp."""
        now = datetime.now(UTC)
        if self.licence is Licence.SUBSCRIPTION and self.licence_expires_at is not None:
            return min(now, self.licence_expires_at)
        return now

    @property
    def has_lapsed_stretch(self) -> bool:
        """True when the running stretch's entitled window has already closed."""
        return (
            self.arcana_anchor_at is not None
            and self.licence_expires_at is not None
            and self.licence_expires_at <= datetime.now(UTC)
        )

    @property
    def arcana_step(self) -> int:
        """How far along the journey, 0 (the Fool) to 21 (the World)."""
        return self.arcana_step_at(self.stretch_end)

    def arcana_step_at(self, moment: datetime) -> int:
        """The step reached by `moment` in the running stretch. Any stretch starts at the Magician or later, which
        isn't banked until it closes, so a refund can tell whether the purchase is what left the Fool behind."""
        if self.arcana_anchor_at is None:
            return min(MAX_ARCANA_STEP, self.arcana_months_banked)
        elapsed = whole_months_between(self.arcana_anchor_at, moment)
        return min(MAX_ARCANA_STEP, max(1, self.arcana_months_banked) + elapsed)

    @property
    def arcana(self) -> TarotCard:
        """The major arcana currently guiding this user."""
        return MAJOR_ARCANA[self.arcana_step]

    @property
    def effective_licence_cancels_at_period_end(self) -> bool:
        """Read the same derived way as `licence_is_active`."""
        return self.licence_cancels_at_period_end and self.licence_is_active

    @property
    def redundant_subscription_sources(self) -> list[LicenceSource]:
        """Providers where a UI should suggest checking for (and cancelling) a subscription that may
        still be billing even though the licence is already permanent."""
        if not self.licence_is_permanent:
            return []
        return [source for source in LicenceSource if self.subscription_id(source) is not None]

    def subscription_id(self, source: LicenceSource) -> str | None:
        return getattr(self, f"{source}_subscription_id")

    def set_subscription_id(self, source: LicenceSource, subscription_id: str | None) -> None:
        setattr(self, f"{source}_subscription_id", subscription_id)

    @property
    def licence_is_permanent(self) -> bool:
        """True for licences no lapse or cancellation can revoke - a bought or earned perpetual licence,
        or an admin's gift. Only a refund of the purchase that granted one takes it back."""
        return self.licence in (Licence.PERPETUAL, Licence.COMP)
