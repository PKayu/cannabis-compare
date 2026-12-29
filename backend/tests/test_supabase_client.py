"""SupabaseClient must work with both current (sb_) and legacy (JWT) keys."""
from typing import Optional
from unittest.mock import MagicMock

import pytest
import requests

from config import settings
from services import supabase_client as module
from services.supabase_client import SupabaseClient  # the real class; conftest swaps the module's

NEW_KEY = "sb_secret_example"
LEGACY_KEY = "header.payload.signature"


@pytest.fixture
def http(monkeypatch) -> MagicMock:
    """Stand in for the network and configure a project."""
    monkeypatch.setattr(module, "SupabaseClient", SupabaseClient)
    monkeypatch.setattr(settings, "supabase_url", "https://project.supabase.co/")
    monkeypatch.setattr(settings, "supabase_service_key", NEW_KEY)
    mock = MagicMock(return_value=MagicMock(ok=True, json=lambda: {"id": "u1", "email": "a@example.com"}))
    monkeypatch.setattr(module.requests, "request", mock)
    return mock


def test_verify_session_sends_the_users_token(http) -> None:
    assert SupabaseClient.verify_session("user-token") == {"id": "u1", "email": "a@example.com"}
    assert http.call_args.args == ("GET", "https://project.supabase.co/auth/v1/user")
    assert http.call_args.kwargs["headers"] == {"apikey": NEW_KEY, "Authorization": "Bearer user-token"}


@pytest.mark.parametrize("key,bearer", [(NEW_KEY, None), (LEGACY_KEY, f"Bearer {LEGACY_KEY}")])
def test_admin_calls_use_the_right_headers(http, monkeypatch, key: str, bearer: Optional[str]) -> None:
    monkeypatch.setattr(settings, "supabase_service_key", key)
    assert SupabaseClient.create_user("a@example.com", "pw")["id"] == "u1"
    headers = http.call_args.kwargs["headers"]
    assert headers["apikey"] == key
    assert headers.get("Authorization") == bearer


def test_refusals_and_outages_never_authenticate(http, monkeypatch) -> None:
    http.return_value = MagicMock(ok=False, status_code=403, text="bad_jwt")
    assert SupabaseClient.verify_session("user-token") is None
    assert SupabaseClient.create_user("a@example.com", "pw") is None
    assert SupabaseClient.delete_user("u1") is False
    http.side_effect = requests.ConnectionError()
    assert SupabaseClient.verify_session("user-token") is None
    monkeypatch.setattr(settings, "supabase_service_key", None)
    assert SupabaseClient.verify_session("user-token") is None
