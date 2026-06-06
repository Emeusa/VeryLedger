import hashlib
import time
from dataclasses import dataclass

import httpx

from app.config import settings

SUPABASE_USER_TIMEOUT_SECONDS = 5.0
TOKEN_CACHE_TTL_SECONDS = 300


class InvalidTokenError(ValueError):
    """Raised when the supplied bearer token is missing, invalid, or expired."""


class AuthServiceUnavailableError(RuntimeError):
    """Raised when Supabase Auth cannot be reached reliably."""


@dataclass
class _CachedUser:
    expires_at: float
    user: dict


_token_cache: dict[str, _CachedUser] = {}


def _is_placeholder(value: str) -> bool:
    return value.startswith("your-") or "your-" in value


def _cache_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def verify_supabase_token(token: str) -> dict:
    """
    Verify a Supabase access token using Supabase Auth.

    Token values are never logged or returned. The caller receives a normalized
    user payload with the fields the API depends on.
    """
    if not token:
        raise InvalidTokenError("missing token")

    if _is_placeholder(settings.supabase_url) or _is_placeholder(
        settings.supabase_anon_key
    ):
        raise AuthServiceUnavailableError("supabase auth is not configured")

    now = time.monotonic()
    key = _cache_key(token)
    cached = _token_cache.get(key)
    if cached and cached.expires_at > now:
        return cached.user.copy()

    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": settings.supabase_anon_key,
    }

    try:
        async with httpx.AsyncClient(timeout=SUPABASE_USER_TIMEOUT_SECONDS) as client:
            response = await client.get(url, headers=headers)
    except (httpx.TimeoutException, httpx.NetworkError) as exc:
        raise AuthServiceUnavailableError("supabase auth is unavailable") from exc

    if response.status_code == 401:
        _token_cache.pop(key, None)
        raise InvalidTokenError("invalid token")
    if response.status_code >= 400:
        raise AuthServiceUnavailableError("token verification failed")

    payload = response.json()
    user_id = payload.get("id") or payload.get("sub")
    if not user_id:
        raise InvalidTokenError("token payload missing subject")

    user = {
        "sub": user_id,
        "email": payload.get("email"),
        "role": payload.get("role") or "authenticated",
        "raw_user_meta_data": payload.get("user_metadata")
        or payload.get("raw_user_meta_data")
        or {},
    }
    _token_cache[key] = _CachedUser(
        expires_at=now + TOKEN_CACHE_TTL_SECONDS,
        user=user.copy(),
    )
    return user
