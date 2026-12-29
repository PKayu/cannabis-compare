"""The API must not scrape on its own unless it is told to."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

import database
import main
from config import Settings
from services import scheduler as scheduler_module


def test_scheduler_is_off_by_default() -> None:
    assert Settings.model_fields["enable_scraper_scheduler"].default is False


@pytest.mark.parametrize("enabled", [True, False])
def test_startup_follows_the_setting(monkeypatch, db_session, enabled: bool) -> None:
    fake = MagicMock(start=AsyncMock(), stop=AsyncMock(), job_count=0)
    register = MagicMock()
    monkeypatch.setattr(database, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(scheduler_module, "get_scheduler", lambda **_: fake)
    monkeypatch.setattr(scheduler_module, "register_all_scrapers", register)
    monkeypatch.setattr(main.settings, "enable_scraper_scheduler", enabled)

    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200

    assert register.called is enabled
    assert fake.start.await_count == fake.stop.await_count == int(enabled)
