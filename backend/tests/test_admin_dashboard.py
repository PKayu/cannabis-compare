"""Tests for the admin dashboard endpoints and undoing wrong automatic matches."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from models import Brand, Dispensary, Price, Product, ScraperFlag, ScraperRun
from routers.admin_flags import _compute_duplicate_pairs
from routers.auth import verify_admin
from services.normalization.scorer import ConfidenceScorer
from services.product_merge import merge_product_pair
from services.quality.price_check import find_suspicious_prices
from services.scrapers.base_scraper import ScrapedProduct


@pytest.fixture
def admin(client, test_app, monkeypatch):
    """An API client signed in as an admin."""
    # A stand-in for the signed-in admin User, as verify_admin returns it
    monkeypatch.setitem(
        test_app.dependency_overrides, verify_admin, lambda: SimpleNamespace(id="admin-1", is_admin=True)
    )
    return client


@pytest.fixture
def stores(db_session) -> list[Dispensary]:
    """Three stores."""
    rows = [Dispensary(name=f"Store {i}", location="UT") for i in range(3)]
    db_session.add_all(rows)
    db_session.commit()
    return rows


def _product(db, name: str, brand: str = "Tryke", kind: str = "flower", active: bool = True) -> Product:
    """Add a parent product."""
    row = db.query(Brand).filter(Brand.name == brand).first() or Brand(name=brand)
    db.add(row)
    db.flush()
    parent = Product(name=name, brand_id=row.id, product_type=kind, is_master=True, is_active=active)
    db.add(parent)
    db.commit()
    return parent


def _listing(db, parent: Product, store: Dispensary, amount: float, grams: float = 3.5,
             url: str | None = None, in_stock: bool = True) -> Price:
    """Add a store's price for one size of a product."""
    variant = db.query(Product).filter(
        Product.master_product_id == parent.id, Product.weight_grams == grams
    ).first()
    if not variant:
        variant = Product(
            name=parent.name, brand_id=parent.brand_id, product_type=parent.product_type,
            is_master=False, master_product_id=parent.id, weight=f"{grams}g", weight_grams=grams,
        )
        db.add(variant)
        db.flush()
    price = Price(product_id=variant.id, dispensary_id=store.id, amount=amount,
                  in_stock=in_stock, product_url=url)
    db.add(price)
    db.commit()
    return price


def _parent_id(db, price: Price) -> str:
    """The product a price belongs to now."""
    db.refresh(price)
    return db.query(Product).filter(Product.id == price.product_id).one().master_product_id


# --- Price check ---

def test_two_stores_are_enough_to_spot_a_wrong_price(db_session, stores) -> None:
    odd, fine = _product(db_session, "Blue Dream"), _product(db_session, "Gelato")
    _listing(db_session, odd, stores[0], 20)
    _listing(db_session, odd, stores[1], 60)
    _listing(db_session, fine, stores[0], 40)
    _listing(db_session, fine, stores[1], 50)

    [found] = find_suspicious_prices(db_session)
    assert (found["product_name"], found["ratio"]) == ("Blue Dream", 3.0)
    assert found["lowest"]["dispensary_name"] == "Store 0"
    assert found["highest"]["price"] == 60


def test_price_check_ignores_other_sizes_sold_out_and_hidden(db_session, stores) -> None:
    parent = _product(db_session, "Blue Dream")
    _listing(db_session, parent, stores[0], 20)
    _listing(db_session, parent, stores[1], 90, grams=28.0)
    _listing(db_session, parent, stores[2], 90, in_stock=False)
    hidden = _product(db_session, "Hidden", active=False)
    _listing(db_session, hidden, stores[0], 10)
    _listing(db_session, hidden, stores[1], 90)
    assert find_suspicious_prices(db_session) == []


def test_a_checked_price_leaves_the_list_until_it_changes(admin, db_session, stores) -> None:
    parent = _product(db_session, "Blue Dream")
    _listing(db_session, parent, stores[0], 20)
    high = _listing(db_session, parent, stores[1], 60)
    [found] = admin.get("/api/admin/price-check").json()

    response = admin.post(f"/api/admin/price-check/{found['variant_id']}/correct")
    assert response.status_code == 200
    assert admin.get("/api/admin/price-check").json() == []
    assert admin.get("/api/admin/dashboard").json()["prices"]["suspicious"] == 0
    checked = db_session.query(ScraperFlag).filter(ScraperFlag.flag_type == "price_check").one()
    assert (checked.status, checked.resolved_by) == ("dismissed", "admin-1")

    high.amount = 75
    db_session.commit()
    [again] = admin.get("/api/admin/price-check").json()
    assert again["highest"]["price"] == 75


def test_marking_a_size_not_on_the_price_check_is_refused(admin, db_session, stores) -> None:
    assert admin.post("/api/admin/price-check/missing/correct").status_code == 404


# --- Cleaning up a flagged product ---

def _dirty(db, stores) -> tuple[Product, ScraperFlag]:
    """A hidden product with a bad brand, waiting for cleanup."""
    parent = _product(db, "Blue Dream 3.5g", brand="N/A", active=False)
    _listing(db, parent, stores[0], 40)
    flag = ScraperFlag(
        original_name="Blue Dream 3.5g", brand_name="N/A", original_category="flower",
        dispensary_id=stores[0].id, matched_product_id=parent.id,
        confidence_score=0.0, status="pending", flag_type="data_cleanup",
    )
    db.add(flag)
    db.commit()
    return parent, flag


def test_save_and_activate_saves_the_edits_and_resolves_the_flag(admin, db_session, stores) -> None:
    parent, flag = _dirty(db_session, stores)
    response = admin.post(
        f"/api/admin/flags/clean/{flag.id}", json={"name": "Blue Dream", "brand_name": "Tryke"}
    )
    assert response.status_code == 200
    db_session.refresh(parent)
    db_session.refresh(flag)
    assert (parent.name, parent.brand.name, parent.is_active) == ("Blue Dream", "Tryke", True)
    assert (flag.status, flag.resolved_by) == ("cleaned", "admin-1")


def test_keeping_an_automatic_match_resolves_it(admin, db_session, stores) -> None:
    _, _, _, flag = _matched(db_session, stores)
    assert admin.post(f"/api/admin/flags/dismiss/{flag.id}", json={}).status_code == 200
    db_session.refresh(flag)
    assert (flag.status, flag.resolved_by) == ("dismissed", "admin-1")


# --- Undoing an automatic match ---

URL = "https://store1.example/blue-dream-live"


def _matched(db, stores) -> tuple[Product, Price, Price, ScraperFlag]:
    """Two stores' listings on one product, the second matched wrongly."""
    parent = _product(db, "Blue Dream")
    right = _listing(db, parent, stores[0], 40, url="https://store0.example/blue-dream")
    wrong = _listing(db, parent, stores[1], 45, url=URL)
    flag = ScraperFlag(
        original_name="Blue Dream", brand_name="Tryke", original_category="flower",
        original_weight="3.5g", original_url=URL, original_thc=21.0,
        dispensary_id=stores[1].id, matched_product_id=parent.id,
        confidence_score=1.0, status="auto_merged",
    )
    db.add(flag)
    db.commit()
    return parent, right, wrong, flag


def _scrape(db, store: Dispensary) -> str:
    """Save the wrongly matched listing again and return its product."""
    variant_id, _ = ConfidenceScorer.process_scraped_product(
        db, ScrapedProduct(name="Blue Dream", brand="Tryke", category="flower",
                           price=45, weight="3.5g", url=URL), store.id)
    db.commit()
    return db.query(Product).filter(Product.id == variant_id).one().master_product_id


def test_wrong_match_is_separated_and_stays_separate(admin, db_session, stores) -> None:
    parent, right, wrong, flag = _matched(db_session, stores)
    response = admin.post(f"/api/admin/flags/reject-auto-merge/{flag.id}", json={})
    assert response.status_code == 200
    new_id = response.json()["product_id"]

    assert _parent_id(db_session, right) == parent.id
    assert _parent_id(db_session, wrong) == new_id != parent.id
    db_session.refresh(flag)
    assert (flag.status, flag.resolved_by) == ("rejected", "admin-1")

    # The names are identical, so only the rejection keeps them apart
    assert _scrape(db_session, stores[1]) == new_id
    assert _scrape(db_session, stores[2]) == parent.id
    # Nor does the duplicate scan suggest the pair again
    assert admin.post("/api/admin/products/duplicate-scan").json()["created"] == 0


def test_merging_the_products_again_ends_the_separation(admin, db_session, stores) -> None:
    parent, _, _, flag = _matched(db_session, stores)
    new_id = admin.post(f"/api/admin/flags/reject-auto-merge/{flag.id}", json={}).json()["product_id"]
    merge_product_pair(db_session, winner_id=parent.id, loser_id=new_id)
    db_session.commit()
    assert _scrape(db_session, stores[1]) == parent.id


def test_separation_survives_other_merges(admin, db_session, stores) -> None:
    parent, _, _, flag = _matched(db_session, stores)
    new_id = admin.post(f"/api/admin/flags/reject-auto-merge/{flag.id}", json={}).json()["product_id"]
    other = _product(db_session, "Blue Dream")
    merge_product_pair(db_session, winner_id=other.id, loser_id=parent.id)
    db_session.commit()
    assert _scrape(db_session, stores[1]) == new_id


def test_another_listing_of_the_store_is_not_moved(admin, db_session, stores) -> None:
    parent, _, wrong, flag = _matched(db_session, stores)
    wrong.product_url = "https://store1.example/another-listing"
    db_session.commit()
    response = admin.post(f"/api/admin/flags/reject-auto-merge/{flag.id}", json={})
    assert (response.status_code, response.json()["product_id"]) == (200, None)
    assert _parent_id(db_session, wrong) == parent.id
    # The original listing still gets a product of its own if it comes back
    assert _scrape(db_session, stores[1]) != parent.id


def test_a_listing_without_a_link_can_be_separated(admin, db_session, stores) -> None:
    parent, _, wrong, flag = _matched(db_session, stores)
    wrong.product_url = None
    db_session.commit()
    admin.post(f"/api/admin/flags/reject-auto-merge/{flag.id}", json={})
    assert _parent_id(db_session, wrong) != parent.id


def test_an_only_listing_cannot_be_separated(admin, db_session, stores) -> None:
    parent, right, wrong, flag = _matched(db_session, stores)
    db_session.delete(right)
    db_session.commit()
    response = admin.post(f"/api/admin/flags/reject-auto-merge/{flag.id}", json={})
    assert response.status_code == 400
    assert "only listing" in response.json()["detail"]
    assert _parent_id(db_session, wrong) == parent.id


def test_bulk_undo_separates_too(admin, db_session, stores) -> None:
    parent, _, wrong, flag = _matched(db_session, stores)
    response = admin.post("/api/admin/flags/bulk-action",
                          json={"flag_ids": [flag.id], "action": "reject_auto_merge"})
    assert response.json()["success_count"] == 1
    assert _parent_id(db_session, wrong) != parent.id


# --- Review queue ---

def test_automatic_matches_are_not_crowded_out_by_pending_flags(admin, db_session, stores) -> None:
    *_, flag = _matched(db_session, stores)
    db_session.add_all([
        ScraperFlag(original_name=f"P{i}", brand_name="B", confidence_score=0.7,
                    status="pending", flag_type="duplicate_pair")
        for i in range(5)
    ])
    db_session.commit()
    found = admin.get("/api/admin/flags/pending", params={"status": "auto_merged", "limit": 3}).json()
    assert [f["id"] for f in found] == [flag.id]


def test_duplicate_scan_continues_where_the_last_one_stopped(admin, db_session, stores) -> None:
    # Pairs of near-identical names; the first pair is sold out
    for i, name in enumerate(("Sour Diesel", "Purple Punch", "Lemon Haze")):
        for suffix in ("", " Premium Flower"):
            parent = _product(db_session, name + suffix)
            _listing(db_session, parent, stores[0], 40, in_stock=i > 0)
    pairs = _compute_duplicate_pairs(db_session)
    assert len(pairs) == 3
    assert "Sour Diesel" in pairs[-1]["product_a_name"]  # sold out goes last

    scan = "/api/admin/products/duplicate-scan"
    first = admin.post(scan, params={"limit": 2}).json()
    assert (first["created"], first["remaining"]) == (2, 1)
    second = admin.post(scan, params={"limit": 2}).json()
    assert (second["created"], second["skipped_existing"], second["remaining"]) == (1, 2, 0)


# --- Numbers ---

def test_store_state_counts_only_scheduled_stores(admin, db_session) -> None:
    now = datetime.utcnow()
    for sid, status, hours in (
        ("zion-medicinal", "error", 30), ("zion-medicinal", "success", 1),
        ("bloc-st-george", "success", 7), ("bloc-st-george", "error", 1),
        ("beehive-slc", "success", 20), ("flower-shop-logan", "error", 1),
    ):
        db_session.add(ScraperRun(scraper_id=sid, scraper_name=sid, status=status,
                                  products_found=10, started_at=now - timedelta(hours=hours)))
    db_session.commit()
    health = {h["scraper_id"]: h for h in admin.get("/api/admin/scrapers/health").json()}
    assert health["zion-medicinal"]["state"] == "healthy"
    assert health["bloc-st-george"]["state"] == "failed"
    assert health["beehive-slc"]["state"] == "late"
    assert health["wholesomeco"]["state"] == "late"  # scheduled but never succeeded
    assert health["flower-shop-logan"]["state"] == "off"
    assert health["curaleaf-payson"]["state"] == "off"
    assert health["zion-medicinal"]["last_run_at"].endswith("Z")
    assert health["zion-medicinal"]["recent_statuses"] == ["success", "error"]


def test_quality_counts_only_what_shoppers_can_buy(admin, db_session, stores) -> None:
    _listing(db_session, _product(db_session, "No THC listed"), stores[0], 40)
    _listing(db_session, _product(db_session, "Sold out"), stores[0], 40, in_stock=False)
    _listing(db_session, _product(db_session, "Grinder", kind="hardware", brand="Unknown"), stores[0], 40)
    _listing(db_session, _product(db_session, "Gummies", kind="edible", brand="Unknown"), stores[0], 40)
    _listing(db_session, _product(db_session, "Hidden", active=False), stores[0], 40)
    assert admin.get("/api/admin/scrapers/quality/metrics").json() == {
        "thc_product_count": 1, "missing_thc_count": 1, "missing_thc_pct": 100.0,
        "unknown_brand_count": 1,
    }
    assert admin.get("/api/admin/dashboard").json()["products"] == {
        "in_stock": 3, "hidden_in_stock": 1,
    }
    coverage = admin.get("/api/admin/products/dispensary-coverage").json()
    assert (coverage["sold_out"], coverage["single_dispensary"]) == (1, 3)


def test_removed_admin_pages_are_gone(admin) -> None:
    for path in ("/scrapers/dashboard", "/scrapers/list", "/api/admin/scrapers/scheduler/status",
                 "/api/admin/flags/analytics", "/api/admin/outliers"):
        assert admin.get(path).status_code == 404
