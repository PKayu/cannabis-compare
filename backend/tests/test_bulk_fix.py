"""
Tests for fixing a brand or name once on the Review tab and having the same
fix apply to other products with the same bad data.

Run with: pytest backend/tests/test_bulk_fix.py -v
"""
import uuid
from types import SimpleNamespace

import pytest

from models import Brand, Dispensary, Product, ScraperFlag
from routers.auth import verify_admin
from services.normalization.bulk_fix import find_bulk_fix_matches, name_starts_with_brand
from services.normalization.flag_processor import ScraperFlagProcessor


# --- helpers ---------------------------------------------------------------

def _brand(db, name):
    """Create a Brand."""
    b = Brand(id=str(uuid.uuid4()), name=name)
    db.add(b)
    db.commit()
    return b


def _product(db, brand, name, is_active=True, sizes=0):
    """Create a parent Product, optionally with size variants on the same brand."""
    p = Product(
        id=str(uuid.uuid4()), name=name, brand_id=brand.id,
        product_type="flower", is_active=is_active, is_master=True,
    )
    db.add(p)
    db.flush()
    for i in range(sizes):
        db.add(Product(
            id=str(uuid.uuid4()), name=name, brand_id=brand.id, product_type="flower",
            is_active=is_active, is_master=False, master_product_id=p.id,
            weight=f"{i + 1}g", weight_grams=float(i + 1),
        ))
    db.commit()
    return p


def _flag(db, product, disp, brand_name="Unknown"):
    """Create a pending data_cleanup flag for a product."""
    f = ScraperFlag(
        id=str(uuid.uuid4()), original_name=product.name, brand_name=brand_name,
        dispensary_id=disp.id, matched_product_id=product.id, confidence_score=0.0,
        flag_type="data_cleanup", status="pending", issue_tags=["unknown_brand"],
        merge_reason="Data quality issues: unknown_brand",
    )
    db.add(f)
    db.commit()
    return f


@pytest.fixture
def setup(db_session):
    """A store, the Unknown brand, one flagged product and some neighbours."""
    db = db_session
    disp = Dispensary(id=str(uuid.uuid4()), name="Store", location="UT")
    db.add(disp)
    db.commit()
    unknown = _brand(db, "Unknown")
    real = _brand(db, "Tryke")

    target = _product(db, unknown, "Pure Plan Flower GEMINI", is_active=False, sizes=2)
    flag = _flag(db, target, disp)

    live_same = _product(db, unknown, "Pure Plan Flower KUSH MINTS", sizes=1)
    queued_same = _product(db, unknown, "Pure Plan Flower YAHEMI", is_active=False)
    queued_flag = _flag(db, queued_same, disp)
    other_brand_prefix = _product(db, unknown, "Pure Planet Gummies MANGO")
    different_brand = _product(db, unknown, "WholesomeCo Flower GUAVA CREAM")
    real_brand_same_prefix = _product(db, real, "Pure Plan Flower ORANGE VALLEY OG")
    hidden_no_flag = _product(db, unknown, "Pure Plan Flower OLD DUPE", is_active=False)

    return SimpleNamespace(
        db=db, disp=disp, unknown=unknown, target=target, flag=flag,
        live_same=live_same, queued_same=queued_same, queued_flag=queued_flag,
        other_brand_prefix=other_brand_prefix, different_brand=different_brand,
        real_brand_same_prefix=real_brand_same_prefix, hidden_no_flag=hidden_no_flag,
    )


# --- name_starts_with_brand ----------------------------------------------------

class TestNameStartsWithBrand:
    """Word-boundary brand prefix matching."""

    @pytest.mark.parametrize("name,brand", [
        ("Pure Plan Flower GEMINI", "Pure Plan"),
        ("pure plan flower gemini", "PURE PLAN"),
        ("Wholesome Co Flower GRAPE FRITTER", "WholesomeCo"),
        ("WholesomeCo Vape ACAPULCO GOLD", "Wholesome Co"),
        ("Pure Plan - Papaya Crush Live Rosin", "Pure Plan"),
        ("HYGGE Chews 1:1 CBD:THC RASPBERRY", "Hygge"),
        ("Boojum MCT Drops 30mL", "Boojum"),
    ])
    def test_matches(self, name, brand):
        """Brand at the front of the name matches."""
        assert name_starts_with_brand(name, brand)

    @pytest.mark.parametrize("name,brand", [
        ("Pure Planet Gummies", "Pure Plan"),
        ("Flower Pure Plan GEMINI", "Pure Plan"),
        ("Boojumbo Drops", "Boojum"),
        ("DF RAD 1:1 LIQUID SUSPENSION", "Dragonfly"),
        ("", "Pure Plan"),
        ("Pure Plan Flower", ""),
    ])
    def test_does_not_match(self, name, brand):
        """Brand inside a longer word, later in the name, or missing does not match."""
        assert not name_starts_with_brand(name, brand)


# --- preview -----------------------------------------------------------------

class TestFindMatches:
    """Which products the preview lists."""

    def test_brand_fix_finds_same_unknown_brand_with_prefix(self, setup):
        """Only Unknown-brand products whose name starts with the new brand."""
        m = find_bulk_fix_matches(setup.db, setup.target, brand_name="Pure Plan")
        ids = {e["product_id"] for e in m["brand"]}
        assert ids == {setup.live_same.id, setup.queued_same.id}
        queued = next(e for e in m["brand"] if e["product_id"] == setup.queued_same.id)
        assert queued["pending_flag_id"] == setup.queued_flag.id
        assert queued["is_active"] is False
        assert m["name"] == []

    def test_no_brand_matches_when_current_brand_is_real(self, setup):
        """Changing a real brand never spreads to other products."""
        m = find_bulk_fix_matches(setup.db, setup.real_brand_same_prefix, brand_name="Pure Plan Co")
        assert m["brand"] == []

    def test_no_brand_matches_when_brand_unchanged_or_unknown(self, setup):
        """Leaving the brand as Unknown (or blank) matches nothing."""
        assert find_bulk_fix_matches(setup.db, setup.target, brand_name="Unknown")["brand"] == []
        assert find_bulk_fix_matches(setup.db, setup.target, brand_name="  ")["brand"] == []
        assert find_bulk_fix_matches(setup.db, setup.target, brand_name=None)["brand"] == []

    def test_name_fix_finds_exact_same_name_only(self, setup):
        """A rename matches other products with the same old name."""
        twin = _product(setup.db, setup.unknown, "pure plan  flower GEMINI")
        _product(setup.db, setup.unknown, "Pure Plan Flower GEMINI #2")
        m = find_bulk_fix_matches(
            setup.db, setup.target,
            old_name="Pure Plan Flower GEMINI", new_name="Flower GEMINI",
        )
        assert [e["product_id"] for e in m["name"]] == [twin.id]

    def test_flag_preview_ignores_untouched_name(self, setup):
        """The card always sends the name; the scraped name itself is no rename."""
        twin = _product(setup.db, setup.unknown, "Pure Plan Flower GEMINI")
        m = ScraperFlagProcessor.find_bulk_matches_for_flag(
            setup.db, setup.flag.id, name="Pure Plan Flower GEMINI", brand_name="Unknown",
        )
        assert m == {"brand": [], "name": []}
        assert twin.name == "Pure Plan Flower GEMINI"


# --- saving --------------------------------------------------------------------

class TestCleanWithMatches:
    """Save & Activate with other products ticked."""

    def test_fixes_ticked_products_and_resolves_their_flags(self, setup):
        """Brand lands on parents and sizes; a waiting flag is resolved and goes live."""
        db = setup.db
        result = ScraperFlagProcessor.clean_and_activate_with_matches(
            db, setup.flag.id, "admin-1",
            also_fix_product_ids=[setup.live_same.id, setup.queued_same.id],
            name=setup.flag.original_name, brand_name="Pure Plan",
        )
        pure_plan = db.query(Brand).filter(Brand.name == "Pure Plan").one()

        for p in (setup.target, setup.live_same, setup.queued_same):
            db.refresh(p)
            assert p.brand_id == pure_plan.id
            assert p.is_active is True
            assert all(v.brand_id == pure_plan.id for v in p.variants)

        db.refresh(setup.queued_flag)
        assert setup.queued_flag.status == "cleaned"
        assert setup.queued_flag.resolved_by == "admin-1"
        assert setup.queued_flag.corrections == {"brand_name": {"from": "Unknown", "to": "Pure Plan"}}

        assert result["product_id"] == setup.target.id
        assert result["skipped"] == []
        by_id = {e["product_id"]: e for e in result["also_fixed"]}
        assert by_id[setup.live_same.id]["changes"] == ["brand_name"]
        assert by_id[setup.live_same.id]["flag_resolved"] is False
        assert by_id[setup.queued_same.id]["flag_resolved"] is True
        assert by_id[setup.queued_same.id]["flag_id"] == setup.queued_flag.id

    def test_ids_outside_the_match_list_are_skipped(self, setup):
        """A request can't push a fix onto products the rules don't match."""
        db = setup.db
        bad = [setup.other_brand_prefix.id, setup.real_brand_same_prefix.id, setup.hidden_no_flag.id]
        result = ScraperFlagProcessor.clean_and_activate_with_matches(
            db, setup.flag.id, "admin-1",
            also_fix_product_ids=bad + [setup.live_same.id],
            brand_name="Pure Plan",
        )
        assert sorted(result["skipped"]) == sorted(bad)
        assert [e["product_id"] for e in result["also_fixed"]] == [setup.live_same.id]
        for p in (setup.other_brand_prefix, setup.hidden_no_flag):
            db.refresh(p)
            assert p.brand_id == setup.unknown.id

    def test_unticked_products_are_left_alone(self, setup):
        """Without ids it behaves exactly like before."""
        db = setup.db
        result = ScraperFlagProcessor.clean_and_activate_with_matches(
            db, setup.flag.id, "admin-1", brand_name="Pure Plan",
        )
        assert result["also_fixed"] == []
        db.refresh(setup.live_same)
        db.refresh(setup.queued_flag)
        assert setup.live_same.brand_id == setup.unknown.id
        assert setup.queued_flag.status == "pending"

    def test_rename_applies_to_same_named_products(self, setup):
        """A name fix renames the twin and its sizes."""
        db = setup.db
        twin = _product(db, setup.unknown, "Pure Plan Flower GEMINI", sizes=1)
        result = ScraperFlagProcessor.clean_and_activate_with_matches(
            db, setup.flag.id, "admin-1",
            also_fix_product_ids=[twin.id],
            name="Flower GEMINI", brand_name="Pure Plan",
        )
        db.refresh(twin)
        assert twin.name == "Flower GEMINI"
        assert all(v.name == "Flower GEMINI" for v in twin.variants)
        # Also a brand match, so both fixes land
        assert result["also_fixed"][0]["changes"] == ["brand_name", "name"]

    def test_resolved_flag_rejected_before_touching_others(self, setup):
        """An already-resolved flag raises and changes nothing."""
        db = setup.db
        setup.flag.status = "cleaned"
        db.commit()
        with pytest.raises(ValueError):
            ScraperFlagProcessor.clean_and_activate_with_matches(
                db, setup.flag.id, "admin-1",
                also_fix_product_ids=[setup.live_same.id], brand_name="Pure Plan",
            )
        db.rollback()
        db.refresh(setup.live_same)
        assert setup.live_same.brand_id == setup.unknown.id

    def test_plain_clean_moves_sizes_to_new_brand(self, setup):
        """clean_and_activate keeps a product's sizes on its new brand."""
        db = setup.db
        ScraperFlagProcessor.clean_and_activate(db, setup.flag.id, "admin-1", brand_name="Pure Plan")
        db.refresh(setup.target)
        assert setup.target.variants
        assert all(v.brand_id == setup.target.brand_id for v in setup.target.variants)


# --- API ------------------------------------------------------------------------

@pytest.fixture
def admin(client, test_app, monkeypatch):
    """An API client signed in as an admin."""
    monkeypatch.setitem(
        test_app.dependency_overrides, verify_admin, lambda: SimpleNamespace(id="admin-1", is_admin=True)
    )
    return client


class TestEndpoints:
    """The preview and save endpoints."""

    def test_preview_and_save(self, admin, setup):
        """Preview lists the matches; saving with them fixes them all."""
        res = admin.get(
            f"/api/admin/flags/{setup.flag.id}/bulk-matches",
            params={"brand_name": "Pure Plan", "name": setup.flag.original_name},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 2
        ids = [e["product_id"] for e in body["brand"]]

        res = admin.post(
            f"/api/admin/flags/clean/{setup.flag.id}",
            json={"brand_name": "Pure Plan", "name": setup.flag.original_name, "also_fix_product_ids": ids},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "cleaned"
        assert len(body["also_fixed"]) == 2
        assert body["skipped"] == []

    def test_preview_unknown_flag_is_404(self, admin):
        """A missing flag gives 404."""
        res = admin.get("/api/admin/flags/nope/bulk-matches", params={"brand_name": "X"})
        assert res.status_code == 404

    def test_preview_requires_admin(self, client, setup):
        """Not signed in: refused."""
        res = client.get(f"/api/admin/flags/{setup.flag.id}/bulk-matches")
        assert res.status_code in (401, 403)
