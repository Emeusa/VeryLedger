import json
import uuid
from typing import Any

import redis as sync_redis
import redis.asyncio as aioredis
import structlog
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings
from app.models.statement import StatementJob
from app.services.storage_service import download_file, upload_file

logger = structlog.get_logger()
REPORT_CACHE_TTL_SECONDS = 3600


class ReportLoadError(Exception):
    def __init__(self, code: str, message: str, status_code: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def report_cache_key(job_id: str | uuid.UUID) -> str:
    return f"full_report:{job_id}"


def _json_for_cache(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, default=str)


def _decode_report(report_bytes: bytes) -> dict[str, Any]:
    try:
        report = json.loads(report_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReportLoadError(
            "REPORT_INVALID",
            "Stored JSON report could not be read",
            500,
        ) from exc

    if not isinstance(report, dict):
        raise ReportLoadError(
            "REPORT_INVALID",
            "Stored JSON report has an invalid shape",
            500,
        )
    return report


def _missing_report() -> ReportLoadError:
    return ReportLoadError(
        "REPORT_NOT_FOUND",
        "JSON report file not available",
        404,
    )


def _storage_unavailable(exc: Exception) -> ReportLoadError:
    logger.warning("report_storage_unavailable", error_type=type(exc).__name__)
    return ReportLoadError(
        "REPORT_STORAGE_UNAVAILABLE",
        "Report storage is temporarily unavailable. Please try again shortly.",
        503,
    )


async def cache_report(
    redis: aioredis.Redis,
    job_id: str | uuid.UUID,
    report: dict[str, Any],
) -> None:
    await redis.setex(
        report_cache_key(job_id),
        REPORT_CACHE_TTL_SECONDS,
        _json_for_cache(report),
    )


async def load_report(job: StatementJob, redis: aioredis.Redis) -> dict[str, Any]:
    if not job.json_report_key:
        raise _missing_report()

    cache_key = report_cache_key(job.id)
    cached = await redis.get(cache_key)
    if cached:
        cached_text = cached.decode("utf-8") if isinstance(cached, bytes) else cached
        return json.loads(cached_text)

    try:
        report_bytes = await download_file(job.json_report_key)
    except (BotoCoreError, ClientError) as exc:
        raise _storage_unavailable(exc) from exc

    if not report_bytes:
        raise _missing_report()

    report = _decode_report(report_bytes)
    await cache_report(redis, job.id, report)
    return report


async def save_report(
    job: StatementJob,
    report: dict[str, Any],
    redis: aioredis.Redis,
) -> None:
    if not job.json_report_key:
        raise _missing_report()

    report_bytes = _json_for_cache(report).encode("utf-8")
    try:
        await upload_file(
            file_bytes=report_bytes,
            storage_key=job.json_report_key,
            content_type="application/json",
        )
    except (BotoCoreError, ClientError) as exc:
        raise _storage_unavailable(exc) from exc

    await cache_report(redis, job.id, report)


def sync_cache_report(job_id: str | uuid.UUID, report: dict[str, Any]) -> None:
    try:
        client = sync_redis.Redis.from_url(settings.celery_broker_url)
        client.setex(
            report_cache_key(job_id),
            REPORT_CACHE_TTL_SECONDS,
            _json_for_cache(report),
        )
        client.close()
    except Exception as exc:
        logger.warning("report_cache_refresh_failed", error_type=type(exc).__name__)


def sync_decode_report(report_bytes: bytes) -> dict[str, Any]:
    return _decode_report(report_bytes)


def report_error_detail(exc: ReportLoadError) -> dict[str, str]:
    return {"code": exc.code, "message": exc.message}
