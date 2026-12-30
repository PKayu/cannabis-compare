"""CORS checks against the real app; the shared `test_app` fixture allows every method."""
import pytest
from fastapi.testclient import TestClient

from main import _allowed_origins, app


def _methods_used_by_routes() -> list[str]:
    """Return every HTTP method that a registered API route accepts."""
    methods: set[str] = set()
    for route in app.routes:
        methods |= getattr(route, "methods", None) or set()
    return sorted(methods - {"HEAD", "OPTIONS"})


def test_routes_include_patch() -> None:
    """Guard the parametrized test below against silently skipping PATCH."""
    assert "PATCH" in _methods_used_by_routes()


@pytest.mark.parametrize("method", _methods_used_by_routes())
def test_browser_preflight_allows_every_route_method(method: str) -> None:
    """Browsers must be able to call every method the API exposes."""
    response = TestClient(app).options(
        "/api/users/me",
        headers={
            "Origin": _allowed_origins[0],
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert method in response.headers["access-control-allow-methods"]


def test_browsers_can_read_the_result_count() -> None:
    """Search reports how many products match in a header, which browsers hide by default."""
    response = TestClient(app).get("/health", headers={"Origin": _allowed_origins[0]})
    assert "X-Total-Count" in response.headers["access-control-expose-headers"]
