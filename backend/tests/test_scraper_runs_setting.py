"""An API-only server must refuse to start scrapers."""
import pytest

from config import settings
from routers.auth import verify_admin


@pytest.mark.parametrize("method,path", [
    ("post", "/api/admin/scrapers/run/wholesomeco"),
    ("post", "/scrapers/run/all"),
    ("post", "/scrapers/run/wholesomeco"),
    ("get", "/scrapers/test/wholesomeco"),
])
def test_runs_are_refused_when_turned_off(client, test_app, monkeypatch, method: str, path: str) -> None:
    monkeypatch.setitem(test_app.dependency_overrides, verify_admin, lambda: None)
    monkeypatch.setattr(settings, "scraper_runs_enabled", False)
    response = getattr(client, method)(path)
    assert response.status_code == 409
    assert "GitHub Actions" in response.json()["detail"]


def test_runs_are_allowed_by_default() -> None:
    assert type(settings).model_fields["scraper_runs_enabled"].default is True
