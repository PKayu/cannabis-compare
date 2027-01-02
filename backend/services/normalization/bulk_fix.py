"""
Find other products that share the bad data an admin just fixed on one
data_cleanup flag, so one "Save & Activate" can fix them all.

Two kinds of match, both deliberately narrow so a fix never spreads to
products it doesn't belong on:

Brand fix
    Only when the product's current brand is a placeholder ("Unknown",
    "N/A", blank ...). The other product must be on that same placeholder
    brand AND its name must start with the new brand. Scrapers that can't
    read a brand usually leave it at the front of the name ("WholesomeCo
    Flower GUAVA CREAM"), so this picks up exactly those listings.
    Matching is word by word, so "Pure Plan" matches "Pure Plan Flower X"
    but not "Pure Planet Gummies", and spacing differences ("Wholesome Co"
    vs "WholesomeCo") still match.

Name fix
    The other product's name is the same as the old name, ignoring case
    and spacing (the same listing saved twice).

Only parent products (is_master=True) are matched; their sizes follow them.
"""
import re
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from services.normalization.data_quality import _UNKNOWN_BRANDS, _is_unknown_brand
from services.normalization.matcher import ProductMatcher

# How many leading name words may spell the brand ("Standard Wellness" = 2,
# "Wholesome Co" = 2). Four covers every brand we have seen.
_MAX_BRAND_WORDS = 4

# Safety cap: a single fix never touches more products than this.
MAX_BULK_MATCHES = 200

_WORD_RE = re.compile(r"[a-z0-9]+")


def _words(text: Optional[str]) -> List[str]:
    """Lowercase alphanumeric words of a string."""
    return _WORD_RE.findall((text or "").lower())


def _norm_name(text: Optional[str]) -> str:
    """Name key for exact-duplicate matching: lowercase, single spaces."""
    return " ".join((text or "").lower().split())


def name_starts_with_brand(name: Optional[str], brand: Optional[str]) -> bool:
    """True when the product name begins with the brand, at a word boundary.

    Compares the first 1-4 words of the name, joined without spaces, to the
    brand joined without spaces, and also to the brand's normalized form
    (so known aliases count).
    """
    brand_words = _words(brand)
    name_words = _words(name)
    if not brand_words or not name_words:
        return False
    brand_key = "".join(brand_words)
    brand_norm = ProductMatcher.normalize_brand_name(brand or "").replace(" ", "")
    for k in range(1, min(len(name_words), _MAX_BRAND_WORDS) + 1):
        prefix = name_words[:k]
        joined = "".join(prefix)
        if joined == brand_key:
            return True
        prefix_norm = ProductMatcher.normalize_brand_name(" ".join(prefix)).replace(" ", "")
        if brand_norm and prefix_norm == brand_norm:
            return True
        if len(joined) > len(brand_key) + 2:
            break
    return False


def find_bulk_fix_matches(
    db: Session,
    product,
    brand_name: Optional[str] = None,
    old_name: Optional[str] = None,
    new_name: Optional[str] = None,
) -> Dict[str, List[dict]]:
    """List other products that the same brand and/or name fix applies to.

    Args:
        db: Database session.
        product: The parent Product being fixed (the flag's product).
        brand_name: The new brand the admin typed, if any.
        old_name: The name before the fix (the flag's scraped name).
        new_name: The new name the admin typed, if any.

    Returns:
        {"brand": [...], "name": [...]} where each entry is a dict with
        product_id, name, brand, is_active and pending_flag_id. A product
        that matches both appears in both lists.
    """
    from models import Brand, Product, ScraperFlag

    result: Dict[str, List[dict]] = {"brand": [], "name": []}
    if product is None:
        return result

    current_brand = product.brand.name if product.brand else ""

    brand_changes = (
        bool(brand_name and brand_name.strip())
        and _is_unknown_brand(current_brand)
        and not _is_unknown_brand(brand_name)
        and ProductMatcher.normalize_brand_name(brand_name)
        != ProductMatcher.normalize_brand_name(current_brand)
    )

    name_changes = bool(
        new_name and new_name.strip() and old_name
        and _norm_name(new_name) != _norm_name(old_name)
    )

    if not brand_changes and not name_changes:
        return result

    def _candidates(query):
        return (
            query.filter(
                Product.is_master.is_(True),
                Product.id != product.id,
            )
            .order_by(Product.name)
            .limit(MAX_BULK_MATCHES * 5)
            .all()
        )

    brand_hits = []
    if brand_changes:
        rows = _candidates(db.query(Product).filter(Product.brand_id == product.brand_id))
        brand_hits = [p for p in rows if name_starts_with_brand(p.name, brand_name)]

    name_hits = []
    if name_changes:
        key = _norm_name(old_name)
        # Same listing only: same brand, or a product whose brand is also unknown
        brand_ids = {product.brand_id} | {
            b.id for b in db.query(Brand)
            .filter(func.upper(func.trim(Brand.name)).in_(_UNKNOWN_BRANDS))
            .all()
        }
        rows = _candidates(db.query(Product).filter(Product.brand_id.in_(brand_ids)))
        name_hits = [p for p in rows if _norm_name(p.name) == key]

    ids = {p.id for p in brand_hits} | {p.id for p in name_hits}
    pending = {}
    if ids:
        for f in (
            db.query(ScraperFlag)
            .filter(
                ScraperFlag.matched_product_id.in_(ids),
                ScraperFlag.flag_type == "data_cleanup",
                ScraperFlag.status == "pending",
            )
            .all()
        ):
            pending.setdefault(f.matched_product_id, f.id)

    # A hidden product with nothing waiting in the review list is a merged-away
    # duplicate or was deleted on purpose: leave it alone.
    brand_hits = [p for p in brand_hits if p.is_active or p.id in pending]
    name_hits = [p for p in name_hits if p.is_active or p.id in pending]

    def _entry(p) -> dict:
        return {
            "product_id": p.id,
            "name": p.name,
            "brand": p.brand.name if p.brand else None,
            "is_active": bool(p.is_active),
            "pending_flag_id": pending.get(p.id),
        }

    result["brand"] = [_entry(p) for p in brand_hits[:MAX_BULK_MATCHES]]
    result["name"] = [_entry(p) for p in name_hits[:MAX_BULK_MATCHES]]
    return result
