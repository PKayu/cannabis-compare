"""Find prices that look wrong because stores disagree too much."""
from collections import defaultdict
from typing import Dict, List

from sqlalchemy.orm import Session, aliased

from models import Dispensary, Price, Product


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

    suspicious = []
    for (_, weight, product_id, name), stores in listings.items():
        lowest = min(stores, key=lambda s: s["price"])
        highest = max(stores, key=lambda s: s["price"])
        ratio = highest["price"] / lowest["price"]
        if ratio >= min_ratio:
            suspicious.append({
                "product_id": product_id,
                "product_name": name,
                "weight": weight,
                "store_count": len(stores),
                "lowest": lowest,
                "highest": highest,
                "ratio": round(ratio, 1),
            })
    return sorted(suspicious, key=lambda s: s["ratio"], reverse=True)
