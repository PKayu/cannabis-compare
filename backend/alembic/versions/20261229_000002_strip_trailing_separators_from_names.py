"""Strip separators left hanging at the end of product names

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-12-29 00:00:02.000000

Cutting the weight off "Blue Dream | 3.5g" stored "Blue Dream |". The scraper no
longer does this; clean the names already saved so new scrapes still match them.
"""
from typing import Sequence, Union

from alembic import op


revision: str = 'c9d0e1f2a3b4'
down_revision: Union[str, None] = 'b8c9d0e1f2a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Same characters as strip_trailing_separators in name_cleaner.py
_TRAILING = r"[\s|,:;·•–—-]+$"


def upgrade() -> None:
    """Clean saved names (PostgreSQL only); a name of nothing else is kept."""
    if op.get_bind().dialect.name != "postgresql":
        return
    op.get_bind().exec_driver_sql(
        "UPDATE products SET name = regexp_replace(name, %(p)s, '') "
        "WHERE name ~ %(p)s AND regexp_replace(name, %(p)s, '') <> ''",
        {"p": _TRAILING},
    )


def downgrade() -> None:
    """The removed characters carried no information, so nothing is restored."""
