import io
import json
import uuid

import redis.asyncio as aioredis
import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user_with_plan, get_db, get_redis
from app.models.statement import JobStatus, PlanName, StatementJob
from app.services.export_service import _build_filename, generate_export
from app.services.plan_limits import (
    EXPORT_FORMAT_CATALOG,
    PLAN_LIMITS,
    get_export_catalog_for_plan,
)
from app.services.storage_service import download_file

router = APIRouter(prefix="/statements", tags=["Exports"])
logger = structlog.get_logger()


def _parse_job_id(job_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_JOB_ID", "message": "Job ID must be a valid UUID"},
        )


def _current_plan(current_user: dict) -> PlanName:
    try:
        return PlanName(getattr(current_user["profile"], "plan", None) or PlanName.FREE.value)
    except ValueError:
        return PlanName.FREE


@router.get("/jobs/{job_id}/exports/catalog")
async def get_export_catalog(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    '''
    Return the full export format catalog for this user's plan.
    Includes availability flags per format.
    '''
    job_uuid = _parse_job_id(job_id)
    user_plan = _current_plan(current_user)

    result = await db.execute(
        select(StatementJob).where(
            StatementJob.id == job_uuid,
            StatementJob.user_id == current_user["sub"],
            StatementJob.status == JobStatus.COMPLETED,
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND"},
        )

    return {
        "job_id": job_id,
        "groups": get_export_catalog_for_plan(user_plan),
    }


@router.get("/jobs/{job_id}/exports/{format_key}")
async def download_export(
    job_id: str,
    format_key: str,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: dict = Depends(get_current_user_with_plan),
):
    '''
    Generate and stream an export in the requested format.
    PDF is handled by the existing report download endpoint.
    '''
    job_uuid = _parse_job_id(job_id)
    user_id = current_user["sub"]
    user_plan = _current_plan(current_user)
    plan_limits = PLAN_LIMITS[user_plan]

    if format_key not in EXPORT_FORMAT_CATALOG:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_FORMAT",
                "message": f"Unknown export format: {format_key}",
            },
        )

    if format_key == "pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "PDF_EXPORT_USES_EXISTING_ENDPOINT",
                "message": (
                    "PDF reports are served by the existing "
                    f"/statements/jobs/{job_id}/download/pdf endpoint."
                ),
            },
        )

    if format_key not in plan_limits.export_formats:
        format_meta = EXPORT_FORMAT_CATALOG[format_key]
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORMAT_NOT_ON_PLAN",
                "message": (
                    f'{format_meta["label"]} export is not available on your '
                    "current plan. Upgrade to access this format."
                ),
                "format": format_key,
                "upgrade_url": "/pricing",
            },
        )

    result = await db.execute(
        select(StatementJob).where(
            StatementJob.id == job_uuid,
            StatementJob.user_id == user_id,
        )
    )
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND"},
        )

    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "JOB_NOT_COMPLETE"},
        )

    if not job.json_report_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REPORT_NOT_FOUND"},
        )

    cache_key = f"full_report:{job_id}"
    cached = await redis.get(cache_key)
    if cached:
        report = json.loads(cached)
    else:
        report_bytes = await download_file(job.json_report_key)
        if not report_bytes:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "REPORT_EXPIRED"},
            )
        report = json.loads(report_bytes.decode("utf-8"))
        await redis.setex(cache_key, 3600, json.dumps(report, default=str))

    try:
        logger.info("export_generating", job_id=job_id, format=format_key)
        export_bytes = generate_export(report, format_key)
    except Exception as exc:
        logger.error(
            "export_failed",
            job_id=job_id,
            format=format_key,
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "EXPORT_FAILED",
                "message": "Export generation failed. Please try again.",
            },
        )

    metadata = report.get("metadata", {})
    format_meta = EXPORT_FORMAT_CATALOG[format_key]
    filename = _build_filename(metadata, format_key, format_meta["extension"])

    logger.info(
        "export_generated",
        job_id=job_id,
        format=format_key,
        size=len(export_bytes),
        filename=filename,
    )

    return StreamingResponse(
        io.BytesIO(export_bytes),
        media_type=format_meta["mime_type"],
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(export_bytes)),
        },
    )
