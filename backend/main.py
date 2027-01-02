"""
Main FastAPI application entry point for Utah Cannabis Aggregator

This module:
1. Initializes the FastAPI application
2. Registers all API routers
3. Imports scrapers to trigger self-registration via decorators
4. Configures CORS middleware
"""
import sys
import asyncio

# Set ProactorEventLoop for Python 3.12 + Playwright compatibility
# This matches what asyncio.run() uses by default and works with Playwright
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from routers import (
    admin_flags, admin_scrapers, search, products, dispensaries, auth, users,
    reviews, watchlist, notifications
)

# Import all scrapers to trigger self-registration via @register_scraper decorator
# These imports must happen at module level for the registry to be populated
# The imported classes are not used directly - the decorator registers them
# OLD HTTP-based scraper - replaced with Playwright version below
# from services.scrapers.wholesome_co_scraper import WholesomeCoScraper  # noqa: F401
# iHeartJane: not pointed at a live website yet — disabled to reduce noise
# from services.scrapers.iheartjane_scraper import IHeartJaneScraper  # noqa: F401
from services.scrapers.playwright_scraper import (  # noqa: F401
    WholesomeCoScraper as WholesomeCoPlaywrightScraper,
)
from services.scrapers.curaleaf_scraper import (  # noqa: F401
    CuraleafLehiScraper,
    CuraleafProvoScraper,
    CuraleafSpringvilleScraper,
    CuraleafPaysonScraper,
    CuraleafParkCityScraper,
)
from services.scrapers.beehive_farmacy_scraper import (  # noqa: F401
    BeehiveFarmacyBrighamScraper,
    BeehiveFarmacySLCScraper,
)
from services.scrapers.zion_medicinal_scraper import ZionMedicinalScraper  # noqa: F401
from services.scrapers.dragonfly_wellness_scraper import DragonFlyWellnessSLCScraper  # noqa: F401
from services.scrapers.bloc_pharmacy_scraper import (  # noqa: F401
    BlocPharmacySouthJordanScraper,
    BlocPharmacyStGeorgeScraper,
)
from services.scrapers.flower_shop_scraper import (  # noqa: F401
    FlowerShopLoganScraper,
    FlowerShopOgdenScraper,
)
from services.scrapers.the_forest_scraper import TheForestMurrayScraper  # noqa: F401
from services.scrapers.dragonfly_price_scraper import DragonFlyWellnessPriceScraper  # noqa: F401

from services.scrapers.registry import ScraperRegistry

from config import settings

import logging
logger = logging.getLogger(__name__)

# Validate critical settings at startup
if not settings.secret_key or len(settings.secret_key) < 32:
    _secret_msg = (
        "SECRET_KEY is missing or too short (need >= 32 chars) — JWTs would be forgeable. "
        "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\" "
        "and set SECRET_KEY=<value> in the environment."
    )
    if settings.debug:
        # Dev convenience only: warn but allow startup with an insecure key.
        logger.warning("SECURITY: %s", _secret_msg)
    else:
        # Production: fail closed rather than silently signing tokens with a weak key.
        raise RuntimeError(f"SECURITY: {_secret_msg}")

# Warn if Supabase credentials are missing (auth will silently fail without them)
if not settings.supabase_url or not settings.supabase_service_key:
    logger.warning(
        "SUPABASE_URL and/or SUPABASE_SERVICE_KEY not configured. "
        "Supabase OAuth token verification will fail. "
        "Set these in backend/.env"
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """
    Manage application lifespan events.

    On startup:
    1. Log all registered scrapers
    2. Start the scraper scheduler if ENABLE_SCRAPER_SCHEDULER is set
    """
    # Clean up zombie "running" ScraperRun entries from previous sessions
    from datetime import datetime, timedelta, timezone
    from database import SessionLocal
    from models import ScraperRun
    _db = SessionLocal()
    try:
        stale_cutoff = datetime.now(timezone.utc) - timedelta(hours=1)
        stale_runs = (
            _db.query(ScraperRun)
            .filter(ScraperRun.status == "running", ScraperRun.started_at < stale_cutoff)
            .all()
        )
        for run in stale_runs:
            run.complete(
                status="error",
                error_message="Marked stale on server startup (was still 'running' after 1 hour)",
                error_type="StaleRunCleanup",
            )
        if stale_runs:
            _db.commit()
            logger.info(f"Cleaned up {len(stale_runs)} stale 'running' scraper entries")
    finally:
        _db.close()

    # Log registered scrapers at startup
    scrapers = ScraperRegistry.get_all()
    logger.info(f"Registered {len(scrapers)} scrapers:")
    for scraper_id, config in scrapers.items():
        status = "enabled" if config.enabled else "disabled"
        logger.info(f"  - {config.name} ({scraper_id}): {status}")

    # Start the scraper scheduler with persistent job storage
    from services.scheduler import get_scheduler, register_all_scrapers
    from config import settings
    if settings.enable_scraper_scheduler:
        scheduler = get_scheduler(database_url=settings.database_url)
        register_all_scrapers(scheduler)
        await scheduler.start()
        logger.info(f"Scraper scheduler started with {scheduler.job_count} jobs")
    else:
        logger.info("Scraper scheduler disabled (ENABLE_SCRAPER_SCHEDULER is not set)")

    yield

    # Graceful shutdown - wait for running jobs to complete
    if settings.enable_scraper_scheduler:
        await get_scheduler().stop(wait=True)
        logger.info("Scraper scheduler stopped")

# Rate limiter (keyed by client IP)
limiter = Limiter(key_func=get_remote_address)

# Initialize FastAPI app
app = FastAPI(
    title="Utah Cannabis Aggregator API",
    description="REST API for cannabis price aggregation and reviews",
    version="0.1.0",
    lifespan=lifespan
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Register routers
app.include_router(admin_flags.router)
app.include_router(admin_scrapers.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(reviews.router)
app.include_router(search.router)
app.include_router(products.router)
app.include_router(dispensaries.router)
app.include_router(watchlist.router)
app.include_router(notifications.router)


# Configure CORS — set ALLOWED_ORIGINS in .env as comma-separated list.
# Dev fallback includes localhost variants for convenience.
_default_origins = [
    "http://localhost:3000",
    "http://localhost:4001",
    "http://localhost:4002",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:4001",
    "http://127.0.0.1:4002",
]
import os as _os
_env_origins = _os.getenv("ALLOWED_ORIGINS", "")
_allowed_origins = (
    [o.strip() for o in _env_origins.split(",") if o.strip()]
    if _env_origins
    else _default_origins
)
# Optional pattern for preview deployments whose address changes on every push,
# for example ALLOWED_ORIGIN_REGEX=https://cannabis-compare-[a-z0-9-]+-flamango\.vercel\.app
# Only set this on a backend that serves previews; keep it unset in production.
_allowed_origin_regex = _os.getenv("ALLOWED_ORIGIN_REGEX", "").strip() or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_origin_regex=_allowed_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
    expose_headers=["X-Total-Count"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler so unhandled exceptions never leak stack traces to clients."""
    logger.error("Unhandled exception on %s %s", request.method, request.url, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})

# Health check endpoint
@app.get("/health")
async def health_check():
    """
    Health check endpoint to verify API is running
    """
    return {"status": "healthy", "version": "0.1.0"}

# Root endpoint
@app.get("/")
async def root():
    """
    Root endpoint - API information
    """
    return {
        "message": "Utah Cannabis Aggregator API",
        "docs": "/docs",
        "openapi": "/openapi.json"
    }



if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
