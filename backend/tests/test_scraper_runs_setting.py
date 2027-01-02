"""An API-only server must refuse to start scrapers."""
from config import settings
from routers.auth import verify_admin


def test_runs_are_refused_when_turned_off(client, test_app, monkeypatch) -> None:
    monkeypatch.setitem(test_app.dependency_overrides, verify_admin, lambda: None)
    monkeypatch.setattr(settings, "scraper_runs_enabled", False)
    response = client.post("/api/admin/scrapers/run/wholesomeco")
    assert response.status_code == 409
    assert "GitHub Actions" in response.json()["detail"]


def test_runs_are_allowed_by_default() -> None:
    assert type(settings).model_fields["scraper_runs_enabled"].default is True
