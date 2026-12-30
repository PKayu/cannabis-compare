"""Tests for comparing edibles by the strength of the whole package"""
import pytest

from models import Brand, Dispensary, Price, Product
from services.normalization.matcher import ProductMatcher
from services.normalization.name_cleaner import clean_product_name
from services.normalization.weight_parser import package_strength
from services.scraper_runner import ScraperRunner
from services.scrapers.base_scraper import ScrapedProduct
from services.scrapers.registry import ScraperRegistry
from services.size_grouping import clean_saved_names, group_saved_edibles
import main  # Registers the scrapers


@pytest.mark.parametrize("raw, expected", [
    ("DF Tablet MINT 10mg (20ct) Price", "DF Tablet MINT 10mg (20ct)"),
    ("Betty Flower TUSCAN GELATO Price*", "Betty Flower TUSCAN GELATO"),
    ("Hi Variety Budder PAPAYA MANIA Price***", "Hi Variety Budder PAPAYA MANIA"),
    ("DF POD PAPAYA BOMB Cured Resin (Price)", "DF POD PAPAYA BOMB Cured Resin"),
    ("Pure Plan Vape SOUTHERN PEACH Craft (Price) BHO", "Pure Plan Vape SOUTHERN PEACH Craft BHO"),
    ("Half Price Haze", "Half Price Haze"),
    ("Priceless OG", "Priceless OG"),
])
def test_town_is_taken_out_of_names(raw, expected):
    assert clean_product_name(raw) == expected


@pytest.mark.parametrize("name, weight, convention, expected", [
    ("Orange Bites 10pk", "50mg", "weight", "500mg"),
    ("Mint Tablets 40pk", "2.5mg", "weight", "100mg"),
    ("Orange X Bites | 10pk", "0.5g", "name", "500mg"),
    ("Grapefruit | 100mg - 15 Count", "1.5g", "name", "1500mg"),
    ("RSO Capsule 40mg 30ct", "N/A", "name", "1200mg"),
    ("Bliss (THC:41.22mg CBD:41.72mg) 10ct", None, "name", "412mg"),
    ("DF Tablet 2.5mg 40pcs - MINT", "0.0966g", None, "97mg"),
    # Not enough to go on
    ("Blueberry Tincture", "300mg", "weight", "300mg"),
    ("CBD Green Apple 26.4mg 30ct", None, "name", None),
    ("Jack Herer Gummies 10pk", None, "name", None),
    ("Orange Bites 10pk", "each", "weight", "each"),
])
def test_package_strength(name, weight, convention, expected):
    assert package_strength(name, weight, convention) == expected


def _match(name, strength, master, strengths, brands=("Betty", "Betty")) -> str:
    """How an edible matches one saved product"""
    return ProductMatcher.score_match(name, master, *brands, strength, strengths, "edible")[1]


def test_same_edible_worded_differently():
    assert _match("Betty Chews PEACH MANGO 40mg (20ct)", 0.8, "Peach Mango Gummies 20pk", {0.75}) == "auto_merge"


@pytest.mark.parametrize("name, strength, brand", [
    ("Betty Chews PEACH MANGO 10mg (20ct)", 0.2, "Betty"),
    ("Betty Chews PEACH MANGO 80mg (10ct)", 0.8, "Betty"),
    ("Betty Chews PEACH 40mg (20ct)", 0.8, "Betty"),
    ("Betty Live Rosin Chews PEACH MANGO 40mg (20ct)", 0.8, "Betty"),
    ("Chews PEACH MANGO 40mg (20ct)", 0.8, "Hygge"),
])
def test_other_edibles_stay_apart(name, strength, brand):
    assert _match(name, strength, "Peach Mango Gummies 20pk", {0.8}, (brand, "Betty")) != "auto_merge"


@pytest.mark.asyncio
async def test_import_saves_strength_per_package(db_session, monkeypatch):
    """Curaleaf states mg per piece, and flower must not be touched"""
    async def menu(self):
        return [
            ScrapedProduct(name="Orange Bites 10pk", brand="Select", category="edible",
                           price=45, weight="50mg", url="https://example.com/1"),
            ScrapedProduct(name="Blue Dream 2pk", brand="Select", category="flower",
                           price=45, weight="3.5g", url="https://example.com/2"),
        ]

    async def no_promotions(self):
        return []

    scraper = ScraperRegistry.get("curaleaf-lehi").scraper_class
    monkeypatch.setattr(scraper, "scrape_products", menu)
    monkeypatch.setattr(scraper, "scrape_promotions", no_promotions)
    await ScraperRunner(db_session).run_by_id("curaleaf-lehi")

    saved = db_session.query(Product.weight).join(Price, Price.product_id == Product.id)
    assert {weight for weight, in saved} == {"500mg", "3.5g"}


def test_migration_states_what_the_scrapers_do():
    """A strength saved one way and scraped another would split products again"""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).parents[1] / "alembic/versions/20261230_000002_clean_names_and_edible_strengths.py"
    spec = importlib.util.spec_from_file_location("clean_names", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    declared = {c.dispensary_name: c.scraper_class.piece_strength for c in ScraperRegistry.get_all().values()}
    # Other tests load the retired WholesomeCo scraper, which takes its place in the registry
    declared["WholesomeCo"] = main.WholesomeCoPlaywrightScraper.piece_strength
    for dispensary, convention in migration._PIECE_STRENGTH.items():
        assert declared[dispensary] == convention, dispensary
    left_out = {name for name, convention in declared.items() if convention} - set(migration._PIECE_STRENGTH)
    assert not left_out


@pytest.fixture
def saved(db_session):
    """Adds an edible with one listing, and returns its listing"""
    brand = Brand(name="Betty")
    db_session.add(brand)
    db_session.flush()
    stores = {}

    def add(name, weight, grams, store, parent=None):
        if store not in stores:
            stores[store] = Dispensary(name=store, location="Utah")
            db_session.add(stores[store])
        if parent is None:
            parent = Product(name=name, product_type="edible", brand_id=brand.id, is_master=True)
            db_session.add(parent)
            db_session.flush()
        variant = Product(name=name, product_type="edible", brand_id=brand.id, is_master=False,
                          master_product_id=parent.id, weight=weight, weight_grams=grams)
        db_session.add(variant)
        db_session.flush()
        price = Price(product_id=variant.id, dispensary_id=stores[store].id, amount=50, in_stock=True)
        db_session.add(price)
        db_session.commit()
        return price

    return add


_STORES = {"Piece": "weight", "Package": "name"}


def _group(db_session):
    counts = group_saved_edibles(db_session.connection(), _STORES)
    db_session.commit()
    return counts


def test_saved_edibles_meet_on_one_page(db_session, saved):
    piece = saved("Betty Chews SWEET PLUM 40mg (20ct)", "40mg", 0.04, "Piece")
    package = saved("Sweet Plum Gummies 20pk", "0.8g", 0.8, "Package")
    weaker = saved("Sweet Plum Gummies 20pk", "200mg", 0.2, "Package")

    assert _group(db_session)["products_folded"] == 1
    assert piece.product_id == package.product_id
    assert piece.product.weight == "800mg"
    assert weaker.product.master_product_id != piece.product.master_product_id


def test_strength_shared_by_stores_that_count_differently_is_left_alone(db_session, saved):
    """100mg is one piece at one store and the package at the other"""
    shared = saved("Jack Herer Gummies 10pk", "100mg", 0.1, "Piece")
    db_session.add(Price(product_id=shared.product_id, amount=25, in_stock=True,
                         dispensary=Dispensary(name="Package", location="Utah")))
    db_session.commit()
    weaker = saved("Jack Herer Gummies 10pk", "10mg", 0.01, "Piece", parent=shared.product.master_product)

    _group(db_session)
    assert shared.product.weight == "100mg"
    assert weaker.product.weight == "100mg"
    assert weaker.product_id != shared.product_id


def test_saved_names_lose_the_town(db_session, saved):
    listing = saved("Betty Chews SWEET PLUM 40mg (20ct) Price", "40mg", 0.04, "Piece")
    clean_saved_names(db_session.connection())
    db_session.commit()
    assert listing.product.name == "Betty Chews SWEET PLUM 40mg (20ct)"


def test_migrations_form_one_line():
    """A reused revision id stops the server from starting"""
    from pathlib import Path

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    assert len(ScriptDirectory.from_config(config).get_heads()) == 1
