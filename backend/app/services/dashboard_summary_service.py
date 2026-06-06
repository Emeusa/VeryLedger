import json
from datetime import datetime, timezone

import structlog
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.statement import JobStatus, StatementJob
from app.services.storage_service import download_file

logger = structlog.get_logger()


def _current_month_bounds() -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


async def _latest_net_position(user_id: str, db: AsyncSession) -> float:
    result = await db.execute(
        select(StatementJob)
        .where(
            StatementJob.user_id == user_id,
            StatementJob.status == JobStatus.COMPLETED,
            StatementJob.json_report_key.isnot(None),
        )
        .order_by(desc(StatementJob.completed_at), desc(StatementJob.created_at))
        .limit(1)
    )
    job = result.scalar_one_or_none()
    if not job or not job.json_report_key:
        return 0.0

    try:
        report_bytes = await download_file(job.json_report_key)
        if not report_bytes:
            return 0.0

        report = json.loads(report_bytes.decode("utf-8"))
        return float(
            report.get("dashboard_summary", {})
            .get("headline", {})
            .get(
                "net_position",
                report.get("cash_flow_statement", {})
                .get("operating", {})
                .get("net_operating", 0),
            )
            or 0
        )
    except Exception as exc:
        logger.warning(
            "dashboard_latest_net_position_failed",
            user_id=user_id,
            job_id=str(job.id),
            error_type=type(exc).__name__,
        )
        return 0.0


async def get_dashboard_summary(user_id: str, db: AsyncSession) -> dict:
    month_start, next_month = _current_month_bounds()

    completed_result = await db.execute(
        select(func.count())
        .select_from(StatementJob)
        .where(
            StatementJob.user_id == user_id,
            StatementJob.status == JobStatus.COMPLETED,
        )
    )
    pending_result = await db.execute(
        select(func.coalesce(func.sum(StatementJob.requires_review_count), 0))
        .where(StatementJob.user_id == user_id)
    )
    uploaded_result = await db.execute(
        select(func.count())
        .select_from(StatementJob)
        .where(
            StatementJob.user_id == user_id,
            StatementJob.created_at >= month_start,
            StatementJob.created_at < next_month,
        )
    )

    return {
        "latestNetPosition": await _latest_net_position(user_id, db),
        "completedStatements": int(completed_result.scalar_one() or 0),
        "pendingReview": int(pending_result.scalar_one() or 0),
        "uploadedThisMonth": int(uploaded_result.scalar_one() or 0),
    }
