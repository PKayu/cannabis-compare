"""Tests that a Dutchie page which loads no menu data is loaded again"""
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any, List

import playwright.async_api
import pytest

from services.scrapers.beehive_farmacy_scraper import BeehiveFarmacyBaseScraper

MENU = {"url": "/graphql", "data": {"data": {"filteredProducts": {"products": [
    {"Name": "Animal Mintz", "brandName": "Zion", "type": "Flower", "cName": "animal-mintz",
     "variants": [{"priceMed": 20, "option": "1g"}]},
]}}}}
EMPTY_CATEGORY = {"url": "/graphql", "data": {"data": {"filteredProducts": {"products": []}}}}


class FakePage:
    """A browser page whose successive loads make the given requests"""

    def __init__(self, loads: List[list]) -> None:
        self.loads = loads
        self.visits = 0

    async def goto(self, url: str, **_: Any) -> None:
        """Count the page load"""
        self.visits += 1

    async def wait_for_function(self, *_: Any, **__: Any) -> None:
        """Time out when this load made no requests"""
        if not self.loads[self.visits - 1]:
            raise TimeoutError

    async def evaluate(self, *_: Any) -> list:
        """The requests this load made"""
        return self.loads[self.visits - 1]

    async def _nothing(self, *_: Any, **__: Any) -> None:
        """Stand in for calls the test does not care about"""

    add_init_script = wait_for_timeout = _nothing

    def set_default_timeout(self, _: int) -> None:
        """Ignored"""

    def on(self, *_: Any) -> None:
        """Ignored"""


class StoreScraper(BeehiveFarmacyBaseScraper):
    """One store page, without age gate or scrolling"""

    store_url = "https://example.com/flower"

    async def _dismiss_age_gate(self, page: Any) -> None:
        """No age gate"""

    async def _scroll_to_load_all(self, page: Any) -> None:
        """Nothing to scroll"""

    async def scrape_promotions(self) -> list:
        """No promotions"""
        return []


@pytest.mark.asyncio
@pytest.mark.parametrize("loads,expected_visits,expected_names", [
    ([[MENU]], 1, ["Animal Mintz"]),
    ([[], [MENU]], 2, ["Animal Mintz"]),
    ([[EMPTY_CATEGORY]], 1, []),
])
async def test_only_pages_without_data_are_reloaded(monkeypatch, loads, expected_visits, expected_names) -> None:
    """A failed load is retried; an empty category is not"""
    page = FakePage(loads)

    async def new_page() -> FakePage:
        return page

    async def close() -> None:
        return None

    async def new_context(**_: Any) -> SimpleNamespace:
        return SimpleNamespace(new_page=new_page)

    async def launch(**_: Any) -> SimpleNamespace:
        return SimpleNamespace(new_context=new_context, close=close)

    @asynccontextmanager
    async def fake_playwright():
        yield SimpleNamespace(chromium=SimpleNamespace(launch=launch))

    monkeypatch.setattr(playwright.async_api, "async_playwright", fake_playwright)

    products = await StoreScraper("store").scrape_products()

    assert page.visits == expected_visits
    assert [p.name for p in products] == expected_names
