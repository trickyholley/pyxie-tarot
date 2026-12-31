"""Clear Gumroad licence source

Revision ID: 9d7c10b33ee5
Revises: d9be9c603036
Create Date: 2026-12-30 20:37:02.349412

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "9d7c10b33ee5"
down_revision: Union[str, Sequence[str], None] = "d9be9c603036"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("UPDATE users SET licence_source = NULL WHERE licence_source = 'gumroad'")


def downgrade() -> None:
    """Downgrade schema."""
    # Which rows were Gumroad-backed isn't recorded anywhere, so this can't be restored.
    pass
