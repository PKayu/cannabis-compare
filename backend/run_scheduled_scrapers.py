"""
Run every enabled and scheduled scraper once, one after another, then exit.

Used by .github/workflows/scrape.yml. Scrapers run sequentially on purpose:
each one loads the product catalog up front to match against, so overlapping
runs would create duplicate products.

Usage:
    python run_scheduled_scrapers.py                    # all scheduled scrapers
    python run_scheduled_scrapers.py wholesomeco bloc-st-george

Environment:
    SKIP_SCRAPERS: comma-separated IDs to leave out when no IDs are given

Exits 1 if any scraper errored, timed out or found no products.
"""
import asyncio
import logging
import os
import sys
import time

from database import SessionLocal
from models import ScraperRun
from run_scraper_subprocess import ScraperRunner  # also registers every scraper
from services.scrapers.registry import ScraperRegistry

logger = logging.getLogger(__name__)

TRIGGERED_BY = "github-actions" if os.getenv("GITHUB_ACTIONS") else "scheduled-script"
SCRAPER_TIMEOUT_SECONDS = 1800  # large menus save slowly over a remote database connection


def select_scrapers(requested: list[str], skip: str) -> list[str]:
    """
    Decide which scraper IDs to run.

    Args:
        requested: IDs given on the command line; empty means all scheduled
        skip: Comma-separated IDs to leave out, ignored when IDs are requested

    Returns:
        Scraper IDs in run order

    Raises:
        ValueError: If any requested or skipped ID is not registered
    """
    skipped = {s.strip() for s in skip.split(",") if s.strip()}
    unknown = sorted((set(requested) | skipped) - set(ScraperRegistry.get_all()))
    if unknown:
        raise ValueError(f"Unknown scraper IDs: {', '.join(unknown)}")
    if requested:
        return requested
    return [c.id for c in ScraperRegistry.get_enabled() if c.scheduled and c.id not in skipped]


async def run_one(scraper_id: str, timeout: float = SCRAPER_TIMEOUT_SECONDS) -> dict:
    """
    Run one scraper with its own database session and a time limit.

    Args:
        scraper_id: The scraper's registry ID
        timeout: Seconds before the run is cancelled

    Returns:
        The ScraperRunner result dict, or an error dict on failure
    """
    db = SessionLocal()
    try:
        runner = ScraperRunner(db, triggered_by=TRIGGERED_BY)
        return await asyncio.wait_for(runner.run_by_id(scraper_id), timeout)
    except asyncio.TimeoutError:
        message = f"Timed out after {timeout:g}s"
        db.rollback()
        # Cancellation skips the runner's own error handling, so close its log entry
        run = (
            db.query(ScraperRun)
            .filter(ScraperRun.scraper_id == scraper_id, ScraperRun.status == "running")
            .order_by(ScraperRun.started_at.desc())
            .first()
        )
        if run:
            run.complete(status="error", error_message=message, error_type="TimeoutError")
            db.commit()
        return {"status": "error", "error": message}
    except Exception as e:
        logger.exception("Scraper '%s' crashed", scraper_id)
        return {"status": "error", "error": str(e)}
    finally:
        db.close()


async def run_scrapers(scraper_ids: list[str]) -> bool:
    """
    Run scrapers in order and print a summary line for each.

    Args:
        scraper_ids: Scraper IDs to run

    Returns:
        True if every scraper succeeded
    """
    lines = []
    all_ok = True
    for scraper_id in scraper_ids:
        started = time.monotonic()
        result = await run_one(scraper_id)
        ok = result.get("status") == "success"
        all_ok = all_ok and ok
        if ok:
            detail = f"{result['products_processed']}/{result['products_found']} products saved"
        else:
            detail = result.get("error") or result.get("message", "")
        detail = " ".join(detail.split())[:200]
        lines.append(f"{'OK  ' if ok else 'FAIL'} {scraper_id}: {detail} ({time.monotonic() - started:.0f}s)")
        print(lines[-1], flush=True)

    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write("```\n" + "\n".join(lines) + "\n```\n")
    return all_ok


def main() -> int:
    """Run the selected scrapers and return the process exit code."""
    # The per-product INFO logs would bury the results
    logging.getLogger().setLevel(logging.WARNING)
    try:
        scraper_ids = select_scrapers(sys.argv[1:], os.getenv("SKIP_SCRAPERS", ""))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    return 0 if asyncio.run(run_scrapers(scraper_ids)) else 1


if __name__ == "__main__":
    sys.exit(main())
