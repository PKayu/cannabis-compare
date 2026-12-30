"""
Curaleaf Utah Scrapers — SweedPOS Platform

Every Curaleaf Utah store runs the same storefront:
  https://ut.curaleaf.com/shop/utah/<store>

Menus come from SweedPOS's Products/GetProductList API, which needs the cookies
the age page sets. For each store we use Playwright to:
1. Confirm age (sets the cookies)
2. Open every page of every category (24 products per page)
3. Read the products from the GetProductList response each page triggers
"""
import logging
import re
from typing import List, Dict, Optional, Any
from urllib.parse import quote

from .base_scraper import BaseScraper, ScrapedProduct, ScrapedPromotion
from .registry import register_scraper

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Category config: (category_id, url_slug, standard_category); same IDs at every store
# ---------------------------------------------------------------------------
_CATEGORIES = [
    (1854, "flower-1854",         "flower"),
    (1863, "vape-1863",           "vape"),
    (1861, "concentrates-1861",   "concentrate"),
    (1855, "edibles-1855",        "edible"),
    (1857, "beverage-1857",       "edible"),      # beverages are edibles
    (1858, "oral-1858",           "tincture"),    # capsules/tinctures
    (1856, "topical-1856",        "topical"),
    (1859, "accessories-1859",    "hardware"),
]

_SITE_URL = "https://ut.curaleaf.com"
_PAGE_ATTEMPTS = 3
_HIDE_COOKIE_BANNER_SCRIPT = """
document.addEventListener('DOMContentLoaded', () => {
    const style = document.createElement('style');
    style.textContent = '#onetrust-consent-sdk { display: none !important; }';
    document.head.appendChild(style);
});
"""

# ---------------------------------------------------------------------------
# Category name -> standard name fallback map
# ---------------------------------------------------------------------------
_CATEGORY_MAP: Dict[str, str] = {
    "flower":       "flower",
    "vape":         "vape",
    "vaporizer":    "vape",
    "cartridge":    "vape",
    "concentrates": "concentrate",
    "concentrate":  "concentrate",
    "extract":      "concentrate",
    "edibles":      "edible",
    "edible":       "edible",
    "beverage":     "edible",
    "beverages":    "edible",
    "oral":         "tincture",
    "tincture":     "tincture",
    "tinctures":    "tincture",
    "capsules":     "tincture",
    "topical":      "topical",
    "topicals":     "topical",
    "accessories":  "hardware",
    "hardware":     "hardware",
    "pre-roll":     "pre-roll",
    "pre-rolls":    "pre-roll",
    "preroll":      "pre-roll",
}

# Grades of the same strain, sold at different prices
_FLOWER_GRADES = ("Tops", "Choice")

_WEIGHT_FROM_NAME_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(g|oz|mg|ml)\b", re.IGNORECASE
)


def _map_category(raw_name: Optional[str], fallback: str = "other") -> str:
    if not raw_name:
        return fallback
    return _CATEGORY_MAP.get(raw_name.strip().lower(), fallback)


def _parse_weight(variant: Dict[str, Any], product_name: str) -> str:
    """
    Weight of one piece: "3.5g", or "10mg" for a 10-pack of 10mg gummies.

    The label shoppers see ("14g | MidB261027") wins over the unitSize field,
    which is sometimes wrong. Things sold by the piece are "each".
    """
    label = variant.get("name") or ""
    size = _WEIGHT_FROM_NAME_RE.match(label.strip())
    if size:
        value, unit = float(size.group(1)), size.group(2).lower()
    elif variant.get("unitSize"):
        value = float(variant["unitSize"].get("value") or 0)
        unit = (variant["unitSize"].get("unitAbbr") or "g").lower()
    else:
        size = _WEIGHT_FROM_NAME_RE.search(product_name)
        if not size:
            return "each"
        value, unit = float(size.group(1)), size.group(2).lower()

    # CBD products give their THC size, 0mg
    return "each" if unit == "ea" or value < 0.01 else f"{value:g}{unit}"


def _full_name(raw: Dict[str, Any], variant: Dict[str, Any], category: str) -> str:
    """
    Product name with the parts Curaleaf shows beside it.

    Its names are often only a flavor or strain, so a cartridge, a disposable and
    a gummy can all be "Strawberry", and a 3-pack and a 10-pack share one name.
    """
    name = raw["name"].strip()
    extras = []
    if category != "hardware":
        grade = (raw.get("qualityLine") or {}).get("name")
        if grade in _FLOWER_GRADES:
            extras.append(grade)
        form = (raw.get("productType") or raw.get("subcategory") or {}).get("name") or ""
        if form != "Whole Flower":
            extras.append(form.replace("Ratioed ", ""))
        pack = variant.get("unitsInPackage") or 1
        if pack > 1:
            extras.append(f"{pack}pk")
    return " ".join([name] + [e for e in extras if e and e.lower() not in name.lower()])


def _extract_pct_from_display(display: Any) -> Optional[float]:
    """Pull a percentage number out of a display string like '25.4%' or '25.4% THC'."""
    if not display:
        return None
    m = re.search(r"(\d+\.?\d*)\s*%", str(display))
    if not m:
        return None
    try:
        pct = float(m.group(1))
    except (TypeError, ValueError):
        return None
    return pct if 0 < pct <= 100 else None


def _parse_thc(
    lab_tests: Optional[Dict[str, Any]]
) -> tuple[Optional[float], Optional[str]]:
    """Return (thc_percentage, thc_content_string) from labTests dict."""
    if not lab_tests:
        return None, None
    # Primary: structured thc / totalThc key
    thc = lab_tests.get("thc") or lab_tests.get("totalThc") or lab_tests.get("THC")
    if thc and isinstance(thc, dict):
        values = thc.get("value") or []
        unit = (thc.get("unitAbbr") or thc.get("unit") or "").lower()
        val = values[0] if isinstance(values, list) and values else values
        try:
            pct = float(val)
        except (TypeError, ValueError):
            pct = None
        if pct:  # 0 means not measured
            if unit in ("%", "percentage") and pct <= 100:
                return round(pct, 2), f"{pct}%"
            if unit in ("mg", "milligram"):
                return None, f"{pct} mg"
    # Fallback: displayThc string — extract percentage if present
    display = lab_tests.get("displayThc") or lab_tests.get("thcDisplay")
    if display:
        pct = _extract_pct_from_display(display)
        if pct is not None:
            return round(pct, 2), f"{pct}%"
        return None, str(display)
    return None, None


def _parse_cbd(
    lab_tests: Optional[Dict[str, Any]]
) -> tuple[Optional[float], Optional[str]]:
    """Return (cbd_percentage, cbd_content_string) from labTests dict."""
    if not lab_tests:
        return None, None
    cbd = lab_tests.get("cbd") or lab_tests.get("totalCbd") or lab_tests.get("CBD")
    if cbd and isinstance(cbd, dict):
        values = cbd.get("value") or []
        unit = (cbd.get("unitAbbr") or cbd.get("unit") or "").lower()
        val = values[0] if isinstance(values, list) and values else values
        try:
            pct = float(val)
        except (TypeError, ValueError):
            pct = None
        if pct:  # 0 means not measured
            if unit in ("%", "percentage") and pct <= 100:
                return round(pct, 2), f"{pct}%"
            if unit in ("mg", "milligram"):
                return None, f"{pct} mg"
    display = lab_tests.get("displayCbd") or lab_tests.get("cbdDisplay")
    if display:
        pct = _extract_pct_from_display(display)
        if pct is not None:
            return round(pct, 2), f"{pct}%"
        return None, str(display)
    return None, None


class _NoSuchCategory(Exception):
    """A store answered 404 for a category page"""


class CuraleafBaseScraper(BaseScraper):
    """
    Scraper base for Curaleaf Utah stores.

    Subclasses set `store_slug` and register themselves with @register_scraper.
    """

    store_slug: str = ""  # Overridden by each location subclass
    piece_strength = "weight"

    @property
    def store_url(self) -> str:
        """The store's home page"""
        return f"{_SITE_URL}/shop/utah/{self.store_slug}"

    async def _dismiss_age_gate(self, page: Any) -> None:
        """
        Confirm age on the full-page age gate.

        Its two Radix checkboxes must each be clicked exactly once, with time for
        React to update, before the "I'm over 21" button becomes enabled.

        Raises:
            RuntimeError: If the gate is still showing after three attempts
        """
        gate_url = f"{_SITE_URL}/age-gate?returnurl={quote(self.store_url, safe='')}"
        for attempt in range(1, 4):
            try:
                await page.goto(gate_url, wait_until="domcontentloaded", timeout=30_000)
                checkboxes = page.locator('button[role="checkbox"]')
                await checkboxes.first.wait_for(timeout=10_000)
                await page.wait_for_timeout(2_000)
                for i in range(await checkboxes.count()):
                    if await checkboxes.nth(i).get_attribute("aria-checked") != "true":
                        await checkboxes.nth(i).click()
                        await page.wait_for_timeout(800)
                await page.locator('button:has-text("I\'m over 21")').click(timeout=8_000)
                await page.wait_for_url(lambda url: "/age-gate" not in url, timeout=10_000)
                return
            except Exception as exc:
                logger.warning(
                    "%s: age gate attempt %d/3 failed: %s", self.store_slug, attempt, exc
                )
        raise RuntimeError(f"Could not get past the age gate for {self.store_slug}")

    def _parse_product(
        self, raw: Dict[str, Any], standard_cat: str
    ) -> List[ScrapedProduct]:
        """
        Convert one SweedPOS product record into one ScrapedProduct per variant.

        Each variant has its own price, weight, and lab tests.
        """
        name = (raw.get("name") or "").strip()
        if not name:
            return []

        brand_obj = raw.get("brand") or {}
        brand = (brand_obj.get("name") or "").strip() or None

        # Category from raw data (fallback to the standard_cat passed in)
        cat_obj = raw.get("category") or {}
        category = _map_category(cat_obj.get("name"), fallback=standard_cat)

        variants = raw.get("variants") or []
        if not variants:
            return []

        results: List[ScrapedProduct] = []

        for variant in variants:
            try:
                price = variant.get("price")
                promo_price = variant.get("promoPrice")
                if price is None:
                    continue
                try:
                    price_val = float(promo_price if promo_price else price)
                except (TypeError, ValueError):
                    continue
                if price_val <= 0:
                    continue

                weight = _parse_weight(variant, name)

                # SweedPOS sometimes puts labTests on the variant and sometimes on
                # the parent product — fall back to the product-level dict when
                # the variant does not carry its own tests.
                lab_tests = variant.get("labTests") or raw.get("labTests")
                thc_pct, thc_content = _parse_thc(lab_tests)
                cbd_pct, cbd_content = _parse_cbd(lab_tests)

                avail_qty = variant.get("availableQty") or 0
                in_stock = avail_qty > 0

                # The site finds the product by the variant ID and corrects the rest
                product_id = raw.get("id")
                variant_id = variant.get("id")
                if product_id and variant_id:
                    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
                    cat_id = cat_obj.get("id", "")
                    product_url = f"{self.store_url}/menu/{cat_id}/{slug}-{variant_id}"
                else:
                    product_url = f"{self.store_url}/menu"

                results.append(
                    ScrapedProduct(
                        name=_full_name(raw, variant, category),
                        brand=brand,
                        category=category,
                        price=price_val,
                        weight=weight,
                        thc_percentage=thc_pct,
                        cbd_percentage=cbd_pct,
                        thc_content=thc_content,
                        cbd_content=cbd_content,
                        in_stock=in_stock,
                        url=product_url,
                        raw_data={
                            **raw,
                            "_variant_id": variant_id,
                            "_variant_name": (variant.get("name") or "").strip(),
                        },
                    )
                )
            except Exception as exc:
                logger.debug("Error parsing variant in %s: %s", name, exc)
                continue

        return results

    async def _fetch_page(
        self, page: Any, cat_id: int, cat_slug: str, page_num: int
    ) -> Optional[Dict[str, Any]]:
        """
        Open one menu page and return the product list it loads.

        Returns:
            The GetProductList response, or None if the store has no such category

        Raises:
            RuntimeError: If the products never arrive. Carrying on without them
                would mark everything on that page as sold out.
        """
        def is_product_list(response: Any) -> bool:
            if "GetProductList" not in response.url or response.request.method != "POST":
                return False
            query = response.request.post_data_json or {}
            return (
                query.get("page") == page_num
                and (query.get("filters") or {}).get("category") == [cat_id]
            )

        url = f"{self.store_url}/menu/{cat_slug}?page={page_num}"
        for attempt in range(1, _PAGE_ATTEMPTS + 1):
            try:
                async with page.expect_response(is_product_list, timeout=20_000) as info:
                    document = await page.goto(
                        url, wait_until="domcontentloaded", timeout=30_000
                    )
                    if document and document.status == 404:
                        raise _NoSuchCategory
                response = await info.value
                if response.status == 200:
                    return await response.json()
                logger.warning("%s: product list returned %d", url, response.status)
            except _NoSuchCategory:
                logger.warning("%s: the store has no such category", url)
                return None
            except Exception as exc:
                logger.warning(
                    "%s: load %d/%d failed: %s", url, attempt, _PAGE_ATTEMPTS, exc
                )
        raise RuntimeError(f"No products loaded from {url}")

    async def _fetch_category(
        self, page: Any, cat_id: int, cat_slug: str, standard_cat: str
    ) -> List[ScrapedProduct]:
        """
        Fetch every page of one category.

        Returns:
            One ScrapedProduct per variant, without repeats
        """
        products: List[ScrapedProduct] = []
        seen_variant_ids: set = set()
        page_num = total_pages = 1
        while page_num <= total_pages:
            data = await self._fetch_page(page, cat_id, cat_slug, page_num)
            if data is None:
                break
            total_pages = -(-(data.get("total") or 0) // (data.get("pageSize") or 24))
            for raw in data.get("list") or []:
                for scraped in self._parse_product(raw, standard_cat):
                    variant_id = scraped.raw_data["_variant_id"]
                    if variant_id not in seen_variant_ids:
                        seen_variant_ids.add(variant_id)
                        products.append(scraped)
            page_num += 1

        logger.info("%s %s: %d products", self.store_slug, cat_slug, len(products))
        return products

    async def scrape_products(self) -> List[ScrapedProduct]:
        """
        Scrape every category of the store's menu.

        Raises:
            RuntimeError: If the age gate or any menu page would not load
        """
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise ImportError(
                "Playwright is required: pip install playwright && "
                "playwright install chromium"
            )

        products: List[ScrapedProduct] = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    ),
                    viewport={"width": 1280, "height": 800},
                )
                # Some regions, GitHub's servers among them, get a cookie banner that
                # covers the age gate. Hiding it gives no cookie consent.
                await context.add_init_script(_HIDE_COOKIE_BANNER_SCRIPT)
                page = await context.new_page()
                await self._dismiss_age_gate(page)
                for cat_id, cat_slug, standard_cat in _CATEGORIES:
                    products.extend(
                        await self._fetch_category(page, cat_id, cat_slug, standard_cat)
                    )
            finally:
                await browser.close()

        logger.info("%s: scraped %d products total", self.store_slug, len(products))
        return products

    async def scrape_promotions(self) -> List[ScrapedPromotion]:
        """Promotions not currently implemented for Curaleaf."""
        return []


@register_scraper(
    id="curaleaf-lehi",
    name="Curaleaf Utah - Lehi",
    dispensary_name="Curaleaf Lehi",
    dispensary_location="Lehi, UT",
    schedule_minutes=120,
    description="Playwright scraper for Curaleaf Lehi (SweedPOS platform)",
)
class CuraleafLehiScraper(CuraleafBaseScraper):
    """Scraper for Curaleaf Lehi"""

    store_slug = "curaleaf-ut-lehi"

    def __init__(self, dispensary_id: str = "curaleaf-lehi"):
        super().__init__(dispensary_id=dispensary_id)


@register_scraper(
    id="curaleaf-provo",
    name="Curaleaf Utah - Provo",
    dispensary_name="Curaleaf Provo",
    dispensary_location="Provo, UT",
    schedule_minutes=120,
    description="Playwright scraper for Curaleaf Provo (SweedPOS platform)",
)
class CuraleafProvoScraper(CuraleafBaseScraper):
    """Scraper for Curaleaf Provo"""

    store_slug = "curaleaf-ut-provo"

    def __init__(self, dispensary_id: str = "curaleaf-provo"):
        super().__init__(dispensary_id=dispensary_id)


@register_scraper(
    id="curaleaf-springville",
    name="Curaleaf Utah - Springville",
    dispensary_name="Curaleaf Springville",
    dispensary_location="Springville, UT",
    schedule_minutes=120,
    description="Playwright scraper for Curaleaf Springville (SweedPOS platform)",
)
class CuraleafSpringvilleScraper(CuraleafBaseScraper):
    """Scraper for Curaleaf Springville"""

    store_slug = "curaleaf-ut-springville"

    def __init__(self, dispensary_id: str = "curaleaf-springville"):
        super().__init__(dispensary_id=dispensary_id)


@register_scraper(
    id="curaleaf-park-city",
    name="Curaleaf Utah - Park City",
    dispensary_name="Curaleaf Park City",
    dispensary_location="Park City, UT",
    schedule_minutes=120,
    description="Playwright scraper for Curaleaf Park City (SweedPOS platform)",
)
class CuraleafParkCityScraper(CuraleafBaseScraper):
    """Scraper for Curaleaf Park City"""

    store_slug = "curaleaf-ut-wellness-park"

    def __init__(self, dispensary_id: str = "curaleaf-park-city"):
        super().__init__(dispensary_id=dispensary_id)


@register_scraper(
    id="curaleaf-payson",
    name="Curaleaf Utah - Payson",
    dispensary_name="Curaleaf Payson",
    dispensary_location="Payson, UT",
    schedule_minutes=120,
    enabled=False,  # No online menu: its page is a 404 and curaleaf.com does not list it
    description="Playwright scraper for Curaleaf Payson (SweedPOS platform)",
)
class CuraleafPaysonScraper(CuraleafBaseScraper):
    """Scraper for Curaleaf Payson"""

    store_slug = "curaleaf-ut-payson"

    def __init__(self, dispensary_id: str = "curaleaf-payson"):
        super().__init__(dispensary_id=dispensary_id)
