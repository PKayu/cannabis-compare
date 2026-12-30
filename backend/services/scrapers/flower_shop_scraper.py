"""
The Flower Shop Scraper — iHeartJane / dmerch Platform

The Flower Shop operates two Utah locations:
  - Logan (North Logan, 2150 N Main, Suite 1, North Logan, UT 84341) — iHeartJane store ID 5150
  - Ogden (South Ogden, 3775 S Wall Ave, South Ogden, UT 84405)     — iHeartJane store ID 5151

Both locations share one website whose menu runs on iHeartJane.

Scraping strategy, for each category page
(https://theflowershopusa.com/menu/{location}/{kind}):
  1. Read the page's own data, which holds the first products in full and the IDs
     of the rest.
  2. Scroll. The page requests the rest from dmerch.iheartjane.com/v2/smartpage,
     up to 60 at a time, and we read those responses.

Product data structure (attributes on the page, search_attributes in responses):
  name              — product name
  brand             — brand name (string)
  kind              — category: flower / vape / edible / extract / tincture / topical
  percent_thc       — THC % (float or None)
  bucket_price      — primary price for the listed weight
  available_weights — list of weight options (e.g. ["gram"], ["eighth ounce"])
  price_gram        — price per gram (if applicable)
  price_eighth_ounce / price_half_ounce / etc — weight-specific prices

Product links open the category page at the right store. The site's product pages
do not say which store they are for, and show new visitors one in Arizona.

Weight mapping (iHeartJane label → standard weight string):
  "gram"          → "1g"
  "half gram"     → "0.5g"
  "two gram"      → "2g"
  "eighth ounce"  → "3.5g"
  "quarter ounce" → "7g"
  "half ounce"    → "14g"
  "ounce"         → "28g"
  "each"          → "each"
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional

from playwright.async_api import async_playwright

from .base_scraper import BaseScraper, ScrapedProduct, ScrapedPromotion
from .registry import register_scraper

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Categories to scrape — matches iHeartJane kind values for this store
_KINDS = ["flower", "vape", "edible", "extract", "tincture", "topical"]

# Maps iHeartJane "kind" to our standard category labels
_CATEGORY_MAP = {
    "flower": "flower",
    "vape": "vape",
    "edible": "edible",
    "extract": "concentrate",
    "concentrate": "concentrate",
    "tincture": "tincture",
    "topical": "topical",
    "gear": "other",
}

# Maps iHeartJane available_weights labels to our standard weight strings
_WEIGHT_MAP = {
    "half gram": "0.5g",
    "gram": "1g",
    "two gram": "2g",
    "eighth ounce": "3.5g",
    "quarter ounce": "7g",
    "half ounce": "14g",
    "ounce": "28g",
    "each": "each",
}

# Maps iHeartJane weight labels to their price field names in search_attributes
_WEIGHT_PRICE_FIELDS = {
    "half gram": "price_half_gram",
    "gram": "price_gram",
    "two gram": "price_two_gram",
    "eighth ounce": "price_eighth_ounce",
    "quarter ounce": "price_quarter_ounce",
    "half ounce": "price_half_ounce",
    "ounce": "price_ounce",
    "each": "price_each",
}

# iHeartJane promotional/non-product items that should be filtered out
_PROMO_KEYWORDS = {"your first app order", "first time order", "app order discount"}


_PAGE_ATTEMPTS = 3
_MAX_SCROLLS = 20

# The category's product list from the page's own data, as a JSON string
_MENU_DATA_SCRIPT = """() => {
    const router = window.__reactRouterDataRouter;
    const pages = Object.values((router && router.state.loaderData) || {});
    const menu = pages.find(page => page && page.recommendedSortResults);
    return menu ? menu.recommendedSortResults : null;
}"""


# Strengths edibles are sold in. Names give each batch's lab result instead
# ("9.79mg THC per Piece"), which would make every batch a new product.
_STRENGTHS = (1, 2.5, 5, 10, 15, 20, 25, 30, 40, 50, 75, 100, 150, 200, 250, 300, 400, 500)

_LAB_RESULT_RE = re.compile(r"\(([^)]*(?:%|\bper\b)[^)]*)\)", re.IGNORECASE)
_MG_RE = re.compile(r"([\d.]+)\s*mg", re.IGNORECASE)
_THC_MG_RE = re.compile(r"([\d.]+)\s*mg\s*THC", re.IGNORECASE)


def _clean_name(raw_name: str, subtype: str, kind: str) -> str:
    """
    Turn a menu name into one that stays the same from batch to batch.

    Args:
        raw_name: Name on the menu
        subtype: iHeartJane's brand_subtype, e.g. "Tops" or "Cured Resin Cartridge"
        kind: iHeartJane kind

    Returns:
        The name without lab results or sizes, with its form or grade added
    """
    def nominal(match: "re.Match[str]") -> str:
        strength = _MG_RE.search(match.group(1))
        if kind != "edible" or not strength:
            return ""
        value = float(strength.group(1))
        return f"({min(_STRENGTHS, key=lambda s: abs(s - value)):g}mg)"

    name = _LAB_RESULT_RE.sub(nominal, raw_name)
    name = re.sub(
        r"\s*\[\d+\.?\d*\s*(?:g|grams?|mg|ml|oz|count)\]\s*", " ", name, flags=re.IGNORECASE
    )
    name = re.sub(r"\s+", " ", name).strip(" |")

    # Cartridges, disposables and waxes of one strain often share a name, as do
    # the "Tops" and "Choice" grades of flower
    if kind in ("vape", "extract") or subtype in ("Tops", "Choice"):
        present = set(re.findall(r"[\w-]+", name.lower()))
        missing = [w for w in subtype.split() if w != "|" and w.lower() not in present]
        name = " ".join([name] + missing)
    return name


def _piece_strength(name: str) -> str:
    """Strength of one piece, e.g. "10mg" for "Berry Down (10mg)[10pk]", else "each"."""
    strength = _THC_MG_RE.search(name) or _MG_RE.search(name)
    return f"{float(strength.group(1)):g}mg" if strength else "each"


# ---------------------------------------------------------------------------
# Base scraper
# ---------------------------------------------------------------------------

class FlowerShopBaseScraper(BaseScraper):
    """
    Playwright-based scraper for The Flower Shop Utah dispensaries.

    Subclasses provide:
      - store_id        iHeartJane numeric store ID
      - location_slug   URL path segment (e.g. "logan" or "ogden")
      - location_name   Human-readable city name for logging
    """

    store_id: int
    location_slug: str  # "logan" or "ogden"
    location_name: str

    BASE_URL = "https://theflowershopusa.com"

    piece_strength = "weight"

    def __init__(self, dispensary_id: str):
        super().__init__(dispensary_id=dispensary_id)

    def _menu_url(self, kind: str) -> str:
        """The store's menu page for one iHeartJane kind"""
        return f"{self.BASE_URL}/menu/{self.location_slug}/{kind}"

    async def scrape_products(self) -> List[ScrapedProduct]:
        """
        Scrape every iHeartJane kind/category on the store's menu.

        Raises:
            RuntimeError: If part of a category would not load
        """
        products: List[ScrapedProduct] = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                )
                page = await context.new_page()
                for kind in _KINDS:
                    kind_products: List[ScrapedProduct] = []
                    for attributes in await self._fetch_kind(page, kind):
                        try:
                            kind_products.extend(self._parse_product(attributes, kind))
                        except Exception as exc:
                            logger.warning(
                                f"[{self.location_name}] Failed to parse product: {exc}",
                                exc_info=True,
                            )
                    products.extend(kind_products)
                    logger.info(
                        f"[{self.location_name}] {kind}: {len(kind_products)} products"
                    )
            finally:
                await browser.close()

        logger.info(f"[{self.location_name}] Total scraped: {len(products)} products")
        return products

    async def _fetch_kind(self, page: Any, kind: str) -> List[Dict[str, Any]]:
        """
        Load one category page and collect the attributes of all its products.

        Raises:
            RuntimeError: If some products never arrive. Carrying on without them
                would mark them as sold out.
        """
        url = self._menu_url(kind)
        problem = ""
        for attempt in range(1, _PAGE_ATTEMPTS + 1):
            loaded: Dict[str, Dict[str, Any]] = {}

            async def handle_response(response: Any) -> None:
                if "dmerch.iheartjane.com/v2/smartpage" not in response.url:
                    return
                try:
                    for item in (await response.json()).get("products") or []:
                        loaded[str(item["object_id"])] = item["search_attributes"]
                except Exception as exc:
                    logger.warning(f"[{self.location_name}] Unreadable response: {exc}")

            page.on("response", handle_response)
            try:
                document = await page.goto(
                    url, wait_until="domcontentloaded", timeout=30_000
                )
                try:
                    await page.wait_for_function(
                        f"() => ({_MENU_DATA_SCRIPT})() !== null", timeout=15_000
                    )
                except Exception as exc:
                    raise RuntimeError(
                        f"no menu data (HTTP {document.status if document else '?'}, "
                        f"page title {await page.title()!r})"
                    ) from exc
                menu = json.loads(await page.evaluate(_MENU_DATA_SCRIPT))
                for item in menu["products"]:
                    loaded[str(item["objectId"])] = item["attributes"]
                wanted = set(loaded) | {
                    str(item["objectId"]) for item in menu.get("cachedProducts") or []
                }
                for _ in range(_MAX_SCROLLS):
                    if wanted <= set(loaded):
                        return list(loaded.values())
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await page.wait_for_timeout(1_000)
                problem = f"{len(wanted - set(loaded))} of {len(wanted)} products missing"
            except Exception as exc:
                problem = str(exc)
            finally:
                page.remove_listener("response", handle_response)
            logger.warning(f"{url}: load {attempt}/{_PAGE_ATTEMPTS} failed: {problem}")
        raise RuntimeError(f"Could not load {url}: {problem}")

    def _parse_product(self, sa: Dict[str, Any], kind: str) -> List[ScrapedProduct]:
        """
        Parse all weight/price variants of a single product from its iHeartJane attributes.

        iHeartJane products can be sold at multiple weights (e.g. 1g, 3.5g, 7g) each
        with a distinct price. The original implementation only captured the first
        available_weight; this version iterates all weights and returns one
        ScrapedProduct per weight option so the full price ladder is recorded.

        Args:
            sa: The product's attributes.
            kind: The iHeartJane kind string for this category batch.

        Returns:
            List of ScrapedProducts (empty if data is incomplete or price is missing).
        """
        raw_name = (sa.get("name") or "").strip()
        if not raw_name:
            return []
        name = _clean_name(raw_name, sa.get("brand_subtype") or "", kind)

        # Filter out promotional/non-product items from iHeartJane
        if name.lower() in _PROMO_KEYWORDS:
            return []

        brand = (sa.get("brand") or "").strip() or None
        category = _CATEGORY_MAP.get(sa.get("kind") or kind, "other")

        # THC percentage — guard against values >100 (mislabelled mg totals)
        thc_raw = sa.get("percent_thc")
        thc_pct: Optional[float] = None
        thc_content: Optional[str] = None
        if thc_raw is not None:
            try:
                v = float(thc_raw)
                if 0 <= v <= 100:
                    thc_pct = v
                    thc_content = f"{v:g}%"
            except (ValueError, TypeError):
                pass

        product_url = self._menu_url(kind)

        # Iterate all available weight options — each yields a separate price point.
        available_weights = sa.get("available_weights") or []
        products: List[ScrapedProduct] = []

        for weight_label in available_weights:
            weight_str = _WEIGHT_MAP.get(weight_label, weight_label) if weight_label else None

            # 5g packs are filed under "eighth ounce", with their real size beside it
            pack_size = str(sa.get("amount") or "").strip().lower()
            if len(available_weights) == 1 and re.fullmatch(r"[\d.]+g", pack_size):
                weight_str = pack_size

            # Prefer weight-specific price field, fall back to bucket_price
            price: float = 0.0
            if weight_label and weight_label in _WEIGHT_PRICE_FIELDS:
                field_name = _WEIGHT_PRICE_FIELDS[weight_label]
                # The site shows the sale price where there is one
                sale = sa.get(f"special_{field_name}") or {}
                price_raw = sale.get("discount_price") or sa.get(field_name)
                if price_raw is not None:
                    try:
                        price = float(price_raw)
                    except (ValueError, TypeError):
                        pass

            if price == 0.0:
                bucket = sa.get("bucket_price")
                if bucket is not None:
                    try:
                        price = float(bucket)
                    except (ValueError, TypeError):
                        pass

            if price <= 0:
                continue  # Skip weight options with no usable price

            products.append(ScrapedProduct(
                name=name,
                brand=brand,
                category=category,
                thc_percentage=thc_pct,
                thc_content=thc_content,
                price=price,
                in_stock=True,
                weight=weight_str,
                url=product_url,
                raw_data=sa,
            ))

        # Products sold by the piece list no weights
        if not products:
            sale = sa.get("special_price_each") or {}
            price = float(sale.get("discount_price") or sa.get("bucket_price") or 0)
            if price > 0:
                products.append(ScrapedProduct(
                    name=name,
                    brand=brand,
                    category=category,
                    thc_percentage=thc_pct,
                    thc_content=thc_content,
                    price=price,
                    in_stock=True,
                    weight=_piece_strength(name) if category == "edible" else "each",
                    url=product_url,
                    raw_data=sa,
                ))

        return products

    async def scrape_promotions(self) -> List[ScrapedPromotion]:
        """Promotions not currently implemented for The Flower Shop."""
        return []


# ---------------------------------------------------------------------------
# Logan location
# ---------------------------------------------------------------------------

@register_scraper(
    id="flower-shop-logan",
    name="The Flower Shop (Logan)",
    dispensary_name="The Flower Shop Logan",
    dispensary_location="North Logan, UT",
    schedule_minutes=120,
    scheduled=False,  # The site answers GitHub's servers with a bot check (HTTP 403), which we do not work around
    description=(
        "Playwright scraper for The Flower Shop Logan, UT "
        "(iHeartJane frameless embed; store_id=5150)"
    ),
)
class FlowerShopLoganScraper(FlowerShopBaseScraper):
    """The Flower Shop — North Logan, Utah (2150 N Main, Suite 1)."""

    store_id = 5150
    location_slug = "logan"
    location_name = "The Flower Shop Logan"

    def __init__(self, dispensary_id: str = "flower-shop-logan"):
        super().__init__(dispensary_id=dispensary_id)


# ---------------------------------------------------------------------------
# Ogden location
# ---------------------------------------------------------------------------

@register_scraper(
    id="flower-shop-ogden",
    name="The Flower Shop (Ogden)",
    dispensary_name="The Flower Shop Ogden",
    dispensary_location="South Ogden, UT",
    schedule_minutes=120,
    scheduled=False,  # The site answers GitHub's servers with a bot check (HTTP 403), which we do not work around
    description=(
        "Playwright scraper for The Flower Shop Ogden, UT "
        "(iHeartJane frameless embed; store_id=5151)"
    ),
)
class FlowerShopOgdenScraper(FlowerShopBaseScraper):
    """The Flower Shop — South Ogden, Utah (3775 S Wall Ave)."""

    store_id = 5151
    location_slug = "ogden"
    location_name = "The Flower Shop Ogden"

    def __init__(self, dispensary_id: str = "flower-shop-ogden"):
        super().__init__(dispensary_id=dispensary_id)
