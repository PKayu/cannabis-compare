"""Tests for the Curaleaf (SweedPOS) scraper"""
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any, List

import pytest

from services.scrapers.curaleaf_scraper import CuraleafLehiScraper


def raw_product(form: str = "Gummies", **variant: Any) -> dict:
    """A SweedPOS "Strawberry" with one variant, whose fields can be replaced"""
    return {
        "id": 1, "name": "Strawberry", "brand": {"name": "Select"},
        "category": {"id": 1855, "name": "Edibles"},
        "productType": {"name": form}, "qualityLine": None,
        "variants": [{
            "id": 77, "name": "10mg ea | 10-Pack | PR.1", "price": 20.0, "promoPrice": None,
            "unitSize": {"value": 10.0, "unitAbbr": "MG"}, "unitsInPackage": 10,
            "availableQty": 3, "labTests": None, **variant,
        }],
    }


def parse(raw: dict, category: str = "edible") -> Any:
    """The single ScrapedProduct made from a raw product"""
    [product] = CuraleafLehiScraper()._parse_product(raw, category)
    return product


def test_name_says_form_and_pack_size() -> None:
    """Packs of different sizes must not share a name"""
    product = parse(raw_product())
    assert (product.name, product.weight) == ("Strawberry Gummies 10pk", "10mg")


def test_ratio_wording_and_whole_flower_are_left_out() -> None:
    """They describe every such product, so they would only hinder matching"""
    single = {"unitsInPackage": 1, "name": "3.5g | A1"}
    assert parse(raw_product(form="Ratioed Balm", **single)).name == "Strawberry Balm"
    assert parse(raw_product(form="Whole Flower", **single)).name == "Strawberry"


def test_flower_grade_is_part_of_the_name() -> None:
    """Tops and Choice of one strain have different prices"""
    raw = {**raw_product(form="Whole Flower", unitsInPackage=1), "qualityLine": {"name": "Tops"}}
    assert parse(raw).name == "Strawberry Tops"


@pytest.mark.parametrize("label,size,expected", [
    ("14g | MidB261027", {"value": 28.0, "unitAbbr": "G"}, "14g"),  # the label is right
    ("0mg ea | 15-Pack", {"value": 0.0001, "unitAbbr": "MG"}, "each"),
    ("Black", {"value": 1.0, "unitAbbr": "EA"}, "each"),
    ("Batch 9", {"value": 3.5, "unitAbbr": "G"}, "3.5g"),
])
def test_weight(label: str, size: dict, expected: str) -> None:
    """The label shoppers see decides the weight"""
    assert parse(raw_product(name=label, unitSize=size)).weight == expected


def test_sale_price_and_link() -> None:
    """The sale price is what shoppers pay, and the link opens this store"""
    product = parse(raw_product(promoPrice=18.0))
    assert product.price == 18.0
    assert product.url == (
        "https://ut.curaleaf.com/shop/utah/curaleaf-ut-lehi/menu/1855/strawberry-77"
    )


class FakePage:
    """A browser page that gives each load the next of the listed outcomes"""

    def __init__(self, outcomes: List[Any]) -> None:
        self.outcomes = outcomes
        self.urls: List[str] = []

    async def goto(self, url: str, **_: Any) -> SimpleNamespace:
        """Record the visit"""
        self.urls.append(url)
        return SimpleNamespace(status=404 if self.outcomes[0] == 404 else 200)

    @asynccontextmanager
    async def expect_response(self, *_: Any, **__: Any):
        """Yield the next product list, or time out"""
        async def body() -> dict:
            return outcome

        async def value() -> SimpleNamespace:
            return SimpleNamespace(status=200, json=body)

        outcome = self.outcomes[0]
        info = SimpleNamespace(value=value())
        try:
            yield info
        finally:
            self.outcomes.pop(0)
            if not isinstance(outcome, dict):
                info.value.close()
        if outcome is None:
            info.value.close()
            raise TimeoutError


def menu_page(product_id: int, total: int = 25) -> dict:
    """One page of a product list"""
    raw = raw_product()
    raw["variants"][0]["id"] = product_id
    return {"total": total, "pageSize": 24, "list": [raw]}


@pytest.mark.asyncio
async def test_every_page_is_read_and_failed_loads_are_retried() -> None:
    """Page 1 fails once; page 2 repeats an item from page 1"""
    second = menu_page(2)
    second["list"] += menu_page(1)["list"]
    page = FakePage([None, menu_page(1), second])

    products = await CuraleafLehiScraper()._fetch_category(page, 1855, "edibles-1855", "edible")

    assert [url[-6:] for url in page.urls] == ["page=1", "page=1", "page=2"]
    assert [p.raw_data["_variant_id"] for p in products] == [1, 2]


@pytest.mark.asyncio
async def test_missing_page_fails_the_run() -> None:
    """Otherwise everything on that page would be marked sold out"""
    with pytest.raises(RuntimeError, match="No products loaded"):
        await CuraleafLehiScraper()._fetch_category(
            FakePage([menu_page(1), None, None, None]), 1855, "edibles-1855", "edible"
        )


@pytest.mark.asyncio
async def test_category_the_store_does_not_have_is_skipped() -> None:
    """A 404 is an answer, not a failure"""
    page = FakePage([404])
    assert await CuraleafLehiScraper()._fetch_category(page, 1, "none-1", "edible") == []
    assert len(page.urls) == 1
