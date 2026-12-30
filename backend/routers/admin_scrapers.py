"""
Admin routes for scraper monitoring and run history.

Provides endpoints for:
- Viewing scraper run history with filtering
- Health metrics per scraper (success rates, durations)
- Starting a run on a server that has browsers
- Data quality metrics
"""
import asyncio
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query  # noqa: F401
from sqlalchemy.orm import Session, aliased
from sqlalchemy import func, desc
from typing import Optional, List
from datetime import datetime, timedelta
from pydantic import BaseModel

from database import get_db
from models import ScraperRun, Product, Price, Brand
from services.scrapers.registry import ScraperRegistry
from routers.auth import verify_admin
from config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/scrapers", tags=["admin-scrapers"], dependencies=[Depends(verify_admin)])


# Scrapes run every 6 hours, so this allows for one missed and one slow scrape
LATE_AFTER = timedelta(hours=13)


def require_scraper_runs() -> None:
    """Dependency that refuses to scrape on servers without browsers."""
    if not settings.scraper_runs_enabled:
        raise HTTPException(
            status_code=409,
            detail="This server does not run scrapers. Start the 'Scrape dispensary prices' workflow on GitHub Actions instead.",
        )


# === Pydantic Response Models ===

class ScraperRunResponse(BaseModel):
    id: str
    scraper_id: str
    scraper_name: str
    dispensary_id: Optional[str] = None
    started_at: str
    completed_at: Optional[str] = None
    duration_seconds: Optional[float] = None
    status: str
    products_found: int
    products_processed: int
    flags_created: int
    error_message: Optional[str] = None
    error_type: Optional[str] = None
    triggered_by: Optional[str] = None


class ScraperHealthResponse(BaseModel):
    scraper_id: str
    scraper_name: str
    scheduled: bool
    state: str  # "healthy", "failed", "late" (missed two scrapes) or "off"
    total_runs_7d: int
    failed_runs_7d: int
    avg_duration_seconds: Optional[float] = None
    avg_products_7d: Optional[int] = None
    last_run_at: Optional[str] = None
    last_success_at: Optional[str] = None
    last_products_found: Optional[int] = None
    recent_statuses: List[str]  # newest first


class QualityMetricsResponse(BaseModel):
    thc_product_count: int
    missing_thc_count: int
    missing_thc_pct: float
    unknown_brand_count: int


def utc_iso(value: Optional[datetime]) -> Optional[str]:
    """Format a stored UTC time so browsers convert it to the local time zone."""
    return f"{value.isoformat()}Z" if value else None


# === Run History ===

@router.get("/runs", response_model=List[ScraperRunResponse])
async def get_scraper_runs(
    db: Session = Depends(get_db),
    scraper_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0)
):
    """Get paginated scraper run history with optional filtering."""
    query = db.query(ScraperRun).order_by(desc(ScraperRun.started_at))

    if scraper_id:
        query = query.filter(ScraperRun.scraper_id == scraper_id)
    if status:
        query = query.filter(ScraperRun.status == status)

    runs = query.offset(offset).limit(limit).all()

    return [
        ScraperRunResponse(
            id=r.id,
            scraper_id=r.scraper_id,
            scraper_name=r.scraper_name,
            dispensary_id=r.dispensary_id,
            started_at=utc_iso(r.started_at),
            completed_at=utc_iso(r.completed_at),
            duration_seconds=r.duration_seconds,
            status=r.status,
            products_found=r.products_found or 0,
            products_processed=r.products_processed or 0,
            flags_created=r.flags_created or 0,
            error_message=r.error_message,
            error_type=r.error_type,
            triggered_by=r.triggered_by,
        )
        for r in runs
    ]


# === Health Metrics ===

@router.get("/health", response_model=List[ScraperHealthResponse])
async def get_scraper_health(db: Session = Depends(get_db)):
    """Get the state and 7-day metrics of every registered scraper, scheduled ones first."""
    now = datetime.utcnow()
    results = []

    for sid, config in ScraperRegistry.get_all().items():
        runs = (
            db.query(ScraperRun)
            .filter(ScraperRun.scraper_id == sid)
            .order_by(desc(ScraperRun.started_at))
        )
        recent = runs.limit(5).all()
        week = runs.filter(ScraperRun.started_at >= now - timedelta(days=7)).all()
        good = [r for r in week if r.status == "success"]
        durations = [r.duration_seconds for r in week if r.duration_seconds is not None]
        last_success = runs.filter(ScraperRun.status == "success").first()

        scheduled = config.enabled and config.scheduled
        finished = [r.status for r in recent if r.status != "running"]
        if not scheduled:
            state = "off"
        elif finished and finished[0] != "success":
            state = "failed"
        elif not last_success or now - last_success.started_at > LATE_AFTER:
            state = "late"
        else:
            state = "healthy"

        results.append(ScraperHealthResponse(
            scraper_id=sid,
            scraper_name=config.name,
            scheduled=scheduled,
            state=state,
            total_runs_7d=len(week),
            failed_runs_7d=sum(1 for r in week if r.status == "error"),
            avg_duration_seconds=round(sum(durations) / len(durations), 1) if durations else None,
            avg_products_7d=round(sum(r.products_found or 0 for r in good) / len(good)) if good else None,
            last_run_at=utc_iso(recent[0].started_at) if recent else None,
            last_success_at=utc_iso(last_success.started_at) if last_success else None,
            last_products_found=recent[0].products_found if recent else None,
            recent_statuses=[r.status for r in recent],
        ))

    return sorted(results, key=lambda r: not r.scheduled)


# === Manual Runs (only on a server with browsers, such as a local one) ===

async def _run_scraper_in_background(scraper_id: str) -> None:
    """Run a scraper in a separate subprocess (for background execution).

    This avoids Playwright + FastAPI event loop conflicts by running the scraper
    in an isolated process with its own asyncio.run() context.
    """
    from services.scraper_subprocess import run_scraper_subprocess_async

    try:
        logger.info(f"Starting subprocess for scraper '{scraper_id}'")

        # Run scraper in subprocess with 900-second timeout
        result = await run_scraper_subprocess_async(scraper_id, timeout=900)

        logger.info(f"Subprocess for scraper '{scraper_id}' completed: {result['status']}")

    except Exception as e:
        logger.error(f"Failed to run scraper '{scraper_id}' in subprocess: {e}", exc_info=True)


@router.post("/run/{scraper_id}", dependencies=[Depends(require_scraper_runs)])
async def trigger_scraper_run(
    scraper_id: str,
    background_tasks: BackgroundTasks,
):
    """Manually trigger a scraper run in the background.

    Returns immediately with status 'started'. The scraper runs
    asynchronously -- poll /health or /runs to check progress.
    """
    config = ScraperRegistry.get(scraper_id)
    if not config:
        raise HTTPException(status_code=404, detail=f"Scraper '{scraper_id}' not found")

    if not config.enabled:
        raise HTTPException(status_code=400, detail=f"Scraper '{scraper_id}' is disabled")

    # Schedule the scraper to run in the background with its own DB session
    # Use asyncio.create_task() which uses the current running event loop
    asyncio.create_task(_run_scraper_in_background(scraper_id))

    return {
        "status": "started",
        "scraper_id": scraper_id,
        "scraper_name": config.name,
        "message": f"Scraper '{config.name}' started. Poll /health or /runs to check progress."
    }


# === Data Quality Metrics ===

@router.get("/quality/metrics", response_model=QualityMetricsResponse)
async def get_quality_metrics(db: Session = Depends(get_db)):
    """Get what is missing from the products shoppers can buy now."""
    Variant = aliased(Product)
    in_stock = (
        db.query(Product)
        .filter(
            Product.is_master.is_(True),
            Product.is_active.is_(True),
            db.query(Price.id)
            .join(Variant, Variant.id == Price.product_id)
            .filter(Variant.master_product_id == Product.id, Price.in_stock.is_(True))
            .exists(),
        )
    )
    # Only these are sold by THC percentage
    by_percentage = in_stock.filter(Product.product_type.in_(["flower", "vape", "concentrate"]))
    total = by_percentage.count()
    missing_thc = by_percentage.filter(Product.thc_percentage.is_(None)).count()

    return QualityMetricsResponse(
        thc_product_count=total,
        missing_thc_count=missing_thc,
        missing_thc_pct=round(missing_thc / total * 100, 1) if total else 0.0,
        unknown_brand_count=(
            in_stock.join(Brand, Brand.id == Product.brand_id)
            .filter(func.lower(Brand.name) == "unknown", Product.product_type != "hardware")
            .count()
        ),
    )
