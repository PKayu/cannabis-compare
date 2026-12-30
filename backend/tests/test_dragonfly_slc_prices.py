"""Tests for Dragonfly Salt Lake's flower, whose menu gives prices per gram"""
import pytest

from services.scrapers.dragonfly_wellness_scraper import DragonFlyWellnessSLCScraper


def prices(options, amounts, category="Flower"):
    """Parse one menu item and return its price by size"""
    item = {"Name": "Pure Plan Flower m WHITE FIRE", "type": category, "Status": "Active",
            "Options": options, "medicalPrices": amounts, "cName": "white-fire"}
    return {p.weight: p.price for p in DragonFlyWellnessSLCScraper()._parse_dutchie_product(item)}


def test_rates_become_package_prices():
    assert prices(["1g", "3.5g", "7g"], [17, 14.28, 12.14]) == {"1g": 17, "3.5g": 50, "7g": 85}


@pytest.mark.parametrize("rate, grams, total", [(15.71, "3.5g", 55), (13.56, "7g", 95), (12.8, "3.5g", 44.8)])
def test_rounding(rate, grams, total):
    assert prices([grams], [rate]) == {grams: total}


def test_package_prices_and_other_products_are_kept():
    assert prices(["3.5g", "7g"], [45, 85]) == {"3.5g": 45, "7g": 85}
    assert prices(["3.5g"], [15], category="Concentrate") == {"3.5g": 15}
