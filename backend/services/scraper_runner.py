"""
Scraper Runner - Executes scrapers and saves results to database.

This service coordinates scraping operations:
1. Instantiates the scraper from the registry
2. Executes the scrape
3. Processes products through ConfidenceScorer (fuzzy matching + variants)
4. Updates prices in the database

Usage:
    runner = ScraperRunner(db)
    result = await runner.run_by_id("wholesomeco")
    # or run all scrapers:
    results = await runner.run_all()
"""
from datetime import datetime
from typing import Dict, Any, Optional, Set
import logging

from sqlalchemy.orm import Session

from models import Product, Price, Dispensary, ScraperRun
from services.normalization.scorer import ConfidenceScorer, load_rejected_matches
from services.normalization.weight_parser import SOLD_BY_STRENGTH, package_strength
from services.scrapers.registry import ScraperRegistry

logger = logging.getLogger(__name__)


class ScraperRunner:
    """
    Runs scrapers and saves data to database.

    Uses the ScraperRegistry to dynamically instantiate and run
    any registered scraper by its ID.
    """

    def __init__(self, db: Session, triggered_by: str = "manual"):
        """
        Initialize the scraper runner.

        Args:
            db: SQLAlchemy database session
            triggered_by: Who triggered the run ("scheduler", "manual", or admin user id)
        """
        self.db = db
        self.triggered_by = triggered_by

    async def run_by_id(self, scraper_id: str) -> Dict[str, Any]:
        """
        Run a scraper by its registry ID and save results to database.

        Every execution is logged to the scraper_runs table for monitoring.

        Args:
            scraper_id: The scraper's registry ID (e.g., "wholesomeco", "beehive")

        Returns:
            Dict containing:
                - status: "success" | "error" | "warning"
                - products_found: Number of products scraped
                - dispensary: Name of the dispensary
                - error: Error message if status is "error"
                - run_id: ID of the ScraperRun log entry

        Raises:
            ValueError: If scraper_id is not found in registry
        """
        config = ScraperRegistry.get(scraper_id)

        if not config:
            raise ValueError(
                f"Unknown scraper: '{scraper_id}'. "
                f"Available scrapers: {list(ScraperRegistry.get_all().keys())}"
            )

        if not config.enabled:
            logger.warning(f"Scraper '{scraper_id}' is disabled")
            return {
                "status": "error",
                "error": f"Scraper '{scraper_id}' is disabled",
                "scraper_id": scraper_id
            }

        # Create run log entry and commit immediately so it's visible
        # to other sessions (e.g., admin dashboard polling for status)
        run_log = ScraperRun(
            scraper_id=scraper_id,
            scraper_name=config.name,
            triggered_by=self.triggered_by,
            status="running"
        )
        self.db.add(run_log)
        self.db.commit()
        self.db.refresh(run_log)

        logger.info(f"Starting {config.name} scraper (run_id={run_log.id})...")

        try:
            # 1. Instantiate and run the scraper
            logger.info(f"Instantiating scraper class: {config.scraper_class}")
            logger.info(f"Scraper module: {config.scraper_class.__module__}")
            logger.info(f"Scraper name: {config.scraper_class.__name__}")
            scraper = config.scraper_class(dispensary_id=scraper_id)
            logger.info(f"Scraper instantiated successfully: {scraper}")
            logger.info(f"Calling scrape_products()...")
            products = await scraper.scrape_products()
            logger.info(f"scrape_products() returned {len(products)} products")

            if not products:
                logger.warning(f"No products found for {config.name}")
                run_log.complete(status="warning")
                self.db.commit()
                return {
                    "status": "warning",
                    "message": "No products found",
                    "count": 0,
                    "scraper_id": scraper_id,
                    "run_id": run_log.id
                }

            for scraped in products:
                if (scraped.category or "").lower() in SOLD_BY_STRENGTH:
                    scraped.weight = package_strength(
                        scraped.name, scraped.weight, scraper.piece_strength
                    )

            logger.info(f"Scraped {len(products)} products from {config.name}. Saving to DB...")

            # 2. Get or create the dispensary record
            # Retry with rollback if SQLite "database is locked" causes a
            # PendingRollbackError — this is the #1 cause of Curaleaf failures.
            for _db_attempt in range(3):
                try:
                    dispensary = self._get_or_create_dispensary(
                        name=config.dispensary_name,
                        location=config.dispensary_location
                    )
                    # Link run log to dispensary now that we have it
                    run_log.dispensary_id = dispensary.id
                    self.db.flush()
                    break
                except Exception as db_err:
                    if "database is locked" in str(db_err) or "PendingRollbackError" in type(db_err).__name__:
                        logger.warning(f"DB lock on dispensary update (attempt {_db_attempt + 1}/3): {db_err}")
                        self.db.rollback()
                        # Re-fetch the run_log since rollback detached it
                        run_log = self.db.query(ScraperRun).filter(ScraperRun.id == run_log.id).first()
                        if _db_attempt == 2:
                            raise
                        import time
                        time.sleep(1 + _db_attempt)
                    else:
                        raise

            # 3. Pre-load master product candidates for fuzzy matching
            from collections import defaultdict
            from sqlalchemy.orm import aliased as _aliased

            master_products = (
                self.db.query(Product)
                .filter(Product.is_master.is_(True))
                # Oldest first, so ties always resolve to the same product
                .order_by(Product.created_at, Product.id)
                .all()
            )

            # Build a map of master_product_id → set of dispensary_ids it already has prices at.
            # Used by ConfidenceScorer to restrict near-miss flags to cross-dispensary pairs only.
            master_ids = [m.id for m in master_products]
            _VariantAlias = _aliased(Product)
            _disp_rows = (
                self.db.query(_VariantAlias.master_product_id, Price.dispensary_id)
                .join(Price, Price.product_id == _VariantAlias.id)
                .filter(
                    _VariantAlias.master_product_id.in_(master_ids),
                    _VariantAlias.is_master.is_(False),
                )
                .distinct()
                .all()
            )
            _product_disp_ids: dict = defaultdict(set)
            for _pid, _did in _disp_rows:
                _product_disp_ids[_pid].add(_did)

            # Variant weights per master, for the weight-match scoring signal
            _weight_rows = (
                self.db.query(Product.master_product_id, Product.weight_grams)
                .filter(
                    Product.master_product_id.in_(master_ids),
                    Product.is_master.is_(False),
                    Product.weight_grams.isnot(None),
                )
                .all()
            )
            _product_weights: dict = defaultdict(set)
            for _pid, _wg in _weight_rows:
                _product_weights[_pid].add(_wg)

            candidates = [
                {
                    "id": m.id,
                    "name": m.name,
                    "brand": m.brand.name if m.brand else "",
                    "product_type": m.product_type,
                    "weight_grams_set": _product_weights.get(m.id, set()),
                    "dispensary_ids": _product_disp_ids.get(m.id, set()),
                }
                for m in master_products
            ]

            rejected_matches = load_rejected_matches(self.db, dispensary.id)

            # 4. Process each product through ConfidenceScorer
            processed_count = 0
            flags_created = 0
            seen_product_ids = set()
            available_product_ids = set()

            for scraped in products:
                # Create savepoint before processing each product
                # This allows per-product rollback without losing entire batch
                savepoint = self.db.begin_nested()
                try:
                    product_id, action = ConfidenceScorer.process_scraped_product(
                        db=self.db,
                        scraped_product=scraped,
                        dispensary_id=dispensary.id,
                        candidates=candidates,
                        rejected_matches=rejected_matches
                    )

                    if action in ("new_product_flagged", "review_flag_created"):
                        flags_created += 1

                    if product_id:
                        product = self.db.query(Product).filter(
                            Product.id == product_id
                        ).first()
                        if product:
                            # Some menus list a product twice, with a sold-out
                            # entry beside the available one. Keep the available one.
                            if scraped.in_stock or product_id not in available_product_ids:
                                self._update_price(
                                    product,
                                    dispensary,
                                    scraped.price,
                                    scraped.in_stock,
                                    scraped.url
                                )
                            processed_count += 1

                    savepoint.commit()  # Commit this product's changes
                    if product_id:
                        seen_product_ids.add(product_id)
                        if scraped.in_stock:
                            available_product_ids.add(product_id)

                except Exception as e:
                    logger.error(
                        f"Failed to process product '{scraped.name}': {e}",
                        exc_info=True
                    )
                    # Rollback ONLY this product's changes, not the entire batch
                    savepoint.rollback()
                    continue

            # 5. Record which listings are still on the menu
            self._confirm_listings(run_log, dispensary, seen_product_ids, processed_count)

            # 6. Complete run log and commit all changes
            run_log.complete(
                status="success",
                products_found=len(products),
                products_processed=processed_count,
                flags_created=flags_created
            )

            # Explicit commit with error handling
            try:
                self.db.commit()
                logger.info(f"Database import complete for {config.name}! " +
                           f"Processed: {processed_count}, Flags: {flags_created}")
            except Exception as commit_error:
                logger.error(f"Failed to commit scraper run: {commit_error}", exc_info=True)
                self.db.rollback()
                raise  # Re-raise to mark run as failed

            return {
                "status": "success",
                "products_found": len(products),
                "products_processed": processed_count,
                "dispensary": config.dispensary_name,
                "scraper_id": scraper_id,
                "run_id": run_log.id
            }

        except Exception as e:
            logger.error(f"Scraper {scraper_id} failed: {e}", exc_info=True)
            run_log.complete(
                status="error",
                error_message=str(e),
                error_type=type(e).__name__
            )
            self.db.commit()
            return {
                "status": "error",
                "error": str(e),
                "scraper_id": scraper_id,
                "run_id": run_log.id
            }

    async def run_all(self) -> Dict[str, Any]:
        """
        Run all enabled scrapers and save results to database.

        Returns:
            Dict mapping scraper IDs to their results
        """
        results = {}

        for config in ScraperRegistry.get_enabled():
            try:
                result = await self.run_by_id(config.id)
                results[config.id] = result
            except Exception as e:
                logger.error(f"Failed to run {config.name}: {e}")
                results[config.id] = {
                    "status": "error",
                    "error": str(e),
                    "scraper_id": config.id
                }

        return results

    # ========== Backwards Compatibility Methods ==========

    async def run_wholesomeco(self) -> Dict[str, Any]:
        """
        Run WholesomeCo scraper (backwards compatibility).

        Deprecated: Use run_by_id("wholesomeco") instead.
        """
        return await self.run_by_id("wholesomeco")

    # ========== Helper Methods ==========

    def _get_or_create_dispensary(self, name: str, location: str) -> Dispensary:
        """
        Get existing dispensary or create a new one.

        Args:
            name: Dispensary name
            location: Dispensary location

        Returns:
            Dispensary database record
        """
        dispensary = self.db.query(Dispensary).filter(
            Dispensary.name == name
        ).first()

        if not dispensary:
            dispensary = Dispensary(name=name, location=location)
            self.db.add(dispensary)
            self.db.flush()

        return dispensary

    def _confirm_listings(
        self,
        run_log: ScraperRun,
        dispensary: Dispensary,
        seen_product_ids: Set[str],
        processed_count: int
    ) -> None:
        """
        Date the listings this run saw, and mark the rest out of stock.

        Dispensaries drop sold-out products from their menus, so a listing that
        a complete run did not see is no longer for sale. A run that saved less than half
        of what the previous one did was probably cut short, so it removes nothing;
        if the menu really shrank, the next run will match this one and catch up.

        Args:
            run_log: Log entry of the current run
            dispensary: Dispensary that was scraped
            seen_product_ids: Products whose price this run saved
            processed_count: Number of scraped products saved
        """
        if not seen_product_ids:
            return

        self.db.flush()
        listings = self.db.query(Price).filter(Price.dispensary_id == dispensary.id)
        listings.filter(Price.product_id.in_(seen_product_ids)).update(
            {Price.last_updated: datetime.utcnow()}, synchronize_session=False
        )

        previous = (
            self.db.query(ScraperRun.products_processed)
            .filter(
                ScraperRun.scraper_id == run_log.scraper_id,
                ScraperRun.status == "success",
                ScraperRun.id != run_log.id
            )
            .order_by(ScraperRun.started_at.desc())
            .first()
        )
        if previous and processed_count < (previous.products_processed or 0) / 2:
            logger.warning(
                f"{dispensary.name}: saved {processed_count} products, but "
                f"{previous.products_processed} last time. Leaving unseen listings in stock."
            )
            return

        # last_updated keeps the date the listing was last seen
        removed = listings.filter(
            Price.in_stock.is_(True),
            Price.product_id.notin_(seen_product_ids)
        ).update(
            {Price.in_stock: False, Price.last_updated: Price.last_updated},
            synchronize_session=False
        )
        logger.info(f"{dispensary.name}: {removed} listings no longer on the menu")

    def _update_price(
        self,
        product: Product,
        dispensary: Dispensary,
        amount: float,
        in_stock: bool,
        product_url: Optional[str] = None
    ) -> None:
        """
        Update or create price record for a product at a dispensary.

        Args:
            product: Product database record
            dispensary: Dispensary database record
            amount: Price amount
            in_stock: Whether the product is in stock
            product_url: Direct link to product page at dispensary
        """
        # First check in session (for newly added but uncommitted prices)
        for obj in self.db.new:
            if isinstance(obj, Price):
                if obj.product_id == product.id and obj.dispensary_id == dispensary.id:
                    # Price already added to session, update it
                    if obj.amount != amount or obj.in_stock != in_stock or obj.product_url != product_url:
                        obj.amount = amount
                        obj.in_stock = in_stock
                        obj.product_url = product_url
                        obj.last_updated = datetime.utcnow()
                    return

        # Check in database
        price = self.db.query(Price).filter(
            Price.product_id == product.id,
            Price.dispensary_id == dispensary.id
        ).first()

        if price:
            # Update existing price if changed
            if price.amount != amount or price.in_stock != in_stock or price.product_url != product_url:
                price.update_price(amount)
                price.in_stock = in_stock
                price.product_url = product_url
                price.last_updated = datetime.utcnow()
        else:
            # Create new price record
            new_price = Price(
                product_id=product.id,
                dispensary_id=dispensary.id,
                amount=amount,
                in_stock=in_stock,
                product_url=product_url
            )
            self.db.add(new_price)
