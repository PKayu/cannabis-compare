"""
Dragonfly Wellness Scraper — Dutchie Platform

Dragonfly Wellness operates two Utah locations:
  - Salt Lake City (711 S State St) — Utah's first licensed cannabis pharmacy (opened March 2020)
  - Price, UT (20 E Main St) — eastern Utah location

Both locations use the Dutchie storefront directly (no white-label subdomain).
Scraping logic is inherited from BeehiveFarmacyBaseScraper which implements
the three-layer Dutchie strategy: JS fetch interception → network listener → DOM fallback.

Dutchie slugs:
  SLC   — dragonfly-wellness
  Price — dragonfly-wellness-price
"""

from typing import Any, List

from services.normalization.weight_parser import parse_weight
from .base_scraper import ScrapedProduct, ScrapedPromotion
from .beehive_farmacy_scraper import BeehiveFarmacyBaseScraper
from .registry import register_scraper

import logging

logger = logging.getLogger(__name__)

# No eighth or larger of flower costs less than this in Utah, and no gram costs more
_PER_GRAM_PRICE_LIMIT = 20.0


def _package_price(price: float, grams: float) -> float:
    """
    Turn a price per gram into the price of the package.

    The store rounds the rate down ($50 / 3.5g is listed as 14.28), so a total
    within a few cents of a whole dollar is that dollar.
    """
    total = price * grams
    return float(round(total)) if abs(total - round(total)) <= 0.1 else round(total, 2)


# ---------------------------------------------------------------------------
# Location-specific scrapers
# ---------------------------------------------------------------------------

@register_scraper(
    id="dragonfly-slc",
    name="Dragonfly Wellness (Salt Lake City)",
    dispensary_name="Dragonfly Wellness Salt Lake City",
    dispensary_location="Salt Lake City, UT",
    schedule_minutes=120,
    description="Playwright scraper for Dragonfly Wellness SLC (Dutchie platform)"
)
class DragonFlyWellnessSLCScraper(BeehiveFarmacyBaseScraper):
    """
    Dragonfly Wellness — Salt Lake City location.

    Utah's first licensed medical cannabis pharmacy.
    Dutchie slug: dragonfly-wellness
    """

    store_url = "https://dutchie.com/stores/dragonfly-wellness"
    piece_strength = None  # Its names give mg per package

    def __init__(self, dispensary_id: str = "dragonfly-slc"):
        super().__init__(dispensary_id=dispensary_id)

    def _parse_dutchie_product(self, item: Any) -> List[ScrapedProduct]:
        """
        Parse a product, correcting flower prices that are given per gram.

        This store's menu lists one strain at 1g for $17, 3.5g for $14.28 and 7g
        for $12.14: the rate at each size, not the price of the package.
        """
        products = super()._parse_dutchie_product(item)
        for product in products:
            _, grams = parse_weight(product.weight)
            if (
                product.category == "flower"
                and grams is not None and grams >= 3.5
                and 0 < product.price < _PER_GRAM_PRICE_LIMIT
            ):
                product.price = _package_price(product.price, grams)
        return products

    async def scrape_promotions(self) -> List[ScrapedPromotion]:
        """Promotions not currently implemented for Dragonfly Wellness."""
        return []


# ---------------------------------------------------------------------------
# Price, UT location — DISABLED pending URL investigation
# ---------------------------------------------------------------------------
# Dragonfly Price (20 E Main St, Price, UT) uses Dutchie slug: dragonfly-wellness-price
# Attempted URLs:
#   https://dutchie.com/stores/dragonfly-wellness-price       → 500px info page, 0 products
#   https://dutchie.com/dispensary/dragonfly-wellness-price   → age gate dismisses but page goes blank
#   https://dutchie.com/dispensaries/dragonfly-wellness-price/menu → same blank result
# Root cause: [data-testid*="age"] button selector appears to trigger an action that
# unloads the page on the /dispensary/ path. Investigate manually before enabling.
#
# @register_scraper(
#     id="dragonfly-price",
#     name="Dragonfly Wellness (Price)",
#     dispensary_name="Dragonfly Wellness Price",
#     dispensary_location="Price, UT",
#     schedule_minutes=120,
#     description="Playwright scraper for Dragonfly Wellness Price, UT (Dutchie platform)"
# )
# class DragonFlyWellnessPriceScraper(BeehiveFarmacyBaseScraper):
#     store_url = "https://dutchie.com/dispensaries/dragonfly-wellness-price/menu"
#     def __init__(self, dispensary_id: str = "dragonfly-price"):
#         super().__init__(dispensary_id=dispensary_id)
#     async def scrape_promotions(self) -> List[ScrapedPromotion]:
#         return []
