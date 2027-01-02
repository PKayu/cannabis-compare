"""Find prices that look wrong because stores disagree too much."""
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, aliased

from models import Brand, Dispensary, Price, Product, ScraperFlag

# A price an admin checked and kept is recorded as a resolved flag of this
# type, with the lowest and highest price it was checked at. The size drops off
# the price check until either of those prices changes.
PRICE_CHECK_FLAG = "price_check"


def _reviewed_prices(db: Session) -> Dict[str, Tuple[float, float]]:
    """The lowest and highest price each size was last marked correct at."""
    reviewed: Dict[str, Tuple[float, float]] = {}
    flags = (
        db.query(ScraperFlag)
        .filter(ScraperFlag.flag_type == PRICE_CHECK_FLAG)
        .order_by(ScraperFlag.resolved_at.asc())
        .all()
    )
    for flag in flags:
        checked = flag.corrections or {}
        if flag.matched_product_id and "lowest" in checked and "highest" in checked:
            reviewed[flag.matched_product_id] = (float(checked["lowest"]), float(checked["highest"]))
    return reviewed


def find_suspicious_prices(db: Session, min_ratio: float = 2.0) -> List[Dict]:
    """
    Find product sizes that one store sells for far more than another.

    Two stores are enough to compare: most products are sold at only a few,
    too few for a statistical outlier test to ever trigger.

    Args:
        db: Database session
        min_ratio: How many times the lowest price the highest must reach

    Returns:
        One dict per product size, largest disagreement first
    """
    variant, parent = aliased(Product), aliased(Product)
    rows = (
        db.query(
            variant.id, variant.weight, parent.id, parent.name,
            Dispensary.name, Price.amount, Price.product_url,
        )
        .join(Price, Price.product_id == variant.id)
        .join(parent, parent.id == variant.master_product_id)
        .join(Dispensary, Dispensary.id == Price.dispensary_id)
        .filter(Price.in_stock.is_(True), Price.amount > 0, parent.is_active.is_(True))
        .all()
    )

    listings = defaultdict(list)
    for variant_id, weight, product_id, name, store, amount, url in rows:
        listings[(variant_id, weight, product_id, name)].append(
            {"dispensary_name": store, "price": amount, "url": url}
        )

    reviewed = _reviewed_prices(db)
    suspicious = []
    for (variant_id, weight, product_id, name), stores in listings.items():
        lowest = min(stores, key=lambda s: s["price"])
        highest = max(stores, key=lambda s: s["price"])
        ratio = highest["price"] / lowest["price"]
        if reviewed.get(variant_id) == (float(lowest["price"]), float(highest["price"])):
            continue
        if ratio >= min_ratio:
            suspicious.append({
                "variant_id": variant_id,
                "product_id": product_id,
                "product_name": name,
                "weight": weight,
                "store_count": len(stores),
                "lowest": lowest,
                "highest": highest,
                "ratio": round(ratio, 1),
            })
    return sorted(suspicious, key=lambda s: s["ratio"], reverse=True)


def mark_price_correct(db: Session, variant_id: str, admin_id: str) -> Optional[Dict]:
    """
    Record that an admin checked a size's prices and they are right.

    The size leaves the price check until its lowest or highest price changes,
    so a later misread price still shows up.

    Returns:
        The prices that were checked, or None if the size is not on the price check
    """
    found = next((s for s in find_suspicious_prices(db) if s["variant_id"] == variant_id), None)
    if not found:
        return None
    brand = (
        db.query(Brand.name)
        .join(Product, Product.brand_id == Brand.id)
        .filter(Product.id == variant_id)
        .scalar()
    )
    db.add(ScraperFlag(
        flag_type=PRICE_CHECK_FLAG,
        status="dismissed",
        original_name=found["product_name"],
        original_weight=found["weight"],
        brand_name=brand or "",
        confidence_score=1.0,
        matched_product_id=variant_id,
        corrections={"lowest": found["lowest"]["price"], "highest": found["highest"]["price"]},
        admin_notes="Prices checked and correct",
        resolved_by=admin_id,
        resolved_at=datetime.utcnow(),
    ))
    db.commit()
    return {"lowest": found["lowest"]["price"], "highest": found["highest"]["price"]}
