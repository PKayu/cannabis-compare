"""Tests for the scheduled scraper script used by GitHub Actions."""
import asyncio

import pytest

import run_scheduled_scrapers as script
from models import ScraperRun


class _FakeRunner:
    """Stand-in for ScraperRunner whose outcome depends on the scraper ID."""

    calls: list[str] = []

    def __init__(self, db, triggered_by: str) -> None:
        self.db = db

    async def run_by_id(self, scraper_id: str) -> dict:
        self.calls.append(scraper_id)
        if scraper_id == "hangs":
            self.db.add(ScraperRun(scraper_id="hangs", scraper_name="Hangs", status="running"))
            self.db.commit()
            await asyncio.sleep(60)
        if scraper_id == "crashes":
            raise RuntimeError("boom")
        if scraper_id == "empty":
            return {"status": "warning", "message": "No products found"}
        return {"status": "success", "products_found": 2, "products_processed": 2}


@pytest.fixture(autouse=True)
def _fakes(monkeypatch, db_session) -> None:
    """Use the test database and fake runner instead of real ones."""
    _FakeRunner.calls = []
    monkeypatch.setattr(script, "ScraperRunner", _FakeRunner)
    monkeypatch.setattr(script, "SessionLocal", lambda: db_session)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)


def test_skip_list_applies_only_when_no_ids_are_requested() -> None:
    selected = script.select_scrapers([], "curaleaf-lehi, wholesomeco")
    assert "zion-medicinal" in selected
    assert "curaleaf-lehi" not in selected and "wholesomeco" not in selected
    assert script.select_scrapers(["curaleaf-lehi"], "curaleaf-lehi") == ["curaleaf-lehi"]


def test_unknown_ids_are_rejected() -> None:
    with pytest.raises(ValueError, match="typo"):
        script.select_scrapers(["typo"], "")
    with pytest.raises(ValueError, match="typo"):
        script.select_scrapers([], "typo")


@pytest.mark.parametrize("bad", ["crashes", "empty"])
def test_one_bad_scraper_fails_the_run_but_not_the_others(bad: str) -> None:
    assert asyncio.run(script.run_scrapers(["good", bad, "also-good"])) is False
    assert _FakeRunner.calls == ["good", bad, "also-good"]
    assert asyncio.run(script.run_scrapers(["good"])) is True


def test_timeout_closes_the_run_log(db_session) -> None:
    result = asyncio.run(script.run_one("hangs", timeout=0.05))
    assert result["status"] == "error"
    run = db_session.query(ScraperRun).filter(ScraperRun.scraper_id == "hangs").one()
    assert (run.status, run.error_type) == ("error", "TimeoutError")


def test_stores_that_block_github_run_only_on_request() -> None:
    assert "flower-shop-logan" not in script.select_scrapers([], "")
    assert "wholesomeco" in script.select_scrapers([], "")
    assert script.select_scrapers(["flower-shop-logan"], "") == ["flower-shop-logan"]
