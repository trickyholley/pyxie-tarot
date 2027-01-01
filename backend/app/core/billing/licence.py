# SPDX-License-Identifier: AGPL-3.0-or-later
"""Provider-agnostic licence and arcana progression transitions, shared by every billing webhook."""

from datetime import UTC, datetime

from app.models.user import User
from app.schemas.tarot import MAX_ARCANA_STEP
from app.schemas.user import Licence, LicenceSource


def bank_current_stretch(user: User) -> None:
    """Closes the running stretch, folding its elapsed months into the banked total."""
    user.arcana_months_banked = user.arcana_step
    user.arcana_anchor_at = None


def settle_completed_journey(user: User) -> None:
    """Flips a subscription that's reached the World to a permanent licence."""
    if user.licence is not Licence.SUBSCRIPTION or user.arcana_step < MAX_ARCANA_STEP:
        return
    user.licence = Licence.PERPETUAL
    user.licence_expires_at = None
    user.licence_cancels_at_period_end = False
    user.arcana_months_banked = MAX_ARCANA_STEP
    user.arcana_anchor_at = None


def grant_perpetual(user: User, source: LicenceSource, purchase_id: str | None) -> None:
    """Grants a bought perpetual licence, closing out any lapsed stretch first. One already earned by reaching the
    World is kept instead, so refunding the purchase can't take it away."""
    settle_completed_journey(user)
    if user.licence_is_permanent:
        return
    if user.has_lapsed_stretch:
        bank_current_stretch(user)
    user.licence = Licence.PERPETUAL
    user.licence_source = source
    user.perpetual_purchase_id = purchase_id
    user.licence_expires_at = None
    user.licence_cancels_at_period_end = False
    _start_stretch_if_idle(user)


def pay_for_month(user: User, source: LicenceSource, expires_at: datetime) -> None:
    """Records one paid month. The journey moves by payments rather than elapsed time, so a late renewal or a short
    month can't lose a step, and an unpaid one can't add it."""
    if user.arcana_anchor_at is None:
        user.arcana_months_banked = min(MAX_ARCANA_STEP, user.arcana_months_banked + 1)
    else:
        bank_current_stretch(user)
    set_subscription(user, source, expires_at)
    settle_completed_journey(user)


def set_subscription(user: User, source: LicenceSource, expires_at: datetime) -> None:
    """Gives access until `expires_at` without moving the journey."""
    user.licence = Licence.SUBSCRIPTION
    user.licence_source = source
    user.licence_expires_at = expires_at
    user.licence_cancels_at_period_end = False


def end_subscription(user: User) -> None:
    """The subscription has actually stopped billing. Banks the stretch walked so far and settles it if
    that reached the World."""
    bank_current_stretch(user)
    # Reaching the World here must not be revoked - settle_completed_journey grants it instead.
    if user.arcana_step < MAX_ARCANA_STEP:
        _clear_licence(user)
    settle_completed_journey(user)


def revoke_perpetual(user: User, purchased_at: datetime) -> None:
    """Revokes a refunded perpetual licence, returning the journey to where it stood before the purchase."""
    if user.arcana_anchor_at is not None and user.arcana_anchor_at < purchased_at:
        user.arcana_months_banked = user.arcana_step_at(purchased_at)
    user.arcana_anchor_at = None
    _clear_licence(user)


def revoke_paid_months(user: User, months: int) -> None:
    """Revokes a licence along with the steps that `months` payments bought."""
    bank_current_stretch(user)
    user.arcana_months_banked = max(0, user.arcana_months_banked - months)
    _clear_licence(user)


def grant_comp(user: User) -> None:
    """Gifts a permanent licence."""
    if user.has_lapsed_stretch:
        bank_current_stretch(user)
    _clear_licence(user)
    user.licence = Licence.COMP
    _start_stretch_if_idle(user)


def revoke_comp(user: User) -> None:
    """Takes back a gifted licence, keeping the progress made on it."""
    bank_current_stretch(user)
    _clear_licence(user)


def _start_stretch_if_idle(user: User) -> None:
    if user.arcana_anchor_at is None:
        user.arcana_anchor_at = datetime.now(UTC)


def _clear_licence(user: User) -> None:
    user.licence = Licence.NONE
    user.licence_source = None
    user.perpetual_purchase_id = None
    user.licence_expires_at = None
    user.licence_cancels_at_period_end = False
