"""
Process and resolve ScraperFlags created by the scraper.

Provides admin functionality to:
- Approve merges (link flagged product to matched master) [legacy match_review]
- Reject merges (create new master product from flagged data) [legacy match_review]
- Dismiss bad imports (no product created)
- Clean and activate dirty products [data_cleanup]
- Delete garbage products [data_cleanup]
- View and filter pending flags
"""
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


def _build_corrections(flag, overrides: Dict) -> Optional[Dict]:
    """Compare override values to flag's original data, return diff or None."""
    field_map = {
        "name": "original_name",
        "brand_name": "brand_name",
        "product_type": "original_category",
        "thc_percentage": "original_thc",
        "cbd_percentage": "original_cbd",
        "weight": "original_weight",
        "price": "original_price",
    }
    corrections = {}
    for override_key, flag_attr in field_map.items():
        override_val = overrides.get(override_key)
        if override_val is not None:
            original_val = getattr(flag, flag_attr, None)
            # Normalize for comparison (both to str)
            if str(override_val) != str(original_val):
                corrections[override_key] = {
                    "from": original_val,
                    "to": override_val
                }
    return corrections if corrections else None


def _edited_name(flag, name: Optional[str]) -> Optional[str]:
    """The name the admin typed, or None if they left the scraped name as is.

    The Review card always sends the name field, so an untouched field must
    not count as a rename of other products.
    """
    if not name or not name.strip():
        return None
    if " ".join(name.split()).lower() == " ".join((flag.original_name or "").split()).lower():
        return None
    return name


class ScraperFlagProcessor:
    """Handles admin approval/rejection/dismissal of flagged products"""

    @staticmethod
    def approve_flag(
        db: Session,
        flag_id: str,
        admin_id: str,
        notes: str = "",
        # Editable field overrides for the incoming (flagged) product
        name: Optional[str] = None,
        brand_name: Optional[str] = None,
        product_type: Optional[str] = None,
        thc_percentage: Optional[float] = None,
        cbd_percentage: Optional[float] = None,
        weight: Optional[str] = None,
        price: Optional[float] = None,
        issue_tags: Optional[List[str]] = None,
        # Overrides for the matched (existing) product
        matched_product_name: Optional[str] = None,
        matched_product_brand: Optional[str] = None,
    ) -> str:
        """
        Approve merge of flagged product to matched product.

        Creates a variant under the matched parent product with the
        original weight/price data stored on the flag. Optional override
        params allow the admin to correct fields before saving.

        Parent-level overrides (name, brand_name, product_type) update the
        matched parent product in-place. Variant-level overrides
        (thc_percentage, cbd_percentage, weight, price) apply to the new variant.

        Returns:
            ID of the created/found variant product
        """
        from models import ScraperFlag, Product, Brand
        from services.normalization.scorer import find_or_create_variant, ConfidenceScorer
        from services.scrapers.base_scraper import ScrapedProduct

        flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()

        if not flag:
            raise ValueError(f"ScraperFlag not found: {flag_id}")

        if not flag.matched_product_id:
            raise ValueError(
                f"Cannot approve flag without matched product: {flag_id}"
            )

        if flag.status != "pending":
            raise ValueError(
                f"Flag already resolved with status: {flag.status}"
            )

        # Track corrections for analytics
        overrides = {
            "name": name, "brand_name": brand_name, "product_type": product_type,
            "thc_percentage": thc_percentage, "cbd_percentage": cbd_percentage,
            "weight": weight, "price": price,
        }
        corrections = _build_corrections(flag, overrides)
        if corrections:
            flag.corrections = corrections

        # Load matched parent and apply parent-level overrides
        parent = db.query(Product).filter(
            Product.id == flag.matched_product_id
        ).first()

        if parent:
            # Apply incoming-product overrides to the matched parent
            final_parent_name = matched_product_name if matched_product_name is not None else name
            final_parent_brand = matched_product_brand if matched_product_brand is not None else brand_name
            if final_parent_name is not None and final_parent_name != parent.name:
                parent.name = final_parent_name
            if product_type is not None and product_type != parent.product_type:
                parent.product_type = product_type
            if final_parent_brand is not None:
                existing_brand = parent.brand
                if not existing_brand or existing_brand.name.lower() != final_parent_brand.lower():
                    parent.brand_id = ConfidenceScorer._get_or_create_brand(
                        db, final_parent_brand
                    )

        # Resolve final values (override or flag original)
        final_thc = thc_percentage if thc_percentage is not None else flag.original_thc
        final_cbd = cbd_percentage if cbd_percentage is not None else flag.original_cbd
        final_weight = weight if weight is not None else flag.original_weight
        final_price = price if price is not None else flag.original_price

        # Build ScrapedProduct from resolved values
        scraped = ScrapedProduct(
            name=flag.original_name,
            brand=flag.brand_name,
            category=flag.original_category or "Unknown",
            price=final_price or 0.0,
            thc_percentage=final_thc,
            cbd_percentage=final_cbd,
            weight=final_weight,
            url=flag.original_url
        )

        # Create/find variant under the matched parent
        variant = find_or_create_variant(
            db, flag.matched_product_id, final_weight, scraped
        )

        # Create price record if we have price data
        if final_price and final_price > 0:
            ConfidenceScorer.update_or_create_price(
                db, variant.id, flag.dispensary_id, final_price,
                product_url=flag.original_url
            )

        # Update flag status
        flag.status = "approved"
        flag.resolved_by = admin_id
        flag.resolved_at = datetime.utcnow()
        flag.admin_notes = notes
        if issue_tags:
            flag.issue_tags = issue_tags

        db.commit()

        logger.info(
            f"Approved merge for '{flag.original_name}' to product "
            f"{flag.matched_product_id} (variant {variant.id}) by admin {admin_id}"
            f"{' with corrections' if corrections else ''}"
        )

        return variant.id

    @staticmethod
    def reject_flag(
        db: Session,
        flag_id: str,
        admin_id: str,
        notes: str = "",
        # Editable field overrides
        name: Optional[str] = None,
        brand_name: Optional[str] = None,
        product_type: Optional[str] = None,
        thc_percentage: Optional[float] = None,
        cbd_percentage: Optional[float] = None,
        weight: Optional[str] = None,
        price: Optional[float] = None,
        issue_tags: Optional[List[str]] = None,
    ) -> str:
        """
        Reject merge and create new parent + variant from flagged entry.

        Optional override params allow the admin to correct fields before
        the new product is created.

        Returns:
            ID of the newly created parent product
        """
        from models import ScraperFlag, Product, Brand
        from services.normalization.scorer import find_or_create_variant, ConfidenceScorer
        from services.scrapers.base_scraper import ScrapedProduct

        flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()

        if not flag:
            raise ValueError(f"ScraperFlag not found: {flag_id}")

        if flag.status != "pending":
            raise ValueError(
                f"Flag already resolved with status: {flag.status}"
            )

        # Track corrections for analytics
        overrides = {
            "name": name, "brand_name": brand_name, "product_type": product_type,
            "thc_percentage": thc_percentage, "cbd_percentage": cbd_percentage,
            "weight": weight, "price": price,
        }
        corrections = _build_corrections(flag, overrides)
        if corrections:
            flag.corrections = corrections

        # Resolve final values (override or flag original)
        final_name = name if name is not None else flag.original_name
        final_brand_name = brand_name if brand_name is not None else flag.brand_name
        final_thc = thc_percentage if thc_percentage is not None else flag.original_thc
        final_cbd = cbd_percentage if cbd_percentage is not None else flag.original_cbd
        final_weight = weight if weight is not None else flag.original_weight
        final_price = price if price is not None else flag.original_price

        # Get or create brand (normalized lookup avoids duplicate rows)
        brand_id = ConfidenceScorer._get_or_create_brand(db, final_brand_name)

        # Resolve product type
        resolved_type = "Unknown"
        if product_type is not None and product_type != "Unknown":
            resolved_type = product_type
        elif flag.original_category:
            resolved_type = flag.original_category

        # Create new parent product (is_master=True, no weight)
        parent = Product(
            name=final_name,
            product_type=resolved_type,
            brand_id=brand_id,
            thc_percentage=final_thc,
            cbd_percentage=final_cbd,
            is_master=True,
            normalization_confidence=1.0  # Admin-verified
        )
        db.add(parent)
        db.flush()

        # Create variant with weight
        scraped = ScrapedProduct(
            name=final_name,
            brand=final_brand_name,
            category=resolved_type,
            price=final_price or 0.0,
            thc_percentage=final_thc,
            cbd_percentage=final_cbd,
            weight=final_weight,
            url=flag.original_url
        )
        variant = find_or_create_variant(
            db, parent.id, final_weight, scraped
        )

        # Create price record if we have price data
        if final_price and final_price > 0:
            ConfidenceScorer.update_or_create_price(
                db, variant.id, flag.dispensary_id, final_price,
                product_url=flag.original_url
            )

        # Update flag status
        flag.status = "rejected"
        flag.resolved_by = admin_id
        flag.resolved_at = datetime.utcnow()
        flag.admin_notes = notes
        if issue_tags:
            flag.issue_tags = issue_tags

        db.commit()

        logger.info(
            f"Rejected merge for '{flag.original_name}', created new product "
            f"{parent.id} (variant {variant.id}) by admin {admin_id}"
            f"{' with corrections' if corrections else ''}"
        )

        return parent.id

    @staticmethod
    def dismiss_flag(
        db: Session,
        flag_id: str,
        admin_id: str,
        notes: str = "",
        issue_tags: Optional[List[str]] = None,
    ) -> None:
        """
        Dismiss a flagged product without creating any product.

        The flag is kept with status='dismissed' for audit/analytics
        (helps identify scraper patterns that produce bad data).
        """
        from models import ScraperFlag

        flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()

        if not flag:
            raise ValueError(f"ScraperFlag not found: {flag_id}")

        if flag.status not in ("pending", "auto_merged"):
            raise ValueError(
                f"Flag already resolved with status: {flag.status}"
            )

        flag.status = "dismissed"
        flag.resolved_by = admin_id
        flag.resolved_at = datetime.utcnow()
        flag.admin_notes = notes
        if issue_tags:
            flag.issue_tags = issue_tags

        db.commit()

        logger.info(
            f"Dismissed flag '{flag.original_name}' by admin {admin_id}"
        )

    @staticmethod
    def separate_auto_merge(
        db: Session,
        flag_id: str,
        admin_id: str,
        notes: str = "",
    ) -> Optional[str]:
        """
        Undo a wrong automatic match.

        Moves the store's listing, with its price, to a product of its own.
        Other stores' listings stay where they are, and later scrapes no longer
        match the listing to the old product (see load_rejected_matches).

        Args:
            db: Database session
            flag_id: The auto_merged flag to undo
            admin_id: ID of the admin
            notes: Optional admin notes

        Returns:
            ID of the new product, or None if the store no longer has the
            listing (the match is still never repeated)

        Raises:
            ValueError: If the flag cannot be undone
        """
        from models import Price, Product, ScraperFlag
        from services.normalization.scorer import (
            ConfidenceScorer, current_master, find_or_create_variant, split_listing_name
        )
        from services.scrapers.base_scraper import ScrapedProduct

        flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()
        if not flag:
            raise ValueError(f"ScraperFlag not found: {flag_id}")
        if flag.status != "auto_merged":
            raise ValueError(f"Only automatic matches can be separated, got: {flag.status}")

        # The product may itself have been merged into another one since
        product = current_master(db, flag.matched_product_id)
        if not product:
            raise ValueError("The matched product no longer exists")

        listings = (
            db.query(Price, Product)
            .join(Product, Product.id == Price.product_id)
            .filter(Product.master_product_id == product.id)
            .all()
        )
        at_store = [(p, v) for p, v in listings if p.dispensary_id == flag.dispensary_id]
        moving = [
            (p, v) for p, v in at_store
            if flag.original_url and p.product_url == flag.original_url
        ]
        if not moving:
            # A different link is a different listing; only a missing one leaves doubt
            moving = [(p, v) for p, v in at_store if not (flag.original_url and p.product_url)]
            if moving and len(at_store) > 1:
                raise ValueError("This store has several listings here and none has the original link")
        if moving and len(moving) == len(listings):
            raise ValueError("This is the product's only listing, so there is nothing to separate")

        new_parent = None
        if moving:
            name = split_listing_name(
                flag.original_name, flag.original_weight, flag.original_category
            )[0]
            new_parent = Product(
                name=name,
                product_type=flag.original_category or product.product_type,
                brand_id=ConfidenceScorer._get_or_create_brand(db, flag.brand_name),
                thc_percentage=flag.original_thc,
                cbd_percentage=flag.original_cbd,
                thc_content=flag.original_thc_content,
                cbd_content=flag.original_cbd_content,
                is_master=True,
                normalization_confidence=1.0,  # Admin-verified
            )
            db.add(new_parent)
            db.flush()
            for price, old_variant in moving:
                variant = find_or_create_variant(
                    db, new_parent.id, old_variant.weight,
                    ScrapedProduct(
                        name=name, brand=flag.brand_name,
                        category=new_parent.product_type, price=price.amount,
                        weight=old_variant.weight, url=price.product_url,
                    ),
                )
                price.product_id = variant.id

        flag.status = "rejected"
        flag.matched_product_id = product.id
        flag.secondary_product_id = new_parent.id if new_parent else None
        flag.resolved_by = admin_id
        flag.resolved_at = datetime.utcnow()
        flag.admin_notes = notes
        db.commit()

        logger.info(f"Separated '{flag.original_name}' from {product.id} by admin {admin_id}")
        return new_parent.id if new_parent else None

    @staticmethod
    def get_pending_flags(
        db: Session,
        limit: int = 50,
        offset: int = 0,
        dispensary_id: Optional[str] = None
    ) -> List[dict]:
        """
        Get flags pending admin review.

        Args:
            db: Database session
            limit: Maximum number of flags to return
            offset: Number of flags to skip
            dispensary_id: Optional filter by dispensary

        Returns:
            List of flag dictionaries with related data
        """
        from models import ScraperFlag, Product, Dispensary

        query = (
            db.query(ScraperFlag)
            .filter(ScraperFlag.status == "pending")
        )

        if dispensary_id:
            query = query.filter(ScraperFlag.dispensary_id == dispensary_id)

        flags = (
            query
            .order_by(ScraperFlag.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        results = []
        for flag in flags:
            # Get dispensary name
            dispensary = (
                db.query(Dispensary)
                .filter(Dispensary.id == flag.dispensary_id)
                .first()
            )

            # Get matched product if exists
            matched_product = None
            if flag.matched_product_id:
                product = (
                    db.query(Product)
                    .filter(Product.id == flag.matched_product_id)
                    .first()
                )
                if product:
                    matched_product = {
                        "id": product.id,
                        "name": product.name,
                        "product_type": product.product_type,
                        "brand": product.brand.name if product.brand else None,
                        "brand_id": product.brand_id,
                        "thc_percentage": product.thc_percentage,
                        "cbd_percentage": product.cbd_percentage,
                    }

            results.append({
                "id": flag.id,
                "original_name": flag.original_name,
                "original_thc": flag.original_thc,
                "original_cbd": flag.original_cbd,
                "original_weight": flag.original_weight,
                "original_price": flag.original_price,
                "original_category": flag.original_category,
                "original_url": flag.original_url,
                "brand_name": flag.brand_name,
                "dispensary_id": flag.dispensary_id,
                "dispensary_name": dispensary.name if dispensary else None,
                "confidence_score": flag.confidence_score,
                "confidence_percent": f"{flag.confidence_score:.0%}",
                "matched_product": matched_product,
                "merge_reason": flag.merge_reason,
                "issue_tags": flag.issue_tags,
                "created_at": flag.created_at.isoformat()
            })

        return results

    @staticmethod
    def get_flag_count(
        db: Session,
        status: str = "pending"
    ) -> int:
        """Get count of flags by status"""
        from models import ScraperFlag

        return (
            db.query(ScraperFlag)
            .filter(ScraperFlag.status == status)
            .count()
        )

    @staticmethod
    def bulk_approve(
        db: Session,
        flag_ids: List[str],
        admin_id: str,
        notes: str = "Bulk approved"
    ) -> dict:
        """
        Approve multiple flags at once.

        Args:
            db: Database session
            flag_ids: List of flag IDs to approve
            admin_id: ID of the admin user
            notes: Notes to apply to all flags

        Returns:
            Dict with success count and errors
        """
        results = {"approved": 0, "errors": []}

        for flag_id in flag_ids:
            try:
                ScraperFlagProcessor.approve_flag(db, flag_id, admin_id, notes)
                results["approved"] += 1
            except ValueError as e:
                results["errors"].append({"flag_id": flag_id, "error": str(e)})

        return results

    @staticmethod
    def merge_duplicate_flag(
        db: Session,
        flag_id: str,
        kept_product_id: str,
        admin_id: str,
        notes: str = "",
    ) -> dict:
        """
        Resolve a same-dispensary duplicate by merging the loser into the winner.

        Moves all Price, Review, and Watchlist records from the loser product
        to the winner (kept_product_id), then soft-deletes the loser.

        The flag must reference both products: matched_product_id and
        secondary_product_id (near-miss flags store the newly created product
        there; duplicate_pair flags store product B). Legacy flags without a
        secondary_product_id cannot be merged this way.

        Args:
            db: Database session
            flag_id: ScraperFlag ID referencing the two products
            kept_product_id: ID of the product to keep (winner)
            admin_id: Resolving admin's ID
            notes: Optional admin notes

        Returns:
            dict with winner_id, loser_id, variants_reparented, variants_merged,
            prices_moved, reviews_moved, watchlist_moved
        """
        from models import ScraperFlag
        from services.product_merge import merge_product_pair

        flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()
        if not flag:
            raise ValueError(f"ScraperFlag not found: {flag_id}")
        if flag.status not in ("pending", "auto_missed"):
            raise ValueError(f"Flag already resolved with status: {flag.status}")

        candidate_ids = {flag.matched_product_id, flag.secondary_product_id} - {None}
        if len(candidate_ids) < 2:
            raise ValueError(
                f"Flag {flag_id} does not reference two products "
                f"(matched={flag.matched_product_id}, secondary={flag.secondary_product_id}); "
                "cannot determine which product to merge away"
            )
        if kept_product_id not in candidate_ids:
            raise ValueError(
                f"kept_product_id {kept_product_id} must be one of the flagged products: "
                f"{candidate_ids}"
            )

        loser_id = next(pid for pid in candidate_ids if pid != kept_product_id)

        result = merge_product_pair(db, winner_id=kept_product_id, loser_id=loser_id)

        # Resolve flag
        flag.status = "merged"
        flag.resolved_by = admin_id
        flag.resolved_at = datetime.utcnow()
        flag.admin_notes = notes or f"Duplicate merged: kept {kept_product_id}"
        if "duplicate_merged" not in (flag.issue_tags or []):
            flag.issue_tags = list(flag.issue_tags or []) + ["duplicate_merged"]

        db.commit()

        logger.info(
            f"Merged duplicate: loser={loser_id} -> winner={kept_product_id} "
            f"by admin {admin_id}"
        )

        return result

    @staticmethod
    def clean_and_activate(
        db: Session,
        flag_id: str,
        admin_id: str,
        notes: str = "",
        name: Optional[str] = None,
        brand_name: Optional[str] = None,
        product_type: Optional[str] = None,
        thc_percentage: Optional[float] = None,
        cbd_percentage: Optional[float] = None,
        weight: Optional[str] = None,
        price: Optional[float] = None,
        issue_tags: Optional[List[str]] = None,
    ) -> str:
        """
        Clean up a data_cleanup flag by applying edits to the linked product
        and setting is_active=True.

        Unlike approve_flag (which merges into a matched product), this edits
        the product that was ALREADY CREATED and stored on matched_product_id.

        Returns:
            ID of the activated parent product
        """
        from models import ScraperFlag, Product, Brand, Price
        from services.normalization.weight_parser import parse_weight

        flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()
        if not flag:
            raise ValueError(f"ScraperFlag not found: {flag_id}")
        if flag.status != "pending":
            raise ValueError(f"Flag already resolved with status: {flag.status}")
        if flag.flag_type != "data_cleanup":
            raise ValueError(
                f"clean_and_activate is only for data_cleanup flags, got: {flag.flag_type}"
            )
        if not flag.matched_product_id:
            raise ValueError(f"Flag has no linked product: {flag_id}")

        # Load the product that was created during scraping
        product = db.query(Product).filter(
            Product.id == flag.matched_product_id
        ).first()
        if not product:
            raise ValueError(f"Linked product not found: {flag.matched_product_id}")

        # Track corrections
        overrides = {
            "name": name, "brand_name": brand_name, "product_type": product_type,
            "thc_percentage": thc_percentage, "cbd_percentage": cbd_percentage,
            "weight": weight, "price": price,
        }
        corrections = _build_corrections(flag, overrides)
        if corrections:
            flag.corrections = corrections

        # Apply edits to the parent product
        if name is not None and name != product.name:
            product.name = name
            # Also update variant names to stay consistent
            for variant in product.variants:
                variant.name = name
        if product_type is not None:
            product.product_type = product_type
        if thc_percentage is not None:
            product.thc_percentage = thc_percentage
        if cbd_percentage is not None:
            product.cbd_percentage = cbd_percentage

        # Handle brand change
        if brand_name is not None:
            existing_brand = product.brand
            if not existing_brand or existing_brand.name.lower() != brand_name.lower():
                from services.normalization.scorer import ConfidenceScorer
                product.brand_id = ConfidenceScorer._get_or_create_brand(db, brand_name)
                # Sizes carry their own brand; keep them on the parent's
                for variant in product.variants:
                    variant.brand_id = product.brand_id

        # Handle weight change on variants
        if weight is not None:
            weight_label, weight_g = parse_weight(weight)
            for variant in product.variants:
                variant.weight = weight_label
                variant.weight_grams = weight_g

        # Handle price update on existing price records
        if price is not None and price > 0:
            for variant in product.variants:
                existing_prices = (
                    db.query(Price)
                    .filter(Price.product_id == variant.id)
                    .all()
                )
                for p in existing_prices:
                    p.update_price(price)

        # Activate the product
        product.is_active = True

        # Resolve the flag
        flag.status = "cleaned"
        flag.resolved_by = admin_id
        flag.resolved_at = datetime.utcnow()
        flag.admin_notes = notes
        if issue_tags:
            flag.issue_tags = issue_tags

        db.commit()

        logger.info(
            f"Cleaned and activated product '{product.name}' (id={product.id}) "
            f"by admin {admin_id}"
            f"{' with corrections' if corrections else ''}"
        )

        return product.id

    @staticmethod
    def find_bulk_matches_for_flag(
        db: Session,
        flag_id: str,
        name: Optional[str] = None,
        brand_name: Optional[str] = None,
    ) -> dict:
        """
        Preview which other products the same brand/name fix would change.

        Returns {"brand": [...], "name": [...]} as find_bulk_fix_matches does.
        """
        from models import ScraperFlag, Product
        from services.normalization.bulk_fix import find_bulk_fix_matches

        flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()
        if not flag:
            raise ValueError(f"ScraperFlag not found: {flag_id}")
        if flag.flag_type != "data_cleanup" or not flag.matched_product_id:
            return {"brand": [], "name": []}
        product = db.query(Product).filter(Product.id == flag.matched_product_id).first()
        return find_bulk_fix_matches(
            db, product,
            brand_name=brand_name,
            old_name=product.name if product else flag.original_name,
            new_name=_edited_name(flag, name),
        )

    @staticmethod
    def clean_and_activate_with_matches(
        db: Session,
        flag_id: str,
        admin_id: str,
        also_fix_product_ids: Optional[List[str]] = None,
        **edits,
    ) -> dict:
        """
        clean_and_activate, plus the same brand/name fix on the other
        products the admin ticked from the preview.

        Every requested id is checked against the server's own match list,
        so a fix only lands where the matching rules allow it. Products that
        were waiting in the review list get their flag resolved and go live.
        All changes are saved together.

        Returns:
            {"product_id": str, "also_fixed": [{product_id, name, changes,
             flag_resolved}], "skipped": [ids not in the match list]}
        """
        from models import ScraperFlag, Product
        from services.normalization.bulk_fix import find_bulk_fix_matches

        requested = list(dict.fromkeys(also_fix_product_ids or []))
        also_fixed: List[dict] = []
        skipped: List[str] = []

        if requested:
            flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()
            if not flag:
                raise ValueError(f"ScraperFlag not found: {flag_id}")
            if flag.status != "pending":
                raise ValueError(f"Flag already resolved with status: {flag.status}")
            if flag.flag_type != "data_cleanup" or not flag.matched_product_id:
                raise ValueError(f"Flag {flag_id} is not a data_cleanup flag with a product")
            product = db.query(Product).filter(Product.id == flag.matched_product_id).first()
            if not product:
                raise ValueError(f"Linked product not found: {flag.matched_product_id}")

            brand_name = edits.get("brand_name")
            new_name = _edited_name(flag, edits.get("name"))
            old_name = product.name

            # Match BEFORE this product's own brand changes
            matches = find_bulk_fix_matches(
                db, product, brand_name=brand_name, old_name=old_name, new_name=new_name,
            )
            brand_ids = {m["product_id"] for m in matches["brand"]}
            name_ids = {m["product_id"] for m in matches["name"]}

            new_brand_id = None
            if brand_ids & set(requested):
                from services.normalization.scorer import ConfidenceScorer
                new_brand_id = ConfidenceScorer._get_or_create_brand(db, brand_name)

            for pid in requested:
                if pid not in brand_ids and pid not in name_ids:
                    skipped.append(pid)
                    continue
                other = db.query(Product).filter(Product.id == pid).first()
                if not other:
                    skipped.append(pid)
                    continue

                changes = {}
                if pid in brand_ids and new_brand_id and other.brand_id != new_brand_id:
                    changes["brand_name"] = {
                        "from": other.brand.name if other.brand else None,
                        "to": brand_name,
                    }
                    other.brand_id = new_brand_id
                    for variant in other.variants:
                        variant.brand_id = new_brand_id
                if pid in name_ids and other.name != new_name:
                    changes["name"] = {"from": other.name, "to": new_name}
                    other.name = new_name
                    for variant in other.variants:
                        variant.name = new_name

                # Resolve the product's own waiting cleanup flag, if any
                flag_resolved = False
                other_flag = (
                    db.query(ScraperFlag)
                    .filter(
                        ScraperFlag.matched_product_id == pid,
                        ScraperFlag.flag_type == "data_cleanup",
                        ScraperFlag.status == "pending",
                    )
                    .first()
                )
                if other_flag:
                    other_flag.status = "cleaned"
                    other_flag.resolved_by = admin_id
                    other_flag.resolved_at = datetime.utcnow()
                    other_flag.admin_notes = f"Fixed together with '{flag.original_name}'"
                    if changes:
                        other_flag.corrections = {
                            k: {"from": v["from"], "to": v["to"]} for k, v in changes.items()
                        }
                    other.is_active = True
                    flag_resolved = True

                also_fixed.append({
                    "product_id": pid,
                    "name": other.name,
                    "changes": sorted(changes.keys()),
                    "flag_resolved": flag_resolved,
                    "flag_id": other_flag.id if other_flag else None,
                })

        # Saves this product and everything above in one commit
        product_id = ScraperFlagProcessor.clean_and_activate(
            db=db, flag_id=flag_id, admin_id=admin_id, **edits,
        )

        if also_fixed:
            logger.info(
                f"Bulk fix with flag {flag_id}: also fixed {len(also_fixed)} product(s) "
                f"by admin {admin_id}"
            )
        return {"product_id": product_id, "also_fixed": also_fixed, "skipped": skipped}

    @staticmethod
    def delete_flagged_product(
        db: Session,
        flag_id: str,
        admin_id: str,
        notes: str = "",
    ) -> None:
        """
        Delete the product linked to a data_cleanup flag (garbage data).

        The product and its variants are deleted. The flag is kept with
        status='dismissed' for analytics.
        """
        from models import ScraperFlag, Product

        flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()
        if not flag:
            raise ValueError(f"ScraperFlag not found: {flag_id}")
        if flag.status != "pending":
            raise ValueError(f"Flag already resolved with status: {flag.status}")
        if flag.flag_type != "data_cleanup":
            raise ValueError(
                f"delete_flagged_product is only for data_cleanup flags, got: {flag.flag_type}"
            )

        # Delete the product if it exists
        if flag.matched_product_id:
            product = db.query(Product).filter(
                Product.id == flag.matched_product_id
            ).first()
            if product:
                # Price checks kept on these sizes go with them
                doomed = [v.id for v in product.variants] + [product.id]
                db.query(ScraperFlag).filter(
                    ScraperFlag.flag_type == "price_check",
                    ScraperFlag.matched_product_id.in_(doomed),
                ).delete(synchronize_session=False)
                # Delete variants first
                for variant in product.variants:
                    db.delete(variant)
                db.delete(product)

        # Resolve the flag
        flag.status = "dismissed"
        flag.resolved_by = admin_id
        flag.resolved_at = datetime.utcnow()
        flag.admin_notes = notes or "Product deleted (garbage data)"
        flag.matched_product_id = None  # Clear reference since product is gone

        db.commit()

        logger.info(
            f"Deleted flagged product for flag '{flag.original_name}' by admin {admin_id}"
        )

    @staticmethod
    def get_recent_resolutions(
        db: Session,
        limit: int = 20
    ) -> List[dict]:
        """Get recently resolved flags for audit trail"""
        from models import ScraperFlag

        flags = (
            db.query(ScraperFlag)
            .filter(ScraperFlag.status.in_(["approved", "rejected", "dismissed"]))
            .order_by(ScraperFlag.resolved_at.desc())
            .limit(limit)
            .all()
        )

        return [
            {
                "id": f.id,
                "original_name": f.original_name,
                "status": f.status,
                "resolved_by": f.resolved_by,
                "resolved_at": f.resolved_at.isoformat() if f.resolved_at else None,
                "admin_notes": f.admin_notes
            }
            for f in flags
        ]
