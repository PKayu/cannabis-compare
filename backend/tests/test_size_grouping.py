"""Tests for keeping the sizes of a product together"""
from datetime import datetime, timedelta

import pytest

from models import Brand, Dispensary, Price, Product, Review, ScraperFlag, User, Watchlist
from services.normalization.matcher import ProductMatcher
from services.normalization.scorer import ConfidenceScorer
from services.scrapers.base_scraper import ScrapedProduct
from services.size_grouping import group_saved_sizes


def _match(name: str, weight_g: float, master: str, sizes: set, product_type: str = "flower") -> str:
    """How a menu item matches one saved product of the same brand"""
    return ProductMatcher.score_match(name, master, "Betty", "Betty", weight_g, sizes, product_type)[1]


@pytest.mark.parametrize("product_type", ["flower", "vape", "concentrate"])
def test_another_size_is_the_same_product(product_type):
    assert _match("Blue Dream", 7.0, "Blue Dream", {3.5}, product_type) == "auto_merge"


def test_strength_of_an_edible_is_not_a_size():
    assert _match("Peach Gummies", 0.1, "Peach Gummies", {0.01}, "edible") != "auto_merge"


@pytest.mark.parametrize("name, master", [
    ("Berry Runtz", "Berry Runtz Cartridge"),
    ("Berry Runtz All-in-One", "Berry Runtz Cartridge"),
    ("Berry Runtz Live Resin Cartridge", "Berry Runtz Cartridge"),
])
def test_another_size_needs_the_same_form(name, master):
    assert _match(name, 2.0, master, {1.0}, "vape") != "auto_merge"


def test_different_strains_stay_apart():
    assert _match("Black Maple", 7.0, "Black Cherry", {3.5}) != "auto_merge"


def test_equal_matches_prefer_the_one_with_this_size():
    """Until saved products are grouped, a listing must stay where it is"""
    candidates = [
        {"id": size, "name": "Blue Dream", "brand": "Betty", "product_type": "flower", "weight_grams_set": {size}}
        for size in (1.0, 3.5, 7.0)
    ]
    best, _, _ = ProductMatcher.find_best_match("Blue Dream", "Betty", candidates, 3.5, product_type="flower")
    assert best["id"] == 3.5


def test_sizes_on_a_menu_become_one_product(db_session):
    """The size may be in the name, and then does not stay there"""
    candidates = []
    for size in ("7g", "28g", "3.5g"):
        ConfidenceScorer.process_scraped_product(
            db_session,
            ScrapedProduct(name=f"Betty Flower {size} OG KUSH", brand="Betty", category="flower",
                           price=50, weight=size, url="https://example.com"),
            "shop", candidates,
        )
    parent = db_session.query(Product).filter(Product.is_master.is_(True)).one()
    assert parent.name == "Betty Flower OG KUSH"
    assert sorted(v.weight_grams for v in parent.variants) == [3.5, 7, 28]
    assert db_session.query(ScraperFlag).filter(ScraperFlag.status == "auto_missed").count() == 0


@pytest.fixture
def saved(db_session):
    """Save products the way they were saved before sizes were grouped"""
    brand = Brand(name="Betty")
    shops = [Dispensary(name=f"Shop {i}", location="Utah") for i in range(2)]
    db_session.add_all([brand, *shops])
    db_session.flush()
    start = datetime(2026, 1, 1)
    made = []

    def add(name, weight, grams, prices, product_type="flower"):
        """prices: (shop number, amount, in stock) for the product's one size"""
        shared = dict(name=name, product_type=product_type, brand_id=brand.id,
                      created_at=start + timedelta(days=len(made)))
        parent = Product(**shared, is_master=True)
        db_session.add(parent)
        db_session.flush()
        variant = Product(**shared, is_master=False, master_product_id=parent.id, weight=weight, weight_grams=grams)
        db_session.add(variant)
        db_session.flush()
        for shop, amount, in_stock in prices:
            db_session.add(Price(product_id=variant.id, dispensary_id=shops[shop].id, amount=amount, in_stock=in_stock))
        made.append(parent.id)
        db_session.commit()
        return parent.id, variant.id
    add.shops = shops
    return add


def _group(db_session):
    """Run the grouping and forget what the session had loaded"""
    counts = group_saved_sizes(db_session.connection())
    db_session.commit()
    db_session.expire_all()
    return counts


def test_saved_sizes_move_to_the_oldest_product(client, db_session, saved):
    small, small_v = saved("Betty Flower 3.5g OG KUSH", "3.5g", 3.5, [(0, 40, True)])
    large, large_v = saved("Betty Flower 28g OG KUSH", "28g", 28, [(0, 200, True), (1, 210, False)])
    other, _ = saved("Betty Flower 7g BLUE DREAM", "7g", 7, [(0, 70, True)])

    assert _group(db_session)["products_folded"] == 1

    page = client.get(f"/api/products/{large}").json()
    assert (page["id"], page["name"]) == (small, "Betty Flower OG KUSH")
    assert [v["id"] for v in page["variants"]] == [small_v, large_v]
    sizes = client.get(f"/api/products/{small}/prices").json()
    assert [(s["weight"], len(s["prices"])) for s in sizes] == [("3.5g", 1), ("28g", 2)]
    assert db_session.get(Product, other).name == "Betty Flower BLUE DREAM"
    assert not any(_group(db_session).values())


def test_same_size_twice_keeps_the_listing_in_stock(db_session, saved):
    _, kept_v = saved("OG Kush", "3.5g", 3.5, [(0, 40, False)])
    _, twin_v = saved("OG Kush", "3.5g", 3.5, [(0, 35, True), (1, 38, True)])

    counts = _group(db_session)

    assert (counts["variants_combined"], counts["prices_dropped"]) == (1, 1)
    prices = db_session.query(Price).order_by(Price.amount).all()
    assert [(p.product_id, p.amount, p.in_stock) for p in prices] == [(kept_v, 35, True), (kept_v, 38, True)]
    assert db_session.get(Product, twin_v).is_active is False


def test_misread_half_gram_vapes_are_corrected(db_session, saved):
    _, vape = saved("Jack Herer Cartridge", "5g", 5, [(0, 30, True)], "vape")
    _, flower = saved("Pave", "5g", 5, [(0, 50, True)])
    _group(db_session)
    assert (db_session.get(Product, vape).weight, db_session.get(Product, vape).weight_grams) == ("0.5g", 0.5)
    assert db_session.get(Product, flower).weight == "5g"


@pytest.mark.parametrize("name, weight, expected", [
    ("Caramel | 60mg Chew - 10 Count", 6, 0.6),
    ("Grape | 22mg Gummy - 15 Count", 3, 0.3),
    ("Cooling Balm | Topical | 500mg", 5, 0.5),
    ("Caramel | 100mg Chew - 10 Count", 1, 1),
    ("Whipped Body Butter", 5, 5),
])
def test_other_sizes_are_corrected_only_when_the_name_says_so(db_session, saved, name, weight, expected):
    _, variant = saved(name, f"{weight}g", weight, [(0, 30, True)], "edible")
    _group(db_session)
    assert db_session.get(Product, variant).weight_grams == expected


def test_corrected_size_joins_its_twin(db_session, saved):
    """Correcting a size can reveal a second listing of it, here and in another group"""
    first, half = saved("Papaya Cartridge", "0.5g", 0.5, [(0, 20, True)], "vape")
    second, half_again = saved("Papaya Cartridge", "0.5g", 0.5, [], "vape")
    _, misread = saved("Unrelated", "5g", 5, [(1, 22, True)], "vape")
    db_session.get(Product, misread).master_product_id = second
    db_session.commit()

    _group(db_session)

    assert {p.product_id for p in db_session.query(Price)} == {half}
    assert [v.id for v in db_session.query(Product).filter(
        Product.master_product_id == first, Product.is_active.is_(True))] == [half]


def test_edibles_and_accessories_are_left_alone(db_session, saved):
    for kind in ("edible", "hardware"):
        saved("Peach 10mg", "10mg", 0.01, [(0, 18, True)], kind)
        saved("Peach 100mg", "100mg", 0.1, [(0, 60, True)], kind)
    assert not any(_group(db_session).values())


def test_reviews_watchlists_and_flags_follow(db_session, saved):
    small, _ = saved("OG Kush", "3.5g", 3.5, [(0, 40, True)])
    large, _ = saved("OG Kush", "7g", 7, [(0, 70, True)])
    user = User(email="a@example.com", username="a", hashed_password="x")
    db_session.add(user)
    db_session.flush()
    db_session.add_all([
        Review(user_id=user.id, product_id=large, rating=5, intention_type="medical", intention_tag="sleep"),
        Watchlist(user_id=user.id, product_id=small),
        Watchlist(user_id=user.id, product_id=large),
        ScraperFlag(original_name="OG Kush", brand_name="Betty", dispensary_id=saved.shops[0].id,
                    matched_product_id=small, secondary_product_id=large, confidence_score=0.8, status="auto_missed"),
    ])
    db_session.commit()

    _group(db_session)

    assert db_session.query(Review).one().product_id == small
    assert db_session.query(Watchlist).one().product_id == small
    assert db_session.query(ScraperFlag).one().status == "merged"


def test_api_lists_sizes_in_stock_and_history_per_size(client, db_session, saved):
    parent, small_v = saved("OG Kush", "3.5g", 3.5, [(0, 40, True), (1, 45, True)])
    _, large_v = saved("OG Kush", "14g", 14, [(0, 140, True)])
    saved("OG Kush", "1g", 1, [(0, 12, False)])
    _group(db_session)

    assert client.get("/api/products/search?q=og kush").json()[0]["available_weights"] == ["3.5g", "14g"]
    assert client.get("/api/products/price-gaps").json()[0]["variant_id"] == small_v
    history = client.get(f"/api/products/{large_v}/pricing-history").json()
    assert (history[0]["min"], history[0]["max"]) == (140, 140)
    whole = client.get(f"/api/products/{parent}/pricing-history").json()
    assert (whole[0]["min"], whole[0]["max"]) == (12, 140)
