import hashlib
from typing import Any

import structlog
from fastapi import Request

from app.config import settings

logger = structlog.get_logger()

SENSITIVE_KEYS = {
    "authorization",
    "password",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "service_key",
    "storage_secret_key",
    "paystack_secret_key",
    "supabase_service_key",
    "account_number",
    "account_name",
    "statement",
    "file_bytes",
}


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return (
        request.headers.get("cf-connecting-ip")
        or request.headers.get("x-real-ip")
        or (request.client.host if request.client else "unknown")
    )


def _hash_ip(ip: str) -> str:
    salt = settings.security_log_salt or settings.secret_key
    return hashlib.sha256(f"{salt}:{ip}".encode("utf-8")).hexdigest()


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[redacted]" if key.lower() in SENSITIVE_KEYS else _sanitize(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_sanitize(item) for item in value[:20]]
    if isinstance(value, str) and len(value) > 300:
        return value[:300] + "..."
    return value


def log_security_event(
    request: Request,
    action: str,
    result: str,
    user_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    try:
        logger.info(
            "security_event",
            request_id=getattr(request.state, "request_id", None),
            route=request.url.path,
            action=action,
            result=result,
            user_id=user_id,
            ip_hash=_hash_ip(_client_ip(request)),
            user_agent=request.headers.get("user-agent", "")[:300],
            metadata=_sanitize(metadata or {}),
        )
    except Exception:
        logger.warning("security_event_log_failed", action=action, result=result)

