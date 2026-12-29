"""Tests that different products with similar names stay apart, and the same product still matches"""
import pytest

from services.normalization.matcher import ProductMatcher
from services.normalization.product_identity import CONFLICT, INCOMPLETE, SAME, compare_identity


@pytest.mark.parametrize("name_a,name_b,brand", [
    ("DF Flower BLACK MAPLE Price", "DF Flower BLACK CHERRY Price", "Dragonfly"),
    ("Riverside Farm Vape 1g AIO RAINBOW BELTS Price", "Riverside Farm Vape 1g AIO BLUE RAZZ SLUSH Price", "Riverside Farm"),
    ("Riverside Farm Vape 1g BLUEBERRY DIESEL Price", "Riverside Farm Vape 1g BLACKBERRY DIESEL Price", "Riverside Farm"),
    ("Lychee Lush – 1g Cured Resin Vape Cartridge", "Kush Mints Cured Resin 1G | Vape Cart", "Hi Variety"),
    ("Inferno OG | Live Rosin Badder Concentrate", "Big Debbie | Live Rosin Badder Concentrate", "Moxie"),
    ("Mom Genes | Cured Resin | Crumble", "Mom Genes – 2g Cured Resin Badder", "Valley Lows"),
    ("Betty Chews PEACH MANGO 10mg (10ct) Price", "Betty Chews PEACH MANGO 10mg (20ct) Price", "Betty"),
    ("GMO #4", "GMO #8", "Zion"),
])
def test_different_products_do_not_merge(name_a: str, name_b: str, brand: str) -> None:
    """A strain, form or pack size that differs always keeps products apart"""
    assert compare_identity(name_a, brand, name_b, brand) == CONFLICT
    _, match_type = ProductMatcher.score_match(name_a, name_b, brand, brand)
    assert match_type == "new_product"


@pytest.mark.parametrize("name_a,brand_a,name_b,brand_b", [
    ("Zesty Garlic Cookies – 3.5g Indoor Flower", "Dark Heart", "Dark Heart Flower 3.5g ZESTY GARLIC COOKIES Price", "Dark Heart"),
    ("Red Haze | Vape Cart", "Hilight", "Red Haze – 1g Vape Cartridge", "HiLight"),
    ("Canna-Banana Distillate", "Zion", "Canna Banana – 1g Vape Cartridge", "Zion"),
    ("Sour Tangie | Vape Cart", "Pure Plan", "Awake – Sour Tangie – 1g Vape Cartridge", "Pure Plan"),
    ("Pineapple Express", "Zion", "Pine Apple Express", "Zion"),
    ("Grandma's House – 3.5g Indoor Flower", "Dark Heart", "Dark Heart Flower 3.5g GRANDMA’S HOUSE Price", "Dark Heart"),
    ("Super Boof Briq 2.0", "Select", "Super Boof Briq 2", "Select"),
])
def test_same_product_worded_differently(name_a: str, brand_a: str, name_b: str, brand_b: str) -> None:
    """Brand, size, form wording and spelling do not split a product"""
    assert compare_identity(name_a, brand_a, name_b, brand_b) == SAME


def test_extra_detail_goes_to_review() -> None:
    """A name that says more is not merged automatically"""
    names = "Obtuse OG | Live Rosin | Badder", "Obtuse OG | Live Rosin Full Melt Badder"
    assert compare_identity(names[0], "Pure Plan", names[1], "Pure Plan") == INCOMPLETE
    _, match_type = ProductMatcher.score_match(*names, "Pure Plan", "Pure Plan")
    assert match_type == "review_flag"


@pytest.mark.parametrize("brand_a,brand_b", [("Pure Plan", "PurePlan"), ("PurePlan", "Pure Plan"), ("Pure Plan", "Unknown")])
def test_name_matches_itself_under_another_brand_spelling(brand_a: str, brand_b: str) -> None:
    """An identical name is never split by how its brand is written"""
    name = "Pure Plan Sour Tangie"
    assert compare_identity(name, brand_a, name, brand_b) == SAME
