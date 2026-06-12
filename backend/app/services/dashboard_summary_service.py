from datetime import datetime, timezone

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.statement import JobStatus, StatementJob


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
        select(StatementJob.latest_net_position)
        .where(
            StatementJob.user_id == user_id,
            StatementJob.status == JobStatus.COMPLETED,
            StatementJob.latest_net_position.isnot(None),
        )
        .order_by(desc(StatementJob.completed_at), desc(StatementJob.created_at))
        .limit(1)
    )
    value = result.scalar_one_or_none()
    return float(value or 0)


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
