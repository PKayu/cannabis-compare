"""
Supabase Auth operations for the backend.

Calls the Auth REST API directly: supabase-py 2.0.0 rejects Supabase's current
sb_secret_ keys, and the legacy JWT keys it needs are retired in early 2027.
"""
import logging
from typing import Optional

import requests

from config import settings

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 10


class SupabaseClient:
    """Supabase Auth calls, made with the project's secret key"""

    @staticmethod
    def _request(
        method: str,
        path: str,
        user_token: Optional[str] = None,
        body: Optional[dict] = None,
    ) -> requests.Response:
        """
        Call the Supabase Auth API

        Args:
            method: HTTP method
            path: Path below /auth/v1
            user_token: Session token, when acting as that user
            body: JSON request body

        Returns:
            The HTTP response, whatever its status

        Raises:
            ValueError: If Supabase credentials are not configured
            requests.RequestException: If Supabase cannot be reached
        """
        key = settings.supabase_service_key
        if not settings.supabase_url or not key:
            raise ValueError(
                "Supabase credentials not configured. "
                "Set SUPABASE_URL and SUPABASE_SERVICE_KEY environment variables."
            )
        headers = {"apikey": key}
        if user_token:
            headers["Authorization"] = f"Bearer {user_token}"
        elif not key.startswith("sb_"):
            # Only legacy keys are JWTs; Supabase refuses sb_ keys as bearer tokens
            headers["Authorization"] = f"Bearer {key}"
        return requests.request(
            method,
            f"{settings.supabase_url.rstrip('/')}/auth/v1{path}",
            headers=headers,
            json=body,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )

    @staticmethod
    def verify_session(access_token: str) -> Optional[dict]:
        """
        Verify a Supabase session token and get user info

        Args:
            access_token: The Supabase session token

        Returns:
            User dict if valid, None if invalid
        """
        try:
            response = SupabaseClient._request("GET", "/user", user_token=access_token)
        except ValueError as e:
            logger.error(f"[SupabaseClient] Configuration error: {e}")
            return None
        except requests.RequestException as e:
            logger.error(f"[SupabaseClient] Could not reach Supabase: {type(e).__name__}")
            return None
        if response.ok:
            return response.json()
        # Includes Supabase's reason, which tells an expired session from a bad API key
        logger.warning(
            f"[SupabaseClient] Token verification failed: {response.status_code} {response.text[:200]}"
        )
        return None

    @staticmethod
    def create_user(email: str, password: str) -> Optional[dict]:
        """
        Create a new user in Supabase Auth

        Args:
            email: The user's email
            password: The user's password

        Returns:
            User dict if successful, None otherwise
        """
        try:
            response = SupabaseClient._request(
                "POST",
                "/admin/users",
                # Auto-confirm for MVP
                body={"email": email, "password": password, "email_confirm": True},
            )
        except (ValueError, requests.RequestException) as e:
            logger.error(f"[SupabaseClient] User creation failed: {type(e).__name__}")
            return None
        return response.json() if response.ok else None

    @staticmethod
    def delete_user(user_id: str) -> bool:
        """
        Delete a user from Supabase Auth

        Args:
            user_id: The Supabase user ID

        Returns:
            True if successful, False otherwise
        """
        try:
            return SupabaseClient._request("DELETE", f"/admin/users/{user_id}").ok
        except (ValueError, requests.RequestException):
            return False
