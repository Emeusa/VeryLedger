import pytest
from fastapi import HTTPException

from app.dependencies import get_current_user


@pytest.mark.asyncio
async def test_missing_auth_returns_missing_token():
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(None)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail["code"] == "MISSING_TOKEN"


@pytest.mark.asyncio
async def test_invalid_auth_returns_invalid_token(monkeypatch):
    import app.services.auth_service as auth_service

    async def fake_verify_supabase_token(token: str) -> dict:
        raise auth_service.InvalidTokenError("invalid token")

    monkeypatch.setattr(
        auth_service,
        "verify_supabase_token",
        fake_verify_supabase_token,
    )

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user("Bearer invalid-token")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_auth_service_unavailable_returns_503(monkeypatch):
    import app.services.auth_service as auth_service

    async def fake_verify_supabase_token(token: str) -> dict:
        raise auth_service.AuthServiceUnavailableError("supabase timeout")

    monkeypatch.setattr(
        auth_service,
        "verify_supabase_token",
        fake_verify_supabase_token,
    )

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user("Bearer valid-looking-token")

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail["code"] == "AUTH_SERVICE_UNAVAILABLE"
