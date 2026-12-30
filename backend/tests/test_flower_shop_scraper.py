"""Tests for The Flower Shop (iHeartJane) scraper"""
import json
from types import SimpleNamespace
from typing import Any, Callable, Dict, List

import pytest

from services.scrapers.flower_shop_scraper import FlowerShopLoganScraper


def attributes(**overrides: Any) -> Dict[str, Any]:
    """iHeartJane attributes of one product"""
    return {
        "name": "Hash Burger", "brand": "The Standard", "kind": "flower",
        "available_weights": ["eighth ounce"], "price_eighth_ounce": 48,
        "bucket_price": 48, **overrides,
    }


def parse(**overrides: Any) -> Any:
    """The single ScrapedProduct made from the attributes"""
    sa = attributes(**overrides)
    [product] = FlowerShopLoganScraper()._parse_product(sa, sa["kind"])
    return product


def test_link_opens_the_right_store() -> None:
    """The site's product pages show new visitors a store in Arizona"""
    assert parse().url == "https://theflowershopusa.com/menu/logan/flower"


def test_sale_price() -> None:
    """The site shows the sale price"""
    assert parse(special_price_eighth_ounce={"price": "48.0", "discount_price": "38.4"}).price == 38.4


def test_five_gram_pack_is_not_an_eighth() -> None:
    """5g packs are filed under eighth ounce"""
    product = parse(name="Frosted Truffle [5g]", amount="5g")
    assert (product.name, product.weight) == ("Frosted Truffle", "5g")


@pytest.mark.parametrize("name,subtype,kind,expected", [
    ("Papaya Mania", "Budder", "extract", "Papaya Mania Budder"),
    ("Night Piff | Cured Resin", "Cured Resin Cartridge", "vape", "Night Piff | Cured Resin Cartridge"),
    ("World Eater ", "Choice", "flower", "World Eater Choice"),
    ("World Eater | Choice", "Choice", "flower", "World Eater | Choice"),
    ("Space Onion", "Premium Flower", "flower", "Space Onion"),
    ("Limoncello | (33.36mg THC per mL)", "Tincture", "tincture", "Limoncello"),
])
def test_names(name: str, subtype: str, kind: str, expected: str) -> None:
    """Form and grade are in the name; lab results are not"""
    assert parse(name=name, brand_subtype=subtype, kind=kind).name == expected


def test_edible_strength_is_rounded_to_what_is_sold() -> None:
    """Lab results differ by batch, but 10mg and 20mg pieces are different products"""
    def edible(result: str) -> Any:
        return parse(
            name=f"Rest: Cherry Grape | [10pk] ({result} THC per Piece)", kind="edible",
            available_weights=[],
        )
    assert edible("9.79mg").name == edible("10.31mg").name == "Rest: Cherry Grape | [10pk] (10mg)"
    assert (edible("9.79mg").weight, edible("20.47mg").weight) == ("10mg", "20mg")


class FakePage:
    """A menu page that lists two products and loads the second on scrolling"""

    def __init__(self, loads_rest_on_visit: int) -> None:
        self.loads_rest_on_visit = loads_rest_on_visit
        self.visits = 0
        self.handlers: List[Callable] = []

    async def goto(self, *_: Any, **__: Any) -> None:
        """Count the visit"""
        self.visits += 1

    async def wait_for_function(self, *_: Any, **__: Any) -> None:
        """The page data is there at once"""

    async def wait_for_timeout(self, _: int) -> None:
        """No waiting in tests"""

    def on(self, _: str, handler: Callable) -> None:
        """Attach a response listener"""
        self.handlers.append(handler)

    def remove_listener(self, _: str, handler: Callable) -> None:
        """Detach a response listener"""
        self.handlers.remove(handler)

    async def evaluate(self, script: str) -> Any:
        """Return the page data, or answer a scroll"""
        if "scrollTo" not in script:
            return json.dumps({
                "products": [{"objectId": "1", "attributes": attributes(name="First")}],
                "cachedProducts": [{"objectId": "2"}],
            })
        if self.visits >= self.loads_rest_on_visit:
            async def body() -> dict:
                return {"products": [{"object_id": "2", "search_attributes": attributes(name="Second")}]}
            for handler in self.handlers:
                await handler(SimpleNamespace(
                    url="https://dmerch.iheartjane.com/v2/smartpage?x=1", json=body
                ))
        return None


@pytest.mark.asyncio
async def test_products_loaded_by_scrolling_are_included() -> None:
    """The first visit never loads the rest, so the page is opened again"""
    page = FakePage(loads_rest_on_visit=2)
    found = await FlowerShopLoganScraper()._fetch_kind(page, "flower")
    assert sorted(a["name"] for a in found) == ["First", "Second"]
    assert page.visits == 2


@pytest.mark.asyncio
async def test_missing_products_fail_the_run() -> None:
    """Otherwise they would be marked sold out"""
    with pytest.raises(RuntimeError, match="1 of 2 products missing"):
        await FlowerShopLoganScraper()._fetch_kind(FakePage(loads_rest_on_visit=99), "flower")
