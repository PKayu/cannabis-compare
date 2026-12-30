"""Clean product names and save edible strengths per package

Revision ID: 7c41e9b05d2a
Revises: d0e1f2a3b4c5
Create Date: 2026-12-30 00:00:02.000000

Names from Dragonfly's store in Price, UT ended in "Price". The mg of an edible was
saved per piece for some stores and per package for others, which kept the same
product on separate pages. See services/size_grouping.py.
"""
from typing import Sequence, Union

from alembic import op

from services.size_grouping import clean_saved_names, group_saved_edibles, group_saved_sizes


revision: str = '7c41e9b05d2a'
down_revision: Union[str, None] = 'd0e1f2a3b4c5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# What each store's scraper declares as piece_strength
_PIECE_STRENGTH = {
    "Beehive Farmacy Brigham City": "name",
    "Beehive Farmacy Salt Lake City": "name",
    "Bloc Pharmacy South Jordan": "name",
    "Bloc Pharmacy St. George": "name",
    "The Forest Murray": "name",
    "Zion Medicinal": "name",
    "Dragonfly Wellness Salt Lake City": None,
    "Curaleaf Lehi": "weight",
    "Curaleaf Park City": "weight",
    "Curaleaf Payson": "weight",
    "Curaleaf Provo": "weight",
    "Curaleaf Springville": "weight",
    "Dragonfly Wellness Price": "weight",
    "The Flower Shop Logan": "weight",
    "The Flower Shop Ogden": "weight",
    "WholesomeCo": "weight",
}


def upgrade() -> None:
    """Clean names, convert strengths, then fold what now matches."""
    connection = op.get_bind()
    print(f"Cleaned names: {clean_saved_names(connection)}")
    print(f"Grouped product sizes: {group_saved_sizes(connection)}")
    print(f"Grouped edibles: {group_saved_edibles(connection, _PIECE_STRENGTH)}")


def downgrade() -> None:
    """The old names and strengths are not recorded, so nothing is undone."""
