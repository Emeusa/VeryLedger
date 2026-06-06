import csv
import io
from datetime import datetime, timezone
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user_with_plan, get_db
from app.models.statement import PlanName, UnresolvedTransaction
from app.services.plan_limits import PLAN_LIMITS
from app.services.queue_sync_service import get_queue_count

router = APIRouter(prefix="/review-queue", tags=["Review Queue"])
logger = structlog.get_logger()


def _require_review_queue(current_user: dict) -> None:
    """Raises 403 if the user does not have review queue access."""
    profile = current_user.get("profile")
    raw_plan = getattr(profile, "plan", None) or PlanName.FREE.value

    try:
        plan = PlanName(raw_plan)
    except ValueError:
        plan = PlanName.FREE

    limits = PLAN_LIMITS[plan]
    if limits.review_queue:
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "FEATURE_NOT_ON_PLAN",
            "message": "The Review Queue is available on the Practice plan only.",
            "upgrade_url": "/pricing",
        },
    )


@router.get("")
async def get_review_queue(
    client_account_id: Optional[str] = Query(None),
    sort_by: str = Query("amount_desc"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """
    Returns unresolved transactions across client accounts, grouped by client.
    """
    _require_review_queue(current_user)
    user_id = current_user["sub"]

    if sort_by not in {"amount_desc", "date_asc", "date_desc"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_SORT",
                "message": "sort_by must be amount_desc, date_asc, or date_desc",
            },
        )

    query = select(UnresolvedTransaction).where(
        and_(
            UnresolvedTransaction.user_id == user_id,
            UnresolvedTransaction.is_resolved == False,
        )
    )
    count_query = select(func.count(UnresolvedTransaction.id)).where(
        UnresolvedTransaction.user_id == user_id,
        UnresolvedTransaction.is_resolved == False,
    )

    if client_account_id:
        if client_account_id == "unassigned":
            query = query.where(UnresolvedTransaction.client_account_id == None)
            count_query = count_query.where(
                UnresolvedTransaction.client_account_id == None
            )
        else:
            query = query.where(
                UnresolvedTransaction.client_account_id == client_account_id
            )
            count_query = count_query.where(
                UnresolvedTransaction.client_account_id == client_account_id
            )

    if sort_by == "amount_desc":
        query = query.order_by(
            UnresolvedTransaction.client_account_name.asc().nullslast(),
            UnresolvedTransaction.amount.desc(),
        )
    elif sort_by == "date_asc":
        query = query.order_by(
            UnresolvedTransaction.client_account_name.asc().nullslast(),
            UnresolvedTransaction.trans_date.asc(),
        )
    else:
        query = query.order_by(
            UnresolvedTransaction.client_account_name.asc().nullslast(),
            UnresolvedTransaction.trans_date.desc(),
        )

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    result = await db.execute(query.limit(limit).offset(offset))
    items = result.scalars().all()

    groups = {}
    for item in items:
        group_key = (
            str(item.client_account_id)
            if item.client_account_id else "unassigned"
        )
        if group_key not in groups:
            groups[group_key] = {
                "client_account_id": group_key,
                "client_account_name": item.client_account_name or "Unassigned",
                "client_account_colour": item.client_account_colour or "#64748b",
                "items": [],
                "count": 0,
                "total_amount": 0.0,
            }
        groups[group_key]["items"].append(_format_item(item))
        groups[group_key]["count"] += 1
        groups[group_key]["total_amount"] += item.amount or 0.0

    client_counts = await _get_client_counts(user_id, db)

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "groups": list(groups.values()),
        "client_counts": client_counts,
        "sort_by": sort_by,
    }


@router.get("/count")
async def get_queue_count_endpoint(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Returns the active unresolved review queue count."""
    _require_review_queue(current_user)
    user_id = current_user["sub"]
    count = await get_queue_count(user_id, db)
    return {"count": count}


@router.get("/export")
async def export_queue_csv(
    client_account_id: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Exports the active unresolved review queue as CSV."""
    _require_review_queue(current_user)
    user_id = current_user["sub"]

    query = select(UnresolvedTransaction).where(
        UnresolvedTransaction.user_id == user_id,
        UnresolvedTransaction.is_resolved == False,
    )

    if client_account_id and client_account_id != "all":
        if client_account_id == "unassigned":
            query = query.where(UnresolvedTransaction.client_account_id == None)
        else:
            query = query.where(
                UnresolvedTransaction.client_account_id == client_account_id
            )

    query = query.order_by(
        UnresolvedTransaction.client_account_name.asc().nullslast(),
        UnresolvedTransaction.amount.desc(),
    )

    result = await db.execute(query)
    items = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Client",
        "Date",
        "Description",
        "Counterparty",
        "Debit",
        "Credit",
        "Direction",
        "Transaction Type",
        "Days Unresolved",
        "Review Note",
    ])

    now = datetime.now(timezone.utc)
    for item in items:
        days_old = (now - item.created_at).days if item.created_at else 0
        writer.writerow([
            item.client_account_name or "Unassigned",
            item.trans_date or "",
            item.description_raw or "",
            item.counterparty_name or "",
            f"{item.debit:,.2f}" if item.debit else "",
            f"{item.credit:,.2f}" if item.credit else "",
            item.direction or "",
            item.transaction_type or "",
            days_old,
            item.classification_note or "",
        ])

    output.seek(0)
    filename = f"review_queue_{datetime.now().strftime('%Y%m%d')}.csv"

    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


async def _get_client_counts(user_id: str, db: AsyncSession) -> list:
    """Returns unresolved count per client account for filters."""
    result = await db.execute(
        select(
            UnresolvedTransaction.client_account_id,
            UnresolvedTransaction.client_account_name,
            UnresolvedTransaction.client_account_colour,
            func.count(UnresolvedTransaction.id).label("count"),
        )
        .where(
            UnresolvedTransaction.user_id == user_id,
            UnresolvedTransaction.is_resolved == False,
        )
        .group_by(
            UnresolvedTransaction.client_account_id,
            UnresolvedTransaction.client_account_name,
            UnresolvedTransaction.client_account_colour,
        )
        .order_by(func.count(UnresolvedTransaction.id).desc())
    )
    rows = result.all()

    return [
        {
            "client_account_id": (
                str(row.client_account_id)
                if row.client_account_id else "unassigned"
            ),
            "client_account_name": row.client_account_name or "Unassigned",
            "client_account_colour": row.client_account_colour or "#64748b",
            "count": row.count,
        }
        for row in rows
    ]


def _format_item(item: UnresolvedTransaction) -> dict:
    now = datetime.now(timezone.utc)
    days_old = (now - item.created_at).days if item.created_at else 0
    age_status = (
        "critical" if days_old >= 30
        else "warning" if days_old >= 7
        else "normal"
    )

    return {
        "id": str(item.id),
        "transaction_id": item.transaction_id,
        "job_id": item.job_id,
        "client_account_id": (
            str(item.client_account_id) if item.client_account_id else None
        ),
        "trans_date": item.trans_date,
        "description_raw": item.description_raw,
        "counterparty_name": item.counterparty_name,
        "counterparty_bank": item.counterparty_bank,
        "direction": item.direction,
        "debit": item.debit,
        "credit": item.credit,
        "amount": item.amount,
        "transaction_type": item.transaction_type,
        "current_category": item.current_category,
        "classification_note": item.classification_note,
        "confidence": item.confidence,
        "is_large_amount": item.is_large_amount,
        "days_old": days_old,
        "age_status": age_status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }
