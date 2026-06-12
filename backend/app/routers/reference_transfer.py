import json
import os
import sys
import uuid
import asyncio
from pathlib import Path
from typing import List

import redis.asyncio as aioredis
import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user_with_plan, get_db, get_redis
from app.models.statement import JobStatus, PlanName, ReferenceTransferLog, StatementJob
from app.routers.statements import _refresh_report_after_classification
from app.services.plan_limits import PLAN_LIMITS
from app.services.queue_sync_service import mark_resolved
from app.services.report_metrics_service import extract_latest_net_position
from app.services.report_cache_service import (
    ReportLoadError,
    load_report,
    report_error_detail,
    save_report,
)

STATEMENT_PARSER_PATH = Path(__file__).resolve().parents[3] / "statement-parser"
if str(STATEMENT_PARSER_PATH) not in sys.path:
    sys.path.insert(0, str(STATEMENT_PARSER_PATH))

router = APIRouter(prefix="/statements", tags=["Reference Transfer"])
logger = structlog.get_logger()

CACHE_PREFIX = "ref_transfer:"


class ApplyReferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference_job_id: str
    selected_transaction_ids: List[str] = Field(default_factory=list, max_length=500)
    # User explicitly confirmed after seeing the preview.
    user_confirmed: bool


@router.get("/jobs/{job_id}/reference-transfer/eligible")
async def find_eligible_references(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """
    Finds all previous completed statements from the same account that can be
    used as a reference for classification transfer.
    """
    _require_reference_transfer_plan(current_user)
    user_id = current_user["sub"]
    target_job = await _get_completed_job(job_id, user_id, db)

    existing_log = await db.execute(
        select(ReferenceTransferLog).where(
            ReferenceTransferLog.target_job_id == job_id,
            ReferenceTransferLog.user_id == user_id,
        )
    )
    existing = existing_log.scalar_one_or_none()

    if existing:
        return {
            "already_applied": True,
            "applied_reference": {
                "reference_job_id": existing.reference_job_id,
                "period_start": existing.reference_period_start,
                "period_end": existing.reference_period_end,
                "pre_classified_count": existing.pre_classified_count,
                "coverage_pct": existing.coverage_pct,
                "applied_at": existing.created_at.isoformat(),
            },
            "eligible_references": [],
        }

    target_report = await _load_report(target_job, redis)
    target_metadata = target_report.get("metadata", {})
    target_account = target_metadata.get("account_number", "")
    target_platform = target_metadata.get("platform", "")

    if not target_account or not target_platform:
        return {
            "already_applied": False,
            "eligible_references": [],
            "reason": "Could not determine account identity from statement",
        }

    all_jobs_result = await db.execute(
        select(StatementJob)
        .where(
            and_(
                StatementJob.user_id == user_id,
                StatementJob.status == JobStatus.COMPLETED,
                StatementJob.id != target_job.id,
            )
        )
        .order_by(StatementJob.completed_at.desc())
        .limit(20)
    )
    all_jobs = all_jobs_result.scalars().all()

    from reference_transfer_engine import check_staleness

    async def load_job_metadata(job: StatementJob) -> tuple[StatementJob, dict | None]:
        if not job.json_report_key:
            return job, None

        cache_key = f"{CACHE_PREFIX}job_meta:{job.id}"
        cached_meta = await redis.get(cache_key)

        if cached_meta:
            return job, json.loads(cached_meta)

        try:
            report = await asyncio.wait_for(_load_report(job, redis), timeout=3.0)
            job_meta = report.get("metadata", {})
            await redis.setex(cache_key, 3600, json.dumps(job_meta, default=str))
            return job, job_meta
        except Exception as exc:
            logger.warning(
                "reference_transfer_metadata_load_skipped",
                job_id=str(job.id),
                error_type=type(exc).__name__,
            )
            return job, None

    metadata_results = await asyncio.gather(
        *(load_job_metadata(job) for job in all_jobs),
        return_exceptions=False,
    )

    eligible = []
    for job, job_meta in metadata_results:
        if not job_meta:
            continue

        if (
            job_meta.get("account_number") != target_account
            or job_meta.get("platform") != target_platform
        ):
            continue

        period_end = job_meta.get("period_end", "")
        staleness = check_staleness(period_end)

        eligible.append(
            {
                "job_id": str(job.id),
                "period_start": job_meta.get("period_start"),
                "period_end": period_end,
                "transaction_count": job.transaction_count,
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
                "is_stale": staleness["is_stale"],
                "months_old": staleness["months_old"],
                "staleness_message": staleness.get("staleness_message"),
                "platform": target_platform,
                "account_number": target_account,
            }
        )

    return {
        "already_applied": False,
        "target_account": target_account,
        "target_platform": target_platform,
        "eligible_references": eligible,
        "has_eligible": len(eligible) > 0,
    }


@router.get("/jobs/{job_id}/reference-transfer/preview/{reference_job_id}")
async def get_transfer_preview(
    job_id: str,
    reference_job_id: str,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """
    Computes a preview of what will happen if the user applies classifications
    from reference_job_id to job_id. Does not change anything.
    """
    _require_reference_transfer_plan(current_user)
    user_id = current_user["sub"]

    if job_id == reference_job_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SAME_JOB",
                "message": "Reference and target cannot be the same statement",
            },
        )

    target_job = await _get_completed_job(job_id, user_id, db)
    reference_job = await _get_completed_job(reference_job_id, user_id, db)

    target_report = await _load_report(target_job, redis)
    reference_report = await _load_report(reference_job, redis)

    target_meta = target_report.get("metadata", {})
    ref_meta = reference_report.get("metadata", {})
    _validate_same_account(target_meta, ref_meta)

    from reference_transfer_engine import (
        check_staleness,
        compute_coverage_preview,
        extract_classification_mappings,
    )

    staleness = check_staleness(ref_meta.get("period_end", ""))
    mappings = extract_classification_mappings(reference_report.get("transactions", []))
    preview = compute_coverage_preview(target_report.get("transactions", []), mappings)

    if not preview["meets_threshold"]:
        return {
            "meets_threshold": False,
            "coverage_pct": preview["coverage_pct"],
            "message": (
                f'Only {preview["coverage_pct"]}% of transactions can be '
                "pre-classified from this reference. The minimum is 20%."
            ),
            "preview": preview,
            "staleness": staleness,
        }

    return {
        "meets_threshold": True,
        "reference_period": {
            "start": ref_meta.get("period_start"),
            "end": ref_meta.get("period_end"),
            "label": f"{ref_meta.get('period_start')} to {ref_meta.get('period_end')}",
        },
        "staleness": staleness,
        "preview": preview,
        "total_mappings": len(mappings),
    }


@router.post("/jobs/{job_id}/reference-transfer/apply")
async def apply_reference_transfer(
    job_id: str,
    body: ApplyReferenceRequest,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """
    Applies reference classifications to selected transactions after explicit
    user confirmation and records the operation in ReferenceTransferLog.
    """
    _require_reference_transfer_plan(current_user)
    user_id = current_user["sub"]

    if not body.user_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NOT_CONFIRMED", "message": "User confirmation is required"},
        )

    if not body.selected_transaction_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_TRANSACTIONS", "message": "No transactions selected"},
        )

    if job_id == body.reference_job_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SAME_JOB",
                "message": "Reference and target cannot be the same statement",
            },
        )

    target_job = await _get_completed_job(job_id, user_id, db)
    reference_job = await _get_completed_job(body.reference_job_id, user_id, db)

    existing = await db.execute(
        select(ReferenceTransferLog).where(
            ReferenceTransferLog.target_job_id == job_id,
            ReferenceTransferLog.user_id == user_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ALREADY_APPLIED",
                "message": "A reference transfer has already been applied to this statement",
            },
        )

    target_report = await _load_report(target_job, redis)
    reference_report = await _load_report(reference_job, redis)

    target_transactions = target_report.get("transactions", [])
    reference_transactions = reference_report.get("transactions", [])
    target_meta = target_report.get("metadata", {})
    ref_meta = reference_report.get("metadata", {})
    _validate_same_account(target_meta, ref_meta)

    valid_ids = {
        transaction.get("transaction_id")
        for transaction in target_transactions
        if transaction.get("transaction_id")
    }
    invalid = [
        transaction_id
        for transaction_id in body.selected_transaction_ids
        if transaction_id not in valid_ids
    ]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_IDS",
                "message": f"{len(invalid)} IDs do not belong to this statement",
            },
        )

    from reference_transfer_engine import (
        apply_reference_classifications,
        check_staleness,
        compute_coverage_preview,
        extract_classification_mappings,
    )

    mappings = extract_classification_mappings(reference_transactions)
    staleness = check_staleness(ref_meta.get("period_end", ""))
    preview = compute_coverage_preview(target_transactions, mappings)

    updated_transactions, audit = apply_reference_classifications(
        target_transactions,
        mappings,
        body.selected_transaction_ids,
        body.reference_job_id,
        ref_meta.get("period_start", ""),
        ref_meta.get("period_end", ""),
    )

    target_report["transactions"] = updated_transactions
    _refresh_report_after_classification(target_report)
    await _save_report(target_job, target_report, redis)
    await mark_resolved(
        list(audit.keys()),
        "reference_transfer",
        db,
        user_id=user_id,
        job_id=job_id,
    )
    target_job.requires_review_count = int(
        target_report.get("cash_flow_statement", {})
        .get("unresolved", {})
        .get("count", 0)
        or 0
    )
    target_job.latest_net_position = extract_latest_net_position(target_report)

    log_entry = ReferenceTransferLog(
        user_id=user_id,
        target_job_id=job_id,
        reference_job_id=body.reference_job_id,
        account_number=target_meta.get("account_number", ""),
        platform=target_meta.get("platform", ""),
        total_transactions=len(target_transactions),
        pre_classified_count=len(audit),
        coverage_pct=preview["coverage_pct"],
        applied_mappings=_filter_applied_mappings(
            mappings,
            target_transactions,
            set(audit.keys()),
        ),
        affected_transactions=audit,
        reference_period_start=ref_meta.get("period_start", ""),
        reference_period_end=ref_meta.get("period_end", ""),
        was_stale=staleness["is_stale"],
    )
    db.add(log_entry)
    await db.commit()

    logger.info(
        "reference_transfer_applied",
        job_id=job_id,
        reference_job_id=body.reference_job_id,
        count=len(audit),
    )

    return {
        "success": True,
        "pre_classified_count": len(audit),
        "coverage_pct": preview["coverage_pct"],
        "reference_period": f"{ref_meta.get('period_start')} to {ref_meta.get('period_end')}",
        "was_stale": staleness["is_stale"],
        "message": (
            f"{len(audit)} transactions pre-classified from your "
            f"{ref_meta.get('period_start')} to "
            f"{ref_meta.get('period_end')} statement."
        ),
    }


def _require_reference_transfer_plan(current_user: dict) -> None:
    profile = current_user.get("profile")
    raw_plan = getattr(profile, "plan", None) or PlanName.FREE.value

    try:
        user_plan = PlanName(raw_plan)
    except ValueError:
        user_plan = PlanName.FREE

    plan_limits = PLAN_LIMITS[user_plan]
    if plan_limits.reference_transfer:
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "FEATURE_NOT_ON_PLAN",
            "message": (
                "Statement-to-statement classification is available "
                "on the Practice plan only."
            ),
            "feature": "reference_transfer",
            "upgrade_url": "/pricing",
        },
    )


def _parse_job_id(job_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_JOB_ID", "message": "Job ID must be a valid UUID"},
        )


async def _get_completed_job(job_id: str, user_id: str, db: AsyncSession) -> StatementJob:
    job_uuid = _parse_job_id(job_id)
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
            detail={"code": "JOB_NOT_FOUND", "message": "Job not found"},
        )
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "JOB_NOT_COMPLETE", "message": "Report not ready yet"},
        )
    if not job.json_report_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REPORT_NOT_FOUND", "message": "JSON report file not available"},
        )
    return job


async def _load_report(job: StatementJob, redis: aioredis.Redis) -> dict:
    try:
        return await load_report(job, redis)
    except ReportLoadError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=report_error_detail(exc),
        ) from exc


async def _save_report(job: StatementJob, full_report: dict, redis: aioredis.Redis) -> None:
    try:
        await save_report(job, full_report, redis)
    except ReportLoadError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=report_error_detail(exc),
        ) from exc


def _validate_same_account(target_meta: dict, reference_meta: dict) -> None:
    if (
        target_meta.get("account_number") != reference_meta.get("account_number")
        or target_meta.get("platform") != reference_meta.get("platform")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "ACCOUNT_MISMATCH",
                "message": (
                    "Reference statement is from a different account. "
                    "Only statements from the same account can be used."
                ),
            },
        )


def _mapping_key(transaction: dict) -> str:
    counterparty = str(transaction.get("counterparty_name") or "").strip().upper()
    direction = transaction.get("direction") or ""
    transaction_type = transaction.get("transaction_type") or "unknown"
    return f"{direction}|{counterparty}|{transaction_type}"


def _filter_applied_mappings(
    mappings: dict,
    target_transactions: list[dict],
    affected_transaction_ids: set[str],
) -> dict:
    from reference_transfer_engine import find_reference_mapping

    applied = {}
    for transaction in target_transactions:
        if transaction.get("transaction_id") not in affected_transaction_ids:
            continue

        mapping = find_reference_mapping(transaction, mappings)
        if not mapping:
            continue

        key = mapping.get("mapping_key") or _mapping_key(transaction)
        applied[key] = mapping

    return applied
