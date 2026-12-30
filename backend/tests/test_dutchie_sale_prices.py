"""Tests that a Dutchie listing on sale is saved at its sale price"""
from typing import Any, List

import pytest

from services.scrapers.beehive_farmacy_scraper import BeehiveFarmacyBaseScraper


@pytest.mark.parametrize("sale_prices, expected", [
    ([32, 48], [32, 48]),
    ([40, 48], [40, 48]),
    ([40, 60], [40, 60]),
    ([None, 48], [40, 48]),
    ([0, 75], [40, 60]),
    ([32], [32, 60]),
    ([], [40, 60]),
    (None, [40, 60]),
])
def test_sale_price_is_used_only_when_lower(sale_prices: Any, expected: List[float]) -> None:
    """Dutchie repeats the regular price in the sale field when nothing is on sale"""
    products = BeehiveFarmacyBaseScraper("test")._parse_dutchie_product({
        "Name": "Morning Haze OG", "brandName": "Great American", "type": "Flower",
        "cName": "morning-haze-og", "Options": ["1/8oz", "1/4oz"],
        "medicalPrices": [40, 60], "medicalSpecialPrices": sale_prices,
    })
    assert [p.price for p in products] == expected
    assert [p.weight for p in products] == ["1/8oz", "1/4oz"]
