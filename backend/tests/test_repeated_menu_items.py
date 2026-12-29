"""Tests for menus that repeat items, within one run and from run to run"""
from typing import List

import pytest

from models import Price, Product
from services.scraper_runner import ScraperRunner
from services.scrapers import registry
from services.scrapers.base_scraper import BaseScraper, ScrapedProduct
from services.scrapers.registry import register_scraper

MENU: List[ScrapedProduct] = []


@pytest.fixture
def menu():
    """Register a scraper that returns the products in MENU"""
    @register_scraper(
        id="repeat-test", name="Repeat Test", dispensary_name="Repeat Test",
        dispensary_location="Provo, UT", schedule_minutes=120, description="Test"
    )
    class RepeatScraper(BaseScraper):
        """Returns MENU"""

        async def scrape_products(self) -> List[ScrapedProduct]:
            """The current menu"""
            return list(MENU)

        async def scrape_promotions(self) -> list:
            """No promotions"""
            return []

    MENU.clear()
    yield MENU
    registry._scrapers.pop("repeat-test", None)


def _item(name: str, price: float, in_stock: bool, category: str = "flower") -> ScrapedProduct:
    """One menu entry"""
    return ScrapedProduct(
        name=name, brand="Betty", category=category, price=price, in_stock=in_stock,
        weight=None if category == "hardware" else "7g", url=f"https://example.com/{price}",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("sold_out_last", [True, False])
async def test_sold_out_twin_does_not_hide_the_available_one(db_session, menu, sold_out_last: bool) -> None:
    """The available entry wins whichever order the menu lists them in"""
    menu[:] = [_item("Blue Dream", 59.5, True), _item("Blue Dream", 70.0, False)]
    if not sold_out_last:
        menu.reverse()

    result = await ScraperRunner(db_session).run_by_id("repeat-test")

    assert result["status"] == "success"
    price = db_session.query(Price).one()
    assert (price.amount, price.in_stock, price.product_url) == (59.5, True, "https://example.com/59.5")


@pytest.mark.asyncio
async def test_accessories_are_not_added_again(db_session, menu) -> None:
    """Scraping the same accessories twice adds nothing, and similar ones stay apart"""
    menu[:] = [_item("Peak Pro Glass Black", 90.0, True, "hardware"), _item("Peak Pro Glass Blue", 95.0, True, "hardware")]

    await ScraperRunner(db_session).run_by_id("repeat-test")
    first = {p.id for p in db_session.query(Product)}
    await ScraperRunner(db_session).run_by_id("repeat-test")

    assert {p.id for p in db_session.query(Product)} == first
    assert db_session.query(Product).filter(Product.is_master.is_(True)).count() == 2
