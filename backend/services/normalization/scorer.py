"""
Confidence scoring and product normalization service.

Handles the decision logic for scraped products (see ProductMatcher thresholds):
- >=85% confidence: Auto-merge to existing product (create variant)
- 65-84% confidence: Near-miss — create product + "auto_missed" review flag
- <65% confidence: Create new product entry (parent + variant)
  - Clean data: product is active immediately
  - Dirty data: product is inactive, flagged for admin cleanup

Products use a parent/variant hierarchy:
- Parent (is_master=True): canonical product, holds reviews
- Variant (is_master=False): quantity-specific, holds prices
"""
from sqlalchemy.orm import Session
from typing import Optional, Set, Tuple, List
import logging
import math

from services.normalization.matcher import ProductMatcher
from services.normalization.weight_parser import (
    SOLD_BY_STRENGTH, SOLD_BY_WEIGHT, extract_weight_from_name, parse_weight,
    same_strength, split_package_size
)
from services.normalization.name_cleaner import clean_product_name, strip_trailing_separators
from services.scrapers.base_scraper import ScrapedProduct

logger = logging.getLogger(__name__)


def find_or_create_variant(
    db: Session,
    parent_id: str,
    raw_weight: Optional[str],
    scraped: ScrapedProduct
) -> "Product":
    """
    Find existing variant by parent_id + weight_grams, or create a new one.

    Args:
        db: Database session
        parent_id: ID of the parent product
        raw_weight: Raw weight string from scraper (e.g., "3.5g")
        scraped: Original scraped product data

    Returns:
        The variant Product record
    """
    from models import Product

    weight_label, weight_g = parse_weight(raw_weight)

    # Look for existing variant with same weight under this parent.
    # Compared with isclose rather than SQL equality — oz↔g conversions and
    # rounding (e.g. 3.5 vs 3.544) would otherwise split variants.
    if weight_g is not None:
        siblings = (
            db.query(Product)
            .filter(
                Product.master_product_id == parent_id,
                Product.is_master.is_(False),
                Product.is_active.is_(True),
                Product.weight_grams.isnot(None)
            )
            .all()
        )
        for sibling in siblings:
            if math.isclose(sibling.weight_grams, weight_g, rel_tol=0.01):
                return sibling
        # Batches of an edible differ a little in strength
        batches = [
            s for s in siblings
            if s.product_type.lower() in SOLD_BY_STRENGTH and same_strength(s.weight_grams, weight_g)
        ]
        if batches:
            return min(batches, key=lambda s: abs(s.weight_grams - weight_g))
    else:
        # Look for a weightless variant (active only — merge losers are
        # soft-deleted, demoted non-masters that must not collect prices)
        existing = (
            db.query(Product)
            .filter(
                Product.master_product_id == parent_id,
                Product.is_master.is_(False),
                Product.is_active.is_(True),
                Product.weight_grams.is_(None)
            )
            .first()
        )
        if existing:
            return existing

    # Create new variant
    parent = db.query(Product).filter(Product.id == parent_id).first()
    if not parent:
        raise ValueError(f"Parent product not found: {parent_id}")

    variant = Product(
        name=parent.name,
        product_type=parent.product_type,
        brand_id=parent.brand_id,
        thc_percentage=scraped.thc_percentage or parent.thc_percentage,
        cbd_percentage=scraped.cbd_percentage or parent.cbd_percentage,
        cbg_percentage=scraped.cbg_percentage or parent.cbg_percentage,
        thc_content=scraped.thc_content or parent.thc_content,
        cbd_content=scraped.cbd_content or parent.cbd_content,
        is_master=False,
        master_product_id=parent_id,
        weight=weight_label,
        weight_grams=weight_g,
        normalization_confidence=1.0
    )
    db.add(variant)
    db.flush()

    logger.info(
        f"Created variant for '{parent.name}' "
        f"(weight={weight_label}, parent={parent_id})"
    )
    return variant


def split_listing_name(
    name: str,
    weight: Optional[str],
    category: Optional[str]
) -> Tuple[str, Optional[str], Optional[str], Optional[float]]:
    """
    Separate a store's product name from the size written inside it.

    Args:
        name: Product name as listed by the store
        weight: The store's own weight field, if any
        category: Product type

    Returns:
        Tuple of (name used for matching, weight, weight label found in the
        name, that weight in grams)
    """
    junk_cleaned = clean_product_name(name)
    name_without_size, raw_weight = junk_cleaned, weight
    if (category or "").lower() in SOLD_BY_WEIGHT:
        name_without_size, raw_weight = split_package_size(junk_cleaned, raw_weight)
    clean_name, weight_label, weight_g = extract_weight_from_name(name_without_size)
    return (
        strip_trailing_separators(clean_name or name_without_size),
        raw_weight, weight_label, weight_g,
    )


def current_master(db: Session, product_id: Optional[str]) -> Optional["Product"]:
    """
    Find the product that an ID stands for now, following merges.

    Args:
        db: Database session
        product_id: ID of a product that may since have been merged

    Returns:
        The product it ended up in, or None if it no longer exists
    """
    from models import Product

    seen = set()
    product = db.query(Product).filter(Product.id == product_id).first()
    while product and not product.is_master and product.master_product_id not in (None, *seen):
        seen.add(product.id)
        product = db.query(Product).filter(Product.id == product.master_product_id).first()
    return product


def load_rejected_matches(db: Session, dispensary_id: str) -> Set[Tuple[str, str]]:
    """
    Get the matches an admin undid for a store, so scrapes do not repeat them.

    Merges are followed, so a rejection survives the old product being merged
    into another. It ends when the two products are merged with each other, or
    when either is gone.

    Args:
        db: Database session
        dispensary_id: ID of the dispensary being scraped

    Returns:
        Set of (lowercase listing name, product ID it must not match)
    """
    from models import ScraperFlag

    flags = (
        db.query(ScraperFlag)
        .filter(
            ScraperFlag.dispensary_id == dispensary_id,
            ScraperFlag.flag_type == "match_review",
            ScraperFlag.status == "rejected",
            ScraperFlag.matched_product_id.isnot(None),
        )
        .all()
    )
    rejected = set()
    for flag in flags:
        old = current_master(db, flag.matched_product_id)
        if not old:
            continue
        if flag.secondary_product_id:
            separate = current_master(db, flag.secondary_product_id)
            if not separate or separate.id == old.id:
                continue
        name = split_listing_name(
            flag.original_name, flag.original_weight, flag.original_category
        )[0]
        rejected.add((name.lower(), old.id))
    return rejected


class ConfidenceScorer:
    """Manages confidence-based product matching and normalization"""

    @staticmethod
    def process_scraped_product(
        db: Session,
        scraped_product: ScrapedProduct,
        dispensary_id: str,
        candidates: Optional[List[dict]] = None,
        rejected_matches: Optional[Set[Tuple[str, str]]] = None
    ) -> Tuple[Optional[str], str]:
        """
        Process a scraped product and determine how to handle it.

        Args:
            db: Database session
            scraped_product: Product data from scraper
            dispensary_id: ID of the dispensary being scraped
            candidates: Pre-computed list of master products for matching
                        (avoids re-querying on every call). Each dict has:
                        id, name, brand, thc_percentage.
                        List is mutated (new products appended) for cache freshness.
            rejected_matches: Result of load_rejected_matches() for this store
                              (loaded here when omitted)

        Returns:
            Tuple of (product_id, action_taken)
            - product_id: ID of the variant product (always set now)
            - action_taken: "auto_merge" | "new_product" | "new_product_flagged"
        """
        from models import Product, ScraperFlag, Price

        # Build candidate list if not provided
        if candidates is None:
            master_products = (
                db.query(Product)
                .filter(Product.is_master.is_(True))
                .all()
            )
            # Variant weights per master, for the weight-match signal
            weight_rows = (
                db.query(Product.master_product_id, Product.weight_grams)
                .filter(
                    Product.is_master.is_(False),
                    Product.master_product_id.isnot(None),
                    Product.weight_grams.isnot(None),
                )
                .all()
            )
            weights_by_master: dict = {}
            for master_id, weight_g in weight_rows:
                weights_by_master.setdefault(master_id, set()).add(weight_g)

            candidates = []
            for master in master_products:
                candidates.append({
                    "id": master.id,
                    "name": master.name,
                    "brand": master.brand.name if master.brand else "",
                    "product_type": master.product_type,
                    "weight_grams_set": weights_by_master.get(master.id, set()),
                    "dispensary_ids": set(),  # Fallback — dispensary_ids unknown in this path
                })

        # Clean name first (remove cart text, junk), then extract weight
        name_for_matching, raw_weight, extracted_weight_label, extracted_weight_g = (
            split_listing_name(
                scraped_product.name, scraped_product.weight, scraped_product.category
            )
        )

        if rejected_matches is None:
            rejected_matches = load_rejected_matches(db, dispensary_id)
        rejected_ids = {
            product_id for name, product_id in rejected_matches
            if name == name_for_matching.lower()
        }
        # A filtered copy would hide products appended below, so keep both lists
        allowed = (
            [c for c in candidates if c["id"] not in rejected_ids]
            if rejected_ids else candidates
        )

        # Weight in grams for the matching signal: prefer the scraper-provided
        # weight field, fall back to the weight extracted from the name.
        _, scraper_weight_g = parse_weight(raw_weight)
        weight_g_for_matching = (
            scraper_weight_g if scraper_weight_g is not None else extracted_weight_g
        )

        # Hardware guard: skip fuzzy matching entirely.
        # Hardware items (Puffco, Volcano, grinders, etc.) must never fuzzy-match
        # against cannabis strains — their names would produce false high-confidence
        # matches and corrupt the product catalog. Only the identical item matches;
        # without that, every scrape would add the same accessory again.
        if scraped_product.category == "hardware":
            best_match = ConfidenceScorer._find_same_hardware(
                name_for_matching, scraped_product.brand, allowed
            )
            confidence, match_type = (
                (1.0, "auto_merge") if best_match else (0.0, "new_product")
            )
        else:
            # Find best match using clean name + product_type pre-filter.
            # Passing product_type narrows candidates to the same category before
            # scoring, making the 0.85 threshold safer (flower won't match edibles).
            best_match, confidence, match_type = ProductMatcher.find_best_match(
                scraped_name=name_for_matching,
                scraped_brand=scraped_product.brand,
                candidates=allowed,
                scraped_weight_g=weight_g_for_matching,
                product_type=scraped_product.category
            )

        if match_type == "auto_merge" and best_match:
            # AUTO-MERGE: Create/find variant under the matched parent
            logger.info(
                f"Auto-merging '{name_for_matching}' to '{best_match['name']}' "
                f"(confidence: {confidence:.0%})"
            )
            # Use extracted weight if scraper didn't provide one
            weight_to_use = raw_weight or extracted_weight_label
            variant = find_or_create_variant(
                db, best_match["id"], weight_to_use, scraped_product
            )

            # Only create an audit flag for TRUE cross-dispensary merges.
            # If the matched product already has a price at this dispensary,
            # this is a routine price refresh — no admin review needed.
            existing_price_at_dispensary = (
                db.query(Price)
                .join(Product, Price.product_id == Product.id)
                .filter(
                    Product.master_product_id == best_match["id"],
                    Price.dispensary_id == dispensary_id
                )
                .first()
            )
            if not existing_price_at_dispensary:
                audit_flag = ScraperFlag(
                    original_name=name_for_matching,
                    original_thc=scraped_product.thc_percentage,
                    original_cbd=scraped_product.cbd_percentage,
                    original_thc_content=scraped_product.thc_content,
                    original_cbd_content=scraped_product.cbd_content,
                    brand_name=scraped_product.brand or "Unknown",
                    dispensary_id=dispensary_id,
                    matched_product_id=best_match["id"],
                    confidence_score=confidence,
                    status="auto_merged",
                    merge_reason=f"Auto-merged at {confidence:.0%} confidence (cross-dispensary)",
                    original_weight=scraped_product.weight,
                    original_price=scraped_product.price,
                    original_category=scraped_product.category,
                    original_url=scraped_product.url,
                )
                db.add(audit_flag)
                db.flush()

            return variant.id, "auto_merge"

        elif match_type == "review_flag" and best_match:
            # NEAR-MISS (65–84%): Create product normally so prices are immediately
            # visible, but record an "auto_missed" audit flag so the admin can see
            # that this product almost-merged with an existing one.
            logger.info(
                f"Near-miss: '{name_for_matching}' scored {confidence:.0%} against "
                f"'{best_match['name']}' — creating product + auto_missed flag"
            )
            brand_id = ConfidenceScorer._get_or_create_brand(db, scraped_product.brand)
            parent = Product(
                name=name_for_matching,
                product_type=scraped_product.category,
                brand_id=brand_id,
                thc_percentage=scraped_product.thc_percentage,
                cbd_percentage=scraped_product.cbd_percentage,
                cbg_percentage=scraped_product.cbg_percentage,
                thc_content=scraped_product.thc_content,
                cbd_content=scraped_product.cbd_content,
                is_master=True,
                is_active=True,
                normalization_confidence=confidence
            )
            db.add(parent)
            db.flush()

            weight_to_use = raw_weight or extracted_weight_label
            variant = find_or_create_variant(db, parent.id, weight_to_use, scraped_product)

            # Add to candidates cache for future products in this scraper run.
            # New product starts with this dispensary in its set (will get a price below).
            candidates.append({
                "id": parent.id,
                "name": parent.name,
                "brand": scraped_product.brand,
                "product_type": scraped_product.category,
                "weight_grams_set": (
                    {weight_g_for_matching} if weight_g_for_matching is not None else set()
                ),
                "dispensary_ids": {dispensary_id},
            })

            # Create an auto_missed audit flag for every near-miss. Same-dispensary
            # near-misses (e.g. two similar WholesomeCo vaporizers) are tagged so
            # the admin can filter them separately from cross-dispensary ones.
            is_same_dispensary = dispensary_id in best_match.get("dispensary_ids", set())
            # Create audit flag only if one doesn't already exist for this
            # dispensary + name + candidate combination (avoids flooding on re-runs)
            existing_missed_flag = (
                db.query(ScraperFlag)
                .filter(
                    ScraperFlag.dispensary_id == dispensary_id,
                    ScraperFlag.original_name == name_for_matching,
                    ScraperFlag.matched_product_id == best_match["id"],
                    ScraperFlag.status == "auto_missed",
                )
                .first()
            )
            if not existing_missed_flag:
                missed_flag = ScraperFlag(
                    original_name=name_for_matching,
                    original_thc=scraped_product.thc_percentage,
                    original_cbd=scraped_product.cbd_percentage,
                    original_thc_content=scraped_product.thc_content,
                    original_cbd_content=scraped_product.cbd_content,
                    brand_name=scraped_product.brand or "Unknown",
                    dispensary_id=dispensary_id,
                    matched_product_id=best_match["id"],
                    secondary_product_id=parent.id,
                    confidence_score=confidence,
                    status="auto_missed",
                    flag_type="match_review",
                    merge_reason=(
                        f"Near-miss at {confidence:.0%} confidence — "
                        f"below auto-merge threshold. "
                        f"New product id: {parent.id}"
                    ),
                    original_weight=scraped_product.weight,
                    original_price=scraped_product.price,
                    original_category=scraped_product.category,
                    original_url=scraped_product.url,
                    issue_tags=(
                        ["same_dispensary_near_miss"] if is_same_dispensary else None
                    ),
                )
                db.add(missed_flag)
                db.flush()

            return variant.id, "review_flag_created"

        else:
            # NEW PRODUCT: Always create parent + variant (replaces both
            # the old "flagged_review" and "new_product" branches)
            logger.info(
                f"Creating new product for '{name_for_matching}' "
                f"(confidence: {confidence:.0%})"
            )

            # Get or create brand
            brand_id = ConfidenceScorer._get_or_create_brand(
                db, scraped_product.brand
            )

            # Check data quality to decide if product needs admin cleanup.
            # Pass the name after junk removal but before weight extraction
            # so the reduction-ratio check doesn't false-positive on weights.
            from services.normalization.data_quality import check_data_quality
            is_dirty, issue_tags = check_data_quality(
                scraped_product, clean_product_name(scraped_product.name)
            )

            # Create parent product (is_master=True, no weight in name)
            # Dirty products are inactive until admin cleans them up
            parent = Product(
                name=name_for_matching,  # Use clean name without weight
                product_type=scraped_product.category,
                brand_id=brand_id,
                thc_percentage=scraped_product.thc_percentage,
                cbd_percentage=scraped_product.cbd_percentage,
                cbg_percentage=scraped_product.cbg_percentage,
                thc_content=scraped_product.thc_content,
                cbd_content=scraped_product.cbd_content,
                is_master=True,
                is_active=not is_dirty,
                normalization_confidence=1.0
            )
            db.add(parent)
            db.flush()

            # Create variant product (is_master=False, with weight)
            # Use extracted weight if scraper didn't provide one
            weight_to_use = raw_weight or extracted_weight_label
            variant = find_or_create_variant(
                db, parent.id, weight_to_use, scraped_product
            )

            # Add parent to candidates cache so subsequent products can match.
            # New product starts with this dispensary in its set (will get a price below).
            candidates.append({
                "id": parent.id,
                "name": parent.name,  # Clean name for future matching
                "brand": scraped_product.brand,
                "product_type": scraped_product.category,
                "weight_grams_set": (
                    {weight_g_for_matching} if weight_g_for_matching is not None else set()
                ),
                "dispensary_ids": {dispensary_id},
            })

            # If dirty data, create a data_cleanup flag for admin
            if is_dirty:
                flag = ScraperFlag(
                    original_name=name_for_matching,
                    original_thc=scraped_product.thc_percentage,
                    original_cbd=scraped_product.cbd_percentage,
                    original_thc_content=scraped_product.thc_content,
                    original_cbd_content=scraped_product.cbd_content,
                    brand_name=scraped_product.brand or "Unknown",
                    dispensary_id=dispensary_id,
                    matched_product_id=parent.id,  # Points to CREATED product
                    confidence_score=confidence,
                    status="pending",
                    flag_type="data_cleanup",
                    merge_reason=f"Data quality issues: {', '.join(issue_tags)}",
                    original_weight=scraped_product.weight,
                    original_price=scraped_product.price,
                    original_category=scraped_product.category,
                    original_url=scraped_product.url,
                    issue_tags=issue_tags,
                )
                db.add(flag)
                db.flush()
                return variant.id, "new_product_flagged"

            return variant.id, "new_product"

    @staticmethod
    def _find_same_hardware(
        name: str, brand: Optional[str], candidates: List[dict]
    ) -> Optional[dict]:
        """
        Find a hardware product with the same name and brand.

        Args:
            name: Cleaned product name
            brand: Scraped brand name
            candidates: Master products available for matching

        Returns:
            The first identical candidate, or None
        """
        wanted_name = ProductMatcher.normalize_product_name(name)
        wanted_brand = ProductMatcher.normalize_brand_name(brand or "Unknown")
        for candidate in candidates:
            if (
                candidate.get("product_type") == "hardware"
                and ProductMatcher.normalize_product_name(candidate["name"]) == wanted_name
                and ProductMatcher.normalize_brand_name(candidate.get("brand") or "Unknown")
                == wanted_brand
            ):
                return candidate
        return None

    @staticmethod
    def _get_or_create_brand(db: Session, brand_name: str) -> str:
        """
        Get existing brand or create new one.

        Looks up by normalized name so spelling/punctuation variants
        ("Zion Cultivars, LLC" vs "Zion Cultivars") reuse one Brand row.
        Falls back to exact-name match for legacy rows without normalized_name.
        """
        from models import Brand

        # Handle None or empty brand name
        if not brand_name:
            brand_name = "Unknown"

        normalized = ProductMatcher.normalize_brand_name(brand_name)

        brand = (
            db.query(Brand)
            .filter(Brand.normalized_name == normalized)
            .first()
        )
        if not brand:
            brand = (
                db.query(Brand)
                .filter(Brand.name.ilike(brand_name))
                .first()
            )
            if brand and not brand.normalized_name:
                brand.normalized_name = normalized

        if not brand:
            brand = Brand(name=brand_name.strip(), normalized_name=normalized)
            db.add(brand)
            db.flush()
            logger.info(f"Created new brand: {brand_name}")

        return brand.id

    @staticmethod
    def update_or_create_price(
        db: Session,
        product_id: str,
        dispensary_id: str,
        price: float,
        in_stock: bool = True,
        product_url: Optional[str] = None
    ) -> str:
        """Update existing price or create new price entry."""
        from models import Price

        existing_price = (
            db.query(Price)
            .filter(
                Price.product_id == product_id,
                Price.dispensary_id == dispensary_id
            )
            .first()
        )

        if existing_price:
            existing_price.update_price(price)
            existing_price.in_stock = in_stock
            if product_url is not None:
                existing_price.product_url = product_url
            db.flush()
            return existing_price.id
        else:
            new_price = Price(
                product_id=product_id,
                dispensary_id=dispensary_id,
                amount=price,
                in_stock=in_stock,
                product_url=product_url
            )
            db.add(new_price)
            db.flush()
            return new_price.id

    @staticmethod
    def get_normalization_stats(db: Session) -> dict:
        """Get statistics about product normalization."""
        from models import ScraperFlag, Product

        total_flags = db.query(ScraperFlag).count()
        pending_flags = (
            db.query(ScraperFlag)
            .filter(ScraperFlag.status == "pending")
            .count()
        )
        approved_flags = (
            db.query(ScraperFlag)
            .filter(ScraperFlag.status == "approved")
            .count()
        )
        rejected_flags = (
            db.query(ScraperFlag)
            .filter(ScraperFlag.status == "rejected")
            .count()
        )

        master_products = (
            db.query(Product)
            .filter(Product.is_master.is_(True))
            .count()
        )

        variant_products = (
            db.query(Product)
            .filter(Product.is_master.is_(False))
            .count()
        )

        total_processed = total_flags + master_products
        auto_merge_rate = (
            (master_products - rejected_flags) / total_processed * 100
            if total_processed > 0 else 0
        )

        return {
            "total_flags": total_flags,
            "pending_review": pending_flags,
            "approved": approved_flags,
            "rejected": rejected_flags,
            "master_products": master_products,
            "variant_products": variant_products,
            "estimated_auto_merge_rate": f"{auto_merge_rate:.1f}%"
        }
