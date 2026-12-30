"""
One-time grouping of saved products that are sizes of the same product.

Until December 2026 a different weight counted against a match, so most sizes of
flower, vapes and concentrates were saved as products of their own. The scraper
now groups them as it saves; this does the same for what was saved before.

Works on a connection and in bulk rather than through merge_product_pair: it runs
from a migration, where the models may be newer than the tables, and a query per
product would take many minutes across a network.
"""
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List
import math
import re

import sqlalchemy as sa

from services.normalization.matcher import ProductMatcher
from services.normalization.name_cleaner import strip_trailing_separators
from services.normalization.product_identity import same_form
from services.normalization.weight_parser import SOLD_BY_WEIGHT, split_package_size

_CHUNK = 500

_MG_IN_NAME = re.compile(r"(\d+(?:\.\d+)?)\s*mg\b", re.IGNORECASE)
_COUNT_IN_NAME = re.compile(r"(\d+)\s*(?:count|ct|pk|pack)\b", re.IGNORECASE)

_products = sa.table("products", *map(sa.column, (
    "id", "name", "product_type", "brand_id", "weight", "weight_grams",
    "master_product_id", "is_master", "is_active", "created_at",
)))
_brands = sa.table("brands", sa.column("id"), sa.column("name"))
_prices = sa.table("prices", *map(sa.column, (
    "id", "product_id", "dispensary_id", "in_stock", "last_updated",
)))
_watchlists = sa.table("watchlists", *map(sa.column, ("id", "user_id", "product_id")))
_flags = sa.table("scraper_flags", *map(sa.column, (
    "id", "matched_product_id", "secondary_product_id", "status", "admin_notes", "resolved_at",
)))


def group_saved_sizes(connection: sa.engine.Connection) -> Dict[str, int]:
    """
    Correct misread sizes, take sizes out of names, then fold each size into its product.

    The oldest product of a group is kept. The others are soft-deleted and point
    to it, so links to them keep working. Prices stay on their variants; two
    variants of the same size become one. The caller owns the transaction.

    Args:
        connection: Connection to the database to change

    Returns:
        Counts of sizes corrected, names cleaned, products folded in, variants
        combined and prices dropped as duplicates
    """
    rows = [
        dict(row._mapping) for row in connection.execute(
            sa.select(_products)
            .where(_products.c.product_type != "hardware", _products.c.is_active.is_(sa.true()))
            .order_by(_products.c.created_at, _products.c.id)
        )
    ]
    counts = {"sizes_corrected": 0, "names_cleaned": 0, "products_folded": 0, "variants_combined": 0, "prices_dropped": 0}
    if not rows:
        return counts
    brands = dict(connection.execute(sa.select(_brands.c.id, _brands.c.name)).all())

    variants: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if not row["is_master"] and row["master_product_id"]:
            variants[row["master_product_id"]].append(row)
    masters = [row for row in rows if row["is_master"] and row["product_type"] in SOLD_BY_WEIGHT]

    combined: Dict[str, str] = {}
    misread = [row for row in rows if not row["is_master"] and _is_misread(row)]
    for row in misread:
        grams = row["weight_grams"] / 10
        row.update(weight=f"{grams:g}g", weight_grams=grams)
        siblings = variants[row["master_product_id"]]
        twin = next((v for v in siblings if v is not row and _same_size(v, row)), None)
        if twin:
            combined[row["id"]] = twin["id"]
            siblings.remove(row)
    _update(connection, _products.c.weight, {row["id"]: row["weight"] for row in misread})
    _update(connection, _products.c.weight_grams, {row["id"]: row["weight_grams"] for row in misread})
    counts["sizes_corrected"] = len(misread)

    saved_names = {row["id"]: row["name"] for row in rows}
    for master in masters:
        own = variants[master["id"]]
        name, _ = split_package_size(master["name"], own[0]["weight"] if own else None)
        master["name"] = strip_trailing_separators(name)

    winner_of = _find_sizes(masters, brands)

    # Variants carry the name of the product they end up under
    clean_names = {master["id"]: master["name"] for master in masters}
    names = dict(clean_names)
    for master in masters:
        for variant in variants[master["id"]]:
            names[variant["id"]] = clean_names[winner_of.get(master["id"], master["id"])]
    names = {id_: name for id_, name in names.items() if saved_names[id_] != name}
    _update(connection, _products.c.name, names)
    counts["names_cleaned"] = len(names)
    if not winner_of and not combined:
        return counts
    counts["products_folded"] = len(winner_of)

    # Variants move to the kept product, combining those of the same size
    parent_of: Dict[str, str] = {}
    for loser_id, winner_id in winner_of.items():
        for variant in variants[loser_id]:
            parent_of[variant["id"]] = winner_id
            twin = next((v for v in variants[winner_id] if _same_size(v, variant)), None)
            if twin:
                combined[variant["id"]] = twin["id"]
            else:
                variants[winner_id].append(variant)
    combined = {id_: combined.get(twin_id, twin_id) for id_, twin_id in combined.items()}
    counts["variants_combined"] = len(combined)
    counts["prices_dropped"] = _move_prices(connection, combined)

    # Products folded into a loser earlier on must follow it
    for chunk in _chunks(list(winner_of)):
        for id_, loser_id in connection.execute(
            sa.select(_products.c.id, _products.c.master_product_id)
            .where(_products.c.master_product_id.in_(chunk))
        ):
            parent_of[id_] = winner_of[loser_id]
    _update(connection, _products.c.master_product_id, {**parent_of, **winner_of})
    for chunk in _chunks([*winner_of, *combined]):
        connection.execute(sa.update(_products).where(_products.c.id.in_(chunk)).values(is_active=sa.false()))
    for chunk in _chunks(list(winner_of)):
        connection.execute(sa.update(_products).where(_products.c.id.in_(chunk)).values(is_master=sa.false()))

    _move_references(connection, winner_of, combined)
    return counts


def _is_misread(variant: Dict[str, Any]) -> bool:
    """
    Whether a saved size is ten times too large: ".5g" used to be read as "5g".

    No vape is sold in 5 grams. Anywhere else the amount in the name decides:
    "60mg Chew - 10 Count" is 0.6g, so a saved 6g is wrong.
    """
    grams = variant["weight_grams"]
    if not grams or not re.fullmatch(r"[1-9]g", variant["weight"] or ""):
        return False
    if variant["product_type"] == "vape":
        return grams == 5
    if variant["product_type"] in SOLD_BY_WEIGHT:
        return False
    amounts = _MG_IN_NAME.findall(variant["name"])
    count = _COUNT_IN_NAME.search(variant["name"])
    if len(amounts) != 1:
        return False
    total = float(amounts[0]) * (int(count.group(1)) if count else 1) / 1000
    return math.isclose(total, grams / 10, rel_tol=0.15)


def _find_sizes(masters: List[Dict[str, Any]], brands: Dict[str, str]) -> Dict[str, str]:
    """Map each product that is a size of an older one to that older product."""
    kept: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    winner_of: Dict[str, str] = {}
    for master in masters:
        brand = ProductMatcher.normalize_brand_name(brands.get(master["brand_id"], ""))
        group = kept[(brand, master["product_type"])]
        best, best_score = None, ProductMatcher.AUTO_MERGE_THRESHOLD
        for other in group:
            score, _ = ProductMatcher.score_match(master["name"], other["name"], brand, brand)
            if (score > best_score or (best is None and score == best_score)) and same_form(
                master["name"], other["name"]
            ):
                best, best_score = other, score
        if best:
            winner_of[master["id"]] = best["id"]
        else:
            group.append(master)
    return winner_of


def _same_size(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """Whether two variants weigh the same, or neither has a weight."""
    if a["weight_grams"] is None or b["weight_grams"] is None:
        return a["weight_grams"] is b["weight_grams"]
    return math.isclose(a["weight_grams"], b["weight_grams"], rel_tol=0.01)


def _move_prices(connection: sa.engine.Connection, combined: Dict[str, str]) -> int:
    """
    Move prices of combined variants, one per dispensary.

    Where both variants have a price at a dispensary, the one in stock is kept,
    then the one seen last. Returns the number of prices dropped.
    """
    prices = []
    for chunk in _chunks(sorted({*combined, *combined.values()})):
        prices += connection.execute(sa.select(_prices).where(_prices.c.product_id.in_(chunk))).all()
    prices.sort(key=lambda p: (bool(p.in_stock), str(p.last_updated or "")), reverse=True)

    taken, dropped, moved = set(), [], {}
    for price in prices:
        target = combined.get(price.product_id, price.product_id)
        if (target, price.dispensary_id) in taken:
            dropped.append(price.id)
            continue
        taken.add((target, price.dispensary_id))
        if target != price.product_id:
            moved[price.id] = target
    for chunk in _chunks(dropped):
        connection.execute(sa.delete(_prices).where(_prices.c.id.in_(chunk)))
    _update(connection, _prices.c.product_id, moved)
    return len(dropped)


def _move_references(
    connection: sa.engine.Connection, winner_of: Dict[str, str], combined: Dict[str, str]
) -> None:
    """Point reviews, alerts, promotions, watchlists and flags to the kept products."""
    moved = {**winner_of, **combined}
    for name in ("reviews", "price_alerts", "promotions"):
        _repoint(connection, sa.table(name, sa.column("id"), sa.column("product_id")).c.product_id, moved)

    watched, duplicates = set(), []
    for watch in connection.execute(sa.select(_watchlists).order_by(_watchlists.c.id)):
        key = (watch.user_id, moved.get(watch.product_id, watch.product_id))
        if key in watched:
            duplicates.append(watch.id)
        watched.add(key)
    for chunk in _chunks(duplicates):
        connection.execute(sa.delete(_watchlists).where(_watchlists.c.id.in_(chunk)))
    _repoint(connection, _watchlists.c.product_id, moved)

    # A near-miss between two sizes that are now one product is settled
    _repoint(connection, _flags.c.matched_product_id, moved)
    _repoint(connection, _flags.c.secondary_product_id, moved)
    connection.execute(
        sa.update(_flags)
        .where(
            _flags.c.status == "auto_missed",
            _flags.c.matched_product_id == _flags.c.secondary_product_id,
        )
        .values(
            status="merged", admin_notes="Sizes of the same product, grouped automatically",
            resolved_at=sa.bindparam("now", datetime.utcnow(), type_=sa.DateTime()),
        )
    )


def _repoint(connection: sa.engine.Connection, column: sa.Column, moved: Dict[str, str]) -> None:
    """Replace product ids held in a column."""
    for chunk in _chunks(list(moved)):
        connection.execute(
            sa.update(column.table).where(column.in_(chunk))
            .values({column.name: sa.case({id_: moved[id_] for id_ in chunk}, value=column)})
        )


def _update(connection: sa.engine.Connection, column: sa.Column, values: Dict[str, Any]) -> None:
    """Set one column to a value per row id, many rows at a time."""
    table = column.table
    for chunk in _chunks(list(values)):
        connection.execute(
            sa.update(table).where(table.c.id.in_(chunk))
            .values({column.name: sa.case({id_: values[id_] for id_ in chunk}, value=table.c.id)})
        )


def _chunks(items: List[Any]) -> List[List[Any]]:
    """Split a list so no statement carries too many parameters."""
    return [items[i:i + _CHUNK] for i in range(0, len(items), _CHUNK)]
