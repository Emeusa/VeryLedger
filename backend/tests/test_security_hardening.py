from starlette.requests import Request
import pytest


def _request(method: str, origin: str | None = None) -> Request:
    headers = []
    if origin:
        headers.append((b"origin", origin.encode("utf-8")))
    return Request(
        {
            "type": "http",
            "method": method,
            "path": "/api/v1/statements/upload",
            "headers": headers,
            "client": ("203.0.113.10", 12345),
            "scheme": "https",
            "server": ("api.example.com", 443),
        }
    )


def test_rate_limiter_uses_configured_storage():
    from app.config import settings
    from app.middleware.rate_limiter import limiter

    assert limiter._storage_uri == (settings.rate_limit_storage_url or settings.redis_url)


def test_security_log_sanitizes_sensitive_metadata(monkeypatch):
    from app.services import security_log_service

    captured = {}

    class FakeLogger:
        def info(self, event, **kwargs):
            captured["event"] = event
            captured.update(kwargs)

        def warning(self, *args, **kwargs):
            captured["warning"] = args

    monkeypatch.setattr(security_log_service, "logger", FakeLogger())

    security_log_service.log_security_event(
        _request("POST", "https://app.example.com"),
        action="login",
        result="failed",
        metadata={
            "password": "secret-password",
            "account_number": "1234567890",
            "safe": "value",
        },
    )

    assert captured["event"] == "security_event"
    assert captured["metadata"]["password"] == "[redacted]"
    assert captured["metadata"]["account_number"] == "[redacted]"
    assert captured["metadata"]["safe"] == "value"
    assert "ip_hash" in captured


async def _ok_response():
    from fastapi.responses import JSONResponse

    return JSONResponse({"ok": True})


@pytest.mark.asyncio
async def test_origin_guard_rejects_unknown_unsafe_origin():
    from app.main import reject_unknown_unsafe_origins

    response = await reject_unknown_unsafe_origins(
        _request("POST", "https://evil.example"),
        lambda request: _ok_response(),
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_origin_guard_allows_safe_methods_without_origin():
    from app.main import reject_unknown_unsafe_origins

    response = await reject_unknown_unsafe_origins(
        _request("GET"),
        lambda request: _ok_response(),
    )

    assert response.status_code == 200
