"""Tests for the homepage comparison of one package at different prices"""
import pytest

from models import Brand, Dispensary, Price, Product


@pytest.fixture
def listing(db_session):
    """Create a product with one package priced at several dispensaries"""
    shops = [Dispensary(name=f"Shop {i}", location="Utah") for i in range(3)]
    db_session.add_all(shops)
    db_session.flush()

    def add(name, brand, amounts, product_type="vape", weight="1g", in_stock=True):
        """Prices go on the variant, one dispensary each"""
        row = db_session.query(Brand).filter(Brand.name == brand).first() or Brand(name=brand)
        db_session.add(row)
        db_session.flush()
        parent = Product(name=name, product_type=product_type, brand_id=row.id, is_master=True)
        db_session.add(parent)
        db_session.flush()
        variant = Product(name=name, product_type=product_type, brand_id=row.id, is_master=False,
                          master_product_id=parent.id, weight=weight)
        db_session.add(variant)
        db_session.flush()
        for shop, amount in zip(shops, amounts):
            db_session.add(Price(product_id=variant.id, dispensary_id=shop.id, amount=amount, in_stock=in_stock))
        db_session.commit()
        return parent.id
    return add


def test_widest_gap_first_with_one_per_brand(client, listing):
    """The biggest difference leads and a brand appears once"""
    small = listing("Small Gap", "A", [50, 55])
    wide = listing("Wide Gap", "B", [42, 50, 60])
    listing("Second From B", "B", [50, 60])
    data = client.get("/api/products/price-gaps").json()
    assert [item["id"] for item in data] == [wide, small]
    assert data[0]["min_price"] == 42 and data[0]["max_price"] == 60
    assert data[0]["dispensary_count"] == 3 and data[0]["weight"] == "1g"
    assert data[0]["last_checked"]


def test_leaves_out_what_cannot_be_compared(client, listing):
    """Equal, single, sold-out, unsized, hardware and implausible prices are skipped"""
    listing("Same", "A", [50, 50])
    listing("Single", "B", [50])
    listing("Sold Out", "C", [40, 60], in_stock=False)
    listing("No Size", "D", [40, 60], weight=None)
    listing("Battery", "E", [20, 30], product_type="hardware")
    listing("Mismatch", "F", [10, 60])
    assert client.get("/api/products/price-gaps").json() == []


def test_limit(client, listing):
    """No more than the requested number"""
    for i in range(3):
        listing(f"Product {i}", f"Brand {i}", [40, 50 + i])
    assert len(client.get("/api/products/price-gaps?limit=2").json()) == 2
