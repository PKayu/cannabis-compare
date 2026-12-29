"""Tests for marking listings that left a dispensary's menu as out of stock"""
from datetime import datetime
from typing import List

import pytest

from models import Price, Product, ScraperRun
from services.scraper_runner import ScraperRunner
from services.scrapers.base_scraper import BaseScraper, ScrapedProduct
from services.scrapers import registry
from services.scrapers.registry import register_scraper

OLD = datetime(2026, 1, 1)
MENU: List[str] = []


@pytest.fixture
def menu():
    """Register a scraper that returns whatever names are in the list"""
    @register_scraper(
        id="menu-test", name="Menu Test", dispensary_name="Menu Test",
        dispensary_location="Provo, UT", schedule_minutes=120, description="Test"
    )
    class MenuScraper(BaseScraper):
        """Returns the products named in MENU"""

        async def scrape_products(self) -> List[ScrapedProduct]:
            """One product per name"""
            return [
                ScrapedProduct(name=name, brand=f"{name} Farms", category="flower", price=40.0, weight="3.5g")
                for name in MENU
            ]

        async def scrape_promotions(self) -> list:
            """No promotions"""
            return []

    MENU.clear()
    yield MENU
    registry._scrapers.pop("menu-test", None)


def _stock(db) -> dict:
    """In-stock flag by product name"""
    db.expire_all()
    return dict(db.query(Product.name, Price.in_stock).join(Price, Price.product_id == Product.id).all())


async def _scrape(db, menu: List[str], names: List[str]) -> None:
    """Run the scraper with this menu"""
    menu[:] = names
    result = await ScraperRunner(db).run_by_id("menu-test")
    assert result["status"] == "success"


NAMES = ["Zkittlez", "Mimosa", "Durban Poison", "Granddaddy Purple"]


@pytest.mark.asyncio
async def test_vanished_listing_goes_out_of_stock_and_keeps_its_date(db_session, menu):
    """A sold-out product leaves the menu; the rest are dated as seen again"""
    await _scrape(db_session, menu, NAMES)
    db_session.query(Price).update({Price.last_updated: OLD})
    db_session.commit()

    await _scrape(db_session, menu, NAMES[:3])

    assert _stock(db_session) == {**{n: True for n in NAMES[:3]}, NAMES[3]: False}
    dates = dict(db_session.query(Product.name, Price.last_updated).join(Price, Price.product_id == Product.id))
    assert dates[NAMES[3]] == OLD
    assert all(dates[name] > OLD for name in NAMES[:3])


@pytest.mark.asyncio
async def test_returning_listing_is_back_in_stock(db_session, menu):
    """A product that reappears is for sale again"""
    await _scrape(db_session, menu, NAMES)
    await _scrape(db_session, menu, NAMES[:3])
    await _scrape(db_session, menu, NAMES)
    assert _stock(db_session)[NAMES[3]] is True


@pytest.mark.asyncio
async def test_short_run_removes_nothing_until_confirmed(db_session, menu):
    """One run with far fewer products is treated as cut short; a second one is believed"""
    await _scrape(db_session, menu, NAMES)
    await _scrape(db_session, menu, NAMES[:1])
    assert all(_stock(db_session).values())
    await _scrape(db_session, menu, NAMES[:1])
    assert _stock(db_session) == {NAMES[0]: True, **{n: False for n in NAMES[1:]}}


@pytest.mark.asyncio
async def test_other_dispensaries_are_untouched(db_session, menu):
    """Only the scraped dispensary's listings change"""
    from models import Dispensary
    await _scrape(db_session, menu, NAMES)
    other = Dispensary(name="Other", location="Ogden, UT")
    db_session.add(other)
    db_session.flush()
    variant = db_session.query(Product).filter(Product.is_master.is_(False)).first()
    db_session.add(Price(product_id=variant.id, dispensary_id=other.id, amount=10, last_updated=OLD))
    db_session.commit()
    await _scrape(db_session, menu, NAMES[:2])
    price = db_session.query(Price).filter(Price.dispensary_id == other.id).one()
    assert price.in_stock is True and price.last_updated == OLD
    assert db_session.query(ScraperRun).count() == 2
