"""Group saved sizes of the same product

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-12-30 00:00:01.000000

Each size of a flower, vape or concentrate used to be saved as its own product.
See services/size_grouping.py.
"""
from typing import Sequence, Union

from alembic import op

from services.size_grouping import group_saved_sizes


revision: str = 'd0e1f2a3b4c5'
down_revision: Union[str, None] = 'c9d0e1f2a3b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Fold sizes into one product each."""
    print(f"Grouped product sizes: {group_saved_sizes(op.get_bind())}")


def downgrade() -> None:
    """Which product a size came from is not recorded for its price, so nothing is undone."""
