import pytest
from fastapi import HTTPException

import app.dependencies as dependencies
from app.dependencies import get_current_user, get_current_user_with_plan
from app.models.statement import UserProfile


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeDb:
    def __init__(self, profile=None):
        self.profile = profile
        self.added = []
        self.flushes = 0

    async def execute(self, query):
        return FakeResult(self.profile)

    def add(self, value):
        self.added.append(value)
        self.profile = value

    async def flush(self):
        self.flushes += 1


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


@pytest.mark.asyncio
async def test_practice_test_account_email_forces_profile_to_practice(monkeypatch):
    monkeypatch.setattr(
        dependencies.settings,
        "practice_test_account_emails",
        ["test@example.com"],
    )
    monkeypatch.setattr(dependencies.settings, "practice_test_account_user_ids", [])
    profile = UserProfile(user_id="user-1", plan="free")
    db = FakeDb(profile)

    user = await get_current_user_with_plan(
        current_user={"sub": "user-1", "email": " Test@Example.com "},
        db=db,
    )

    assert user["profile"] is profile
    assert profile.plan == "practice"
    assert db.flushes == 1


@pytest.mark.asyncio
async def test_practice_test_account_user_id_forces_new_profile_to_practice(monkeypatch):
    monkeypatch.setattr(dependencies.settings, "practice_test_account_emails", [])
    monkeypatch.setattr(
        dependencies.settings,
        "practice_test_account_user_ids",
        ["user-1"],
    )
    db = FakeDb()

    user = await get_current_user_with_plan(
        current_user={"sub": " USER-1 ", "email": "other@example.com"},
        db=db,
    )

    assert len(db.added) == 1
    assert user["profile"] is db.added[0]
    assert user["profile"].plan == "practice"
    assert db.flushes == 2


@pytest.mark.asyncio
async def test_non_test_account_keeps_stored_plan(monkeypatch):
    monkeypatch.setattr(
        dependencies.settings,
        "practice_test_account_emails",
        ["test@example.com"],
    )
    monkeypatch.setattr(
        dependencies.settings,
        "practice_test_account_user_ids",
        ["test-user-id"],
    )
    profile = UserProfile(user_id="user-1", plan="business")
    db = FakeDb(profile)

    user = await get_current_user_with_plan(
        current_user={"sub": "user-1", "email": "user@example.com"},
        db=db,
    )

    assert user["profile"] is profile
    assert profile.plan == "business"
    assert db.flushes == 0
