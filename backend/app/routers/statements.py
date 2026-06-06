import uuid
import json
import os
import re
import shutil
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Literal

import redis.asyncio as aioredis
import structlog
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_current_user_with_plan, get_db, get_redis
from app.middleware.rate_limiter import limiter
from app.models.statement import ClientAccount, JobStatus, PlanName, StatementJob, UserCustomCategoryLabel
from app.services.feature_flag_service import Features, require_feature
from app.services.plan_limits import (
    PLAN_LIMITS,
    check_upload_allowed,
    compute_page_equivalent,
    record_upload_usage,
)
from app.services.storage_service import (
    delete_file,
    download_file,
    generate_presigned_url,
    generate_storage_key,
    upload_file,
)
from app.tasks.parse_tasks import classify_report_transactions_task, parse_statement_task
from app.utils.file_validator import compute_file_hash, validate_upload

STATEMENT_PARSER_PATH = Path(__file__).resolve().parents[3] / "statement-parser"
if str(STATEMENT_PARSER_PATH) not in sys.path:
    sys.path.insert(0, str(STATEMENT_PARSER_PATH))

from classifier import CATEGORIES
from parser import _build_review_queue
from report_generator import build_cash_flow_statement, build_dashboard_summary, build_pdf_report

router = APIRouter(prefix="/statements", tags=["Statements"])
logger = structlog.get_logger()


class ClassificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transaction_id: str = Field(min_length=1, max_length=255)
    accounting_category: str = Field(min_length=1, max_length=100)
    scope: Literal["single", "similar"] = "single"
    custom_category_label: str | None = Field(default=None, max_length=80)


class CorrectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    counterparty_name: str = Field(min_length=1, max_length=255)
    accounting_category: str = Field(min_length=1, max_length=100)
    category_display: str = Field(min_length=1, max_length=120)

REVIEW_CATEGORIES = {"unresolved_needs_review", "review_transfer_in", "review_transfer_out"}


def _parse_job_id(job_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_JOB_ID", "message": "Job ID must be a valid UUID"},
        )


def _clean_report_name(report_name: object) -> str | None:
    if not isinstance(report_name, str):
        return None

    cleaned = " ".join(report_name.strip().split())
    return cleaned[:120] or None


def _compute_upload_page_equivalent(file_bytes: bytes, detected_mime: str) -> int:
    pdf_page_count = 0
    row_count = 0

    if detected_mime == "application/pdf":
        try:
            import pdfplumber

            with pdfplumber.open(BytesIO(file_bytes)) as pdf:
                pdf_page_count = len(pdf.pages)
        except Exception:
            pdf_page_count = 1
    elif "spreadsheet" in detected_mime:
        try:
            import openpyxl

            workbook = openpyxl.load_workbook(BytesIO(file_bytes), read_only=True)
            try:
                worksheet = workbook.active
                row_count = worksheet.max_row or 1
            finally:
                workbook.close()
        except Exception:
            row_count = 1

    return compute_page_equivalent(
        file_type="pdf_text" if detected_mime == "application/pdf" else "excel",
        pdf_page_count=pdf_page_count,
        row_count=row_count,
    )


def _clean_custom_category_label(label: object) -> str | None:
    if not isinstance(label, str):
        return None

    cleaned = " ".join(label.strip().split())
    if not cleaned:
        return None
    if not re.search(r"[A-Za-z0-9]", cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CUSTOM_LABEL", "message": "Custom label must contain readable text"},
        )
    return cleaned[:80]


def _normalize_custom_category_label(label: str) -> str:
    return " ".join(label.casefold().split())[:80]


def _normalize_category(value: object) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[_-]+", " ", str(value or "").strip().lower()))


def _slugify(value: object) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-")
    return (slug[:80] or "report")


def _custom_label_response(label: UserCustomCategoryLabel) -> dict:
    return {
        "id": str(label.id),
        "accounting_category": label.accounting_category,
        "label": label.label,
        "use_count": label.use_count,
        "created_at": label.created_at.isoformat() if label.created_at else None,
        "updated_at": label.updated_at.isoformat() if label.updated_at else None,
    }


async def _upsert_custom_category_label(
    db: AsyncSession,
    user_id: str,
    accounting_category: str,
    label: str,
) -> UserCustomCategoryLabel:
    normalized_label = _normalize_custom_category_label(label)
    result = await db.execute(
        select(UserCustomCategoryLabel).where(
            UserCustomCategoryLabel.user_id == user_id,
            UserCustomCategoryLabel.accounting_category == accounting_category,
            UserCustomCategoryLabel.normalized_label == normalized_label,
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        existing.label = label
        existing.use_count = int(existing.use_count or 0) + 1
        existing.updated_at = datetime.now(timezone.utc)
        return existing

    saved_label = UserCustomCategoryLabel(
        user_id=user_id,
        accounting_category=accounting_category,
        label=label,
        normalized_label=normalized_label,
        use_count=1,
    )
    db.add(saved_label)
    return saved_label


def _money(value: object) -> str:
    try:
        amount = float(value or 0)
    except (TypeError, ValueError):
        amount = 0.0
    return f"NGN {amount:,.2f}"


def _transaction_amount(transaction: dict, side: str) -> float:
    field = "credit" if side in {"income", "gambling_return"} else "debit"
    try:
        return round(float(transaction.get(field) or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def _matches_category(transaction: dict, side: str, category: str) -> bool:
    if side == "gambling_return":
        return transaction.get("accounting_category") == "income_gambling_return"
    if side == "gambling_stake":
        return transaction.get("accounting_category") == "expense_gambling_stake"

    if transaction.get("in_pnl") is not True or transaction.get("pnl_side") != side:
        return False

    target = _normalize_category(category)
    subgroup = _normalize_category(transaction.get("category_subgroup"))
    display = _normalize_category(transaction.get("category_display"))
    accounting = _normalize_category(transaction.get("accounting_category"))

    return subgroup == target or display == target or accounting.endswith(target)


def _category_monthly_rows(transactions: list[dict], side: str) -> list[dict]:
    by_month = defaultdict(lambda: {"month": "", "total": 0.0, "count": 0})

    for transaction in transactions:
        date = str(transaction.get("trans_date") or "")
        month = date[:7] if re.match(r"^\d{4}-\d{2}", date) else "Undated"
        row = by_month[month]
        row["month"] = month
        row["total"] += _transaction_amount(transaction, side)
        row["count"] += 1

    return [
        {"month": row["month"], "count": row["count"], "total": round(row["total"], 2)}
        for row in sorted(by_month.values(), key=lambda item: item["month"])
    ]


def _category_counterparty_rows(transactions: list[dict], side: str) -> list[dict]:
    by_name = defaultdict(lambda: {"name": "", "total": 0.0, "count": 0})

    for transaction in transactions:
        name = str(transaction.get("counterparty_name") or "").strip() or "Unspecified"
        row = by_name[name]
        row["name"] = name
        row["total"] += _transaction_amount(transaction, side)
        row["count"] += 1

    return [
        {"name": row["name"], "count": row["count"], "total": round(row["total"], 2)}
        for row in sorted(by_name.values(), key=lambda item: (-item["total"], -item["count"]))[:5]
    ]


def _category_transaction_rows(transactions: list[dict], side: str) -> list[dict]:
    return [
        {
            "date": transaction.get("trans_date") or "",
            "description": transaction.get("description_raw") or "",
            "counterparty": transaction.get("counterparty_name") or "Unspecified",
            "amount": _transaction_amount(transaction, side),
        }
        for transaction in transactions
    ]


def _build_category_report_data(report: dict, report_label: str, side: str, category: str) -> dict:
    cash_flow = report.get("cash_flow_statement") or {}
    operating = cash_flow.get("operating") or {}
    gambling = cash_flow.get("gambling") or {}
    transactions = [
        transaction
        for transaction in report.get("transactions") or []
        if isinstance(transaction, dict) and _matches_category(transaction, side, category)
    ]
    transactions.sort(key=lambda transaction: str(transaction.get("trans_date") or ""), reverse=True)

    if side == "gambling_return":
        side_total = float(gambling.get("total_returned") or 0)
    elif side == "gambling_stake":
        side_total = float(gambling.get("total_staked") or 0)
    else:
        side_total = float(operating.get("total_income" if side == "income" else "total_expenses") or 0)
    total = round(sum(_transaction_amount(transaction, side) for transaction in transactions), 2)
    count = len(transactions)
    average = round(total / count, 2) if count else 0.0
    share = round((total / side_total) * 100, 2) if side_total > 0 else 0.0

    return {
        "report": {
            "label": report_label,
            "account": cash_flow.get("account") or {},
            "period": cash_flow.get("period") or {},
        },
        "category": {"name": category, "side": side},
        "summary": {
            "total": total,
            "count": count,
            "average": average,
            "share_percent": share,
            "side_total": round(side_total, 2),
        },
        "monthly_trend": _category_monthly_rows(transactions, side),
        "top_counterparties": _category_counterparty_rows(transactions, side),
        "transactions": _category_transaction_rows(transactions, side),
    }


def _render_category_pdf(data: dict) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )

    base_styles = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("CategoryTitle", parent=base_styles["Title"], fontSize=15, leading=18),
        "subtitle": ParagraphStyle("CategorySubtitle", parent=base_styles["Normal"], fontSize=9, leading=12),
        "section": ParagraphStyle("CategorySection", parent=base_styles["Normal"], fontSize=10, leading=12, textColor=colors.white),
        "body": ParagraphStyle("CategoryBody", parent=base_styles["Normal"], fontSize=8, leading=10),
    }

    def safe(value: object, max_length: int | None = None) -> str:
        text = " ".join(str(value if value is not None else "").split())
        if max_length:
            text = text[:max_length]
        return escape(text)

    def section_title(title: str) -> Table:
        table = Table([[Paragraph(safe(title), styles["section"])]], colWidths=[260 * mm])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#334155")),
            ("BOX", (0, 0), (-1, -1), 0.25, colors.HexColor("#334155")),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return table

    def styled_table(rows: list[list[object]], widths: list[float]) -> Table:
        table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table_style = [
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#475569")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        for row_index in range(1, len(rows)):
            if row_index % 2 == 0:
                table_style.append(("BACKGROUND", (0, row_index), (-1, row_index), colors.HexColor("#F8FAFC")))
        table.setStyle(TableStyle(table_style))
        return table

    account = data["report"]["account"]
    period = data["report"]["period"]
    summary = data["summary"]
    category = data["category"]
    story = [
        Paragraph(f"{safe(data['report']['label'], 100)} - Category Deep Dive", styles["title"]),
        Paragraph(
            (
                f"{safe(account.get('platform'), 40)} account ending {safe(account.get('number'), 40)} | "
                f"{safe(period.get('label'), 80)} | {safe(category['side']).title()} / {safe(category['name'], 80)}"
            ),
            styles["subtitle"],
        ),
        Spacer(1, 8),
        section_title("Summary"),
        styled_table(
            [
                ["Metric", "Value"],
                ["Total", _money(summary["total"])],
                ["Transactions", summary["count"]],
                ["Average", _money(summary["average"])],
                ["Share", f"{summary['share_percent']}%"],
                ["Side total", _money(summary["side_total"])],
            ],
            [80 * mm, 80 * mm],
        ),
        Spacer(1, 8),
        section_title("Monthly Trend"),
    ]

    monthly_rows = [["Month", "Transactions", "Total"]]
    monthly_rows.extend([row["month"], row["count"], _money(row["total"])] for row in data["monthly_trend"])
    if len(monthly_rows) == 1:
        monthly_rows.append(["No monthly data", "", ""])
    story.append(styled_table(monthly_rows, [60 * mm, 45 * mm, 60 * mm]))
    story.extend([Spacer(1, 8), section_title("Top Counterparties")])

    counterparty_rows = [["Counterparty", "Transactions", "Total"]]
    counterparty_rows.extend([Paragraph(safe(row["name"], 70), styles["body"]), row["count"], _money(row["total"])] for row in data["top_counterparties"])
    if len(counterparty_rows) == 1:
        counterparty_rows.append(["No counterparties", "", ""])
    story.append(styled_table(counterparty_rows, [100 * mm, 45 * mm, 60 * mm]))
    story.extend([Spacer(1, 8), section_title("Transactions")])

    transaction_rows = [["Date", "Description", "Counterparty", "Amount"]]
    transaction_rows.extend(
        [
            safe(row["date"], 20),
            Paragraph(safe(row["description"], 95), styles["body"]),
            Paragraph(safe(row["counterparty"], 50), styles["body"]),
            _money(row["amount"]),
        ]
        for row in data["transactions"]
    )
    if len(transaction_rows) == 1:
        transaction_rows.append(["No matching transactions", "", "", ""])
    story.append(styled_table(transaction_rows, [30 * mm, 125 * mm, 65 * mm, 40 * mm]))

    doc.build(story)
    return buffer.getvalue()


def _normalize_identity(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _digits_only(value: object) -> str:
    return re.sub(r"\D+", "", str(value or ""))


def _classification_match_key(transaction: dict) -> tuple[str, str, str] | None:
    direction = str(transaction.get("direction") or "").strip().lower()
    if direction not in {"credit", "debit"}:
        return None

    account = _digits_only(transaction.get("counterparty_account"))
    if account:
        return ("account", account, direction)

    name = _normalize_identity(transaction.get("counterparty_name"))
    if not name:
        return None

    bank = _normalize_identity(transaction.get("counterparty_bank"))
    return ("name_bank", f"{name}|{bank}", direction)


def _is_review_eligible(transaction: dict) -> bool:
    return bool(transaction.get("requires_user_review")) or transaction.get("accounting_category") in REVIEW_CATEGORIES


def _apply_category_to_transaction(
    transaction: dict,
    accounting_category: str,
    reviewed_at: str,
    custom_category_label: str | None = None,
    bulk_classified: bool = False,
) -> None:
    category = CATEGORIES[accounting_category]
    display = custom_category_label or category.get("display")
    subgroup = custom_category_label or category.get("subgroup")
    audit_trail = list(transaction.get("audit_trail") or [])
    audit_trail.append({
        "at": reviewed_at,
        "source": "bulk_classification",
        "reviewed_category": accounting_category,
    })

    transaction.update({
        "accounting_category": accounting_category,
        "category_display": display,
        "category_group": category.get("group"),
        "category_subgroup": subgroup,
        "in_pnl": bool(category.get("in_pnl")),
        "pnl_side": category.get("pnl_side"),
        "enters_operating_cash_flow": bool(category.get("in_pnl")),
        "requires_user_review": False,
        "classification_note": "User-reviewed classification applied",
        "classification_source": "user_review",
        "classification_confidence": "reviewed",
        "review_status": "reviewed",
        "reviewed_category": accounting_category,
        "reviewed_at": reviewed_at,
        "user_classified": True,
        "bulk_classified": bulk_classified,
        "pre_classified_from_reference": False,
        "reference_job_id": None,
        "reference_period": None,
        "evidence_status": "reviewed",
        "audit_trail": audit_trail,
    })


def _refresh_report_after_classification(report: dict) -> None:
    transactions = [
        transaction
        for transaction in report.get("transactions") or []
        if isinstance(transaction, dict)
    ]
    metadata = report.get("metadata") or {}
    reconciliation = report.get("reconciliation") or {}

    cash_flow = build_cash_flow_statement(transactions, metadata, reconciliation)
    accounting_policy = report.get("accounting_policy")
    if accounting_policy:
        cash_flow["accounting_policy"] = accounting_policy
        material_threshold = accounting_policy.get("large_transfer_threshold")
        if material_threshold is not None:
            cash_flow["review_queue_summary"]["material_threshold"] = material_threshold

    report["cash_flow_statement"] = cash_flow
    report["dashboard_summary"] = build_dashboard_summary(cash_flow, transactions)
    report["review_queue"] = _build_review_queue(transactions)
    report["parsed_at"] = datetime.now(timezone.utc).isoformat()

    summary = dict(report.get("summary") or {})
    total = len(transactions)
    requires_review = sum(1 for transaction in transactions if transaction.get("requires_user_review"))
    reviewed = sum(1 for transaction in transactions if transaction.get("review_status") == "reviewed")
    summary.update({
        "total_transactions": total,
        "requires_review": requires_review,
        "accounting_review_pending": requires_review,
        "reviewed_transactions": reviewed,
    })
    report["summary"] = summary


def _classify_report_transactions(
    report: dict,
    transaction_id: str,
    accounting_category: str,
    scope: str,
    custom_category_label: str | None = None,
    reviewed_at: str | None = None,
) -> dict:
    custom_category_label = _clean_custom_category_label(custom_category_label)
    if accounting_category not in CATEGORIES or accounting_category in REVIEW_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CATEGORY", "message": "Select a valid final accounting category"},
        )
    if scope not in {"single", "similar"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_SCOPE", "message": "Scope must be single or similar"},
        )

    transactions = [
        transaction
        for transaction in report.get("transactions") or []
        if isinstance(transaction, dict)
    ]
    target = next(
        (transaction for transaction in transactions if transaction.get("transaction_id") == transaction_id),
        None,
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TRANSACTION_NOT_FOUND", "message": "Transaction not found in this report"},
        )
    if not _is_review_eligible(target):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TRANSACTION_NOT_REVIEWABLE", "message": "Transaction does not require review"},
        )

    affected = [target]
    match_key = _classification_match_key(target)
    if scope == "similar" and match_key is not None:
        affected = [
            transaction
            for transaction in transactions
            if _is_review_eligible(transaction) and _classification_match_key(transaction) == match_key
        ]

    reviewed_at = reviewed_at or datetime.now(timezone.utc).isoformat()
    for transaction in affected:
        _apply_category_to_transaction(
            transaction,
            accounting_category,
            reviewed_at,
            custom_category_label,
            bulk_classified=scope == "similar",
        )

    _refresh_report_after_classification(report)
    unresolved_count = report.get("cash_flow_statement", {}).get("unresolved", {}).get("count", 0)

    return {
        "affected_transaction_ids": [
            str(transaction.get("transaction_id"))
            for transaction in affected
            if transaction.get("transaction_id")
        ],
        "affected_count": len(affected),
        "unresolved_count": unresolved_count,
        "category_display": custom_category_label or CATEGORIES[accounting_category].get("display"),
    }


def _cash_flow_for_pdf(report_or_cash_flow: dict) -> dict:
    if "cash_flow_statement" in report_or_cash_flow:
        cash_flow = dict(report_or_cash_flow.get("cash_flow_statement") or {})
        dashboard_summary = report_or_cash_flow.get("dashboard_summary")
    else:
        cash_flow = dict(report_or_cash_flow or {})
        dashboard_summary = cash_flow.get("dashboard_summary")

    if dashboard_summary and not cash_flow.get("dashboard_summary"):
        cash_flow["dashboard_summary"] = dashboard_summary

    return cash_flow


def _render_full_report_pdf_bytes(report_or_cash_flow: dict) -> bytes:
    pdf_path = None
    output_dir = tempfile.mkdtemp(prefix="bstat-report-")
    try:
        pdf_path = os.path.join(output_dir, "report.pdf")
        cash_flow_statement = _cash_flow_for_pdf(report_or_cash_flow)
        build_pdf_report(cash_flow_statement, pdf_path, output_dir=output_dir)
        with open(pdf_path, "rb") as handle:
            return handle.read()
    finally:
        if os.path.isdir(output_dir):
            shutil.rmtree(output_dir)


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("5/minute")
async def upload_statement(
    request: Request,
    file: UploadFile = File(...),
    report_name: str | None = Form(None),
    client_account_id: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """
    Upload a bank statement for processing.

    Returns a job_id immediately.
    Processing happens in the background.
    Poll GET /statements/jobs/{job_id} for status.

    Accepts: PDF or Excel (.xlsx)
    Max size: 10MB
    """
    user_id = current_user["sub"]
    cleaned_report_name = _clean_report_name(report_name)
    requested_client_account_id = client_account_id.strip() if isinstance(client_account_id, str) else None
    client_account = None

    if requested_client_account_id:
        user_plan = current_user["profile"].plan
        await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)
        try:
            client_account_uuid = uuid.UUID(requested_client_account_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_CLIENT_ACCOUNT_ID",
                    "message": "Client account ID must be a valid UUID",
                },
            )

        account_result = await db.execute(
            select(ClientAccount).where(
                ClientAccount.id == client_account_uuid,
                ClientAccount.user_id == user_id,
                ClientAccount.is_archived == False,
            )
        )
        client_account = account_result.scalar_one_or_none()
        if not client_account:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "CLIENT_ACCOUNT_NOT_FOUND",
                    "message": "Client account not found",
                },
            )

    # Validate file (security checks - size, type, magic bytes)
    file_bytes, detected_mime, safe_filename = await validate_upload(file)

    pages_to_add = _compute_upload_page_equivalent(file_bytes, detected_mime)
    user_plan = PlanName(getattr(current_user["profile"], "plan", None) or PlanName.FREE.value)
    limit_check = await check_upload_allowed(user_id, user_plan, pages_to_add, db)

    if not limit_check["allowed"]:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": limit_check["reason"],
                "message": limit_check["message"],
                "uploads_used": limit_check["uploads_used"],
                "uploads_limit": limit_check["uploads_limit"],
                "pages_used": limit_check["pages_used"],
                "pages_limit": limit_check["pages_limit"],
                "reset_date": limit_check.get("reset_date"),
                "upgrade_url": "/pricing",
            },
        )

    # Check for duplicate upload (same file within 1 hour)
    file_hash = compute_file_hash(file_bytes)
    hash_key = f"upload_hash:{user_id}:{file_hash}"
    try:
        existing = await redis.get(hash_key)
    except Exception as e:
        logger.error("duplicate_check_failed", error_type=type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "QUEUE_UNAVAILABLE",
                "message": "Upload service is temporarily unavailable.",
            },
        )

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_UPLOAD",
                "message": "This exact file was uploaded recently",
                "job_id": existing.decode(),
            },
        )

    # Create job record
    job_uuid = uuid.uuid4()
    job_id = str(job_uuid)
    storage_key = generate_storage_key(user_id, safe_filename)

    job = StatementJob(
        id=job_uuid,
        user_id=user_id,
        status=JobStatus.PENDING,
        report_name=cleaned_report_name,
        original_filename=safe_filename,
        file_type=detected_mime,
        file_size_bytes=len(file_bytes),
        page_count=pages_to_add,
        storage_key=storage_key,
        client_account_id=client_account.id if client_account else None,
    )
    storage_uploaded = False
    hash_stored = False
    try:
        db.add(job)
        await db.flush()

        await upload_file(
            file_bytes=file_bytes,
            storage_key=storage_key,
            content_type=detected_mime,
            metadata={"user_id": user_id, "job_id": job_id},
        )
        storage_uploaded = True

        # Store hash before queueing so failures can still be cleaned up safely.
        await redis.setex(hash_key, 3600, job_id)
        hash_stored = True

        # Queue the parsing task
        parse_statement_task.apply_async(
            args=[job_id, user_id, storage_key, safe_filename],
            task_id=job_id,
        )

        # Increment user's monthly statement count after upload/enqueue succeeds
        profile = current_user.get("profile")
        if profile:
            profile.statements_this_month += 1
        if client_account:
            client_account.report_count = int(client_account.report_count or 0) + 1
            client_account.last_report_at = job.created_at or datetime.now(timezone.utc)

        await record_upload_usage(user_id, user_plan, pages_to_add, db)

        await db.commit()

    except Exception as e:
        # If upload or queueing fails, mark job as failed immediately
        await db.rollback()
        if storage_uploaded:
            await delete_file(storage_key)
        if hash_stored:
            try:
                await redis.delete(hash_key)
            except Exception as redis_exc:
                logger.warning(
                    "duplicate_hash_cleanup_failed",
                    error_type=type(redis_exc).__name__,
                )
        if storage_uploaded:
            job.status = JobStatus.FAILED
            job.error_message = "File upload failed. Please try again."
            db.add(job)
            await db.commit()
        logger.error(
            "statement_upload_failed",
            job_id=job_id,
            error_type=type(e).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "UPLOAD_FAILED",
                "message": "Could not store file. Try again.",
            },
        )

    logger.info(
        "statement_uploaded",
        job_id=job_id,
    )

    return {
        "job_id": job_id,
        "status": "pending",
        "report_name": cleaned_report_name,
        "client_account_id": requested_client_account_id if client_account else None,
        "message": "Statement uploaded successfully. Processing has started.",
        "poll_url": f"/api/v1/statements/jobs/{job_id}",
    }


@router.get("/jobs/{job_id}")
async def get_job_status(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Poll this endpoint to check processing status.
    When status is completed, results are included.
    """
    user_id = current_user["sub"]
    job_uuid = _parse_job_id(job_id)

    result = await db.execute(
        select(StatementJob).where(
            StatementJob.id == job_uuid,
            StatementJob.user_id == user_id,  # users can only see their own jobs
        )
    )
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": "Job not found"},
        )

    response = {
        "job_id": str(job.id),
        "status": job.status.value,
        "created_at": job.created_at.isoformat(),
        "report_name": job.report_name,
        "filename": job.original_filename,
        "platform": job.detected_platform,
    }

    if job.status == JobStatus.PROCESSING:
        response["started_at"] = job.started_at.isoformat() if job.started_at else None
        response["message"] = "Your statement is being processed..."

    elif job.status == JobStatus.COMPLETED:
        response["completed_at"] = job.completed_at.isoformat()
        response["summary"] = {
            "transaction_count": job.transaction_count,
            "classification_rate": job.classification_rate,
            "reconciliation_status": job.reconciliation_status,
            "requires_review": job.requires_review_count,
        }
        response["download_urls"] = {
            "pdf_available": job.pdf_report_key is not None,
            "json_available": job.json_report_key is not None,
        }

    elif job.status == JobStatus.FAILED:
        response["error"] = job.error_message
        response["can_retry"] = job.retry_count < 3

    return response


@router.get("/jobs/{job_id}/download/{format}")
async def download_report(
    job_id: str,
    format: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Get a temporary download URL for a completed report.
    Format: 'pdf' or 'json'
    URL expires in 5 minutes.
    """
    if format not in ("pdf", "json"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_FORMAT", "message": "Format must be pdf or json"},
        )

    user_id = current_user["sub"]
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
            detail={"code": "JOB_NOT_FOUND"},
        )

    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "JOB_NOT_COMPLETE", "message": "Report not ready yet"},
        )

    if format == "json":
        storage_key = job.json_report_key
        if not storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "REPORT_NOT_FOUND",
                    "message": "Report file not available",
                },
            )
    else:
        if not job.json_report_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "REPORT_NOT_FOUND",
                    "message": "JSON report file not available for PDF regeneration",
                },
            )

        report_bytes = await download_file(job.json_report_key)
        if not report_bytes:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "REPORT_NOT_FOUND",
                    "message": "JSON report file not available for PDF regeneration",
                },
            )

        try:
            report = json.loads(report_bytes.decode("utf-8"))
            pdf_bytes = _render_full_report_pdf_bytes(report)
        except Exception as exc:
            logger.error("pdf_regeneration_failed", job_id=job_id, error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "code": "PDF_REGENERATION_FAILED",
                    "message": "PDF report could not be regenerated. Please try again.",
                },
            ) from exc

        storage_key = job.pdf_report_key or f"reports/{user_id}/{job_id}/report.pdf"
        await upload_file(
            pdf_bytes,
            storage_key,
            "application/pdf",
            metadata={"job_id": job_id, "regenerated": "true"},
        )

        if job.pdf_report_key != storage_key:
            job.pdf_report_key = storage_key
            await db.commit()

    if not storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "REPORT_NOT_FOUND",
                "message": "Report file not available",
            },
        )

    # Generate presigned URL - never expose the storage key directly
    download_url = await generate_presigned_url(storage_key, expiry_seconds=300)

    return {
        "download_url": download_url,
        "expires_in_seconds": 300,
        "format": format,
        "filename": f"statement_report_{job_id[:8]}.{format}",
    }


@router.get("/jobs/{job_id}/category-report/pdf")
async def download_category_report_pdf(
    job_id: str,
    side: Literal["income", "expense", "gambling_return", "gambling_stake"] = Query(...),
    category: str = Query(..., min_length=1, max_length=120),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Generate a category-specific PDF report from the stored JSON report."""
    user_id = current_user["sub"]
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

    report_bytes = await download_file(job.json_report_key)
    if not report_bytes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REPORT_NOT_FOUND", "message": "JSON report file not available"},
        )

    try:
        report = json.loads(report_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "REPORT_INVALID", "message": "Stored JSON report could not be read"},
        )

    report_label = job.report_name or job.original_filename or f"statement-report-{job_id[:8]}"
    data = _build_category_report_data(report, report_label, side, category)
    pdf_bytes = _render_category_pdf(data)
    filename = f"{_slugify(report_label)}_{_slugify(category)}_category-deep-dive.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/custom-category-labels")
async def list_custom_category_labels(
    accounting_category: str | None = Query(None, max_length=100),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """List saved custom category labels for the current user."""
    user_id = current_user["sub"]
    query = select(UserCustomCategoryLabel).where(UserCustomCategoryLabel.user_id == user_id)

    if accounting_category:
        query = query.where(UserCustomCategoryLabel.accounting_category == accounting_category)

    result = await db.execute(
        query.order_by(
            desc(UserCustomCategoryLabel.use_count),
            desc(UserCustomCategoryLabel.updated_at),
        )
    )
    labels = result.scalars().all()

    return {"labels": [_custom_label_response(label) for label in labels]}


@router.post("/jobs/{job_id}/classifications", status_code=status.HTTP_202_ACCEPTED)
async def classify_report_transactions(
    job_id: str,
    payload: ClassificationRequest | dict,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Queue a user-reviewed category update for one or more matching report transactions."""
    user_id = current_user["sub"]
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

    if isinstance(payload, dict):
        payload = ClassificationRequest.model_validate(payload)

    transaction_id = payload.transaction_id.strip()
    accounting_category = payload.accounting_category.strip()
    scope = payload.scope.strip().lower()
    custom_category_label = _clean_custom_category_label(payload.custom_category_label)

    if not transaction_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MISSING_FIELD", "message": "transaction_id is required"},
        )
    if not accounting_category:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MISSING_FIELD", "message": "accounting_category is required"},
        )
    if accounting_category not in CATEGORIES or accounting_category in REVIEW_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CATEGORY", "message": "Select a valid final accounting category"},
        )
    if scope not in {"single", "similar"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_SCOPE", "message": "Scope must be single or similar"},
        )
    try:
        user_plan = PlanName(current_user.get("profile").plan or "free")
    except (AttributeError, ValueError):
        user_plan = PlanName.FREE
    if scope == "similar" and not PLAN_LIMITS[user_plan].bulk_classification:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FEATURE_NOT_ON_PLAN",
                "message": "Bulk classification is available on Business and Practice plans.",
                "feature": "bulk_classification",
                "upgrade_url": "/pricing",
            },
        )

    try:
        if custom_category_label:
            await _upsert_custom_category_label(
                db,
                user_id,
                accounting_category,
                custom_category_label,
            )
            await db.flush()
            await db.commit()

        task = classify_report_transactions_task.apply_async(
            args=[
                job_id,
                user_id,
                transaction_id,
                accounting_category,
                scope,
                custom_category_label,
            ],
        )
    except Exception as exc:
        await db.rollback()
        logger.error(
            "classification_queue_failed",
            job_id=job_id,
            error_type=type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "CLASSIFICATION_QUEUE_UNAVAILABLE",
                "message": "Could not queue classification. Try again.",
            },
        )

    return {
        "message": "Classification is being applied",
        "status": "queued",
        "task_id": task.id,
        "affected_transaction_ids": [transaction_id],
        "affected_count": 1,
        "unresolved_count": None,
        "category_display": custom_category_label or CATEGORIES[accounting_category].get("display"),
        "pdf_updated": False,
        "warning": "Classification is being applied. The report will refresh shortly.",
    }


@router.get("/jobs")
async def list_jobs(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    client_account_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """List all statement processing jobs for the current user."""
    user_id = current_user["sub"]

    query = select(StatementJob).where(StatementJob.user_id == user_id)
    if client_account_id is not None:
        try:
            client_account_uuid = uuid.UUID(client_account_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_CLIENT_ACCOUNT_ID",
                    "message": "Client account ID must be a valid UUID",
                },
            )
        query = query.where(StatementJob.client_account_id == client_account_uuid)

    result = await db.execute(
        query.order_by(desc(StatementJob.created_at)).limit(limit).offset(offset)
    )
    jobs = result.scalars().all()

    return {
        "jobs": [
            {
                "job_id": str(j.id),
                "status": j.status.value,
                "report_name": j.report_name,
                "filename": j.original_filename,
                "platform": j.detected_platform,
                "created_at": j.created_at.isoformat(),
                "transaction_count": j.transaction_count,
                "reconciliation_status": j.reconciliation_status,
                "client_account_id": str(j.client_account_id) if j.client_account_id else None,
            }
            for j in jobs
        ],
        "total": len(jobs),
        "limit": limit,
        "offset": offset,
        "client_account_id": client_account_id,
    }


@router.post("/jobs/{job_id}/correct")
async def submit_correction(
    job_id: str,
    correction: CorrectionRequest | dict,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Submit a user correction for an unclassified transaction.
    This trains the system for future statements.
    """
    from app.models.statement import UserCorrection

    job_uuid = _parse_job_id(job_id)
    user_id = current_user["sub"]

    job_result = await db.execute(
        select(StatementJob).where(
            StatementJob.id == job_uuid,
            StatementJob.user_id == user_id,
        )
    )
    if not job_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": "Job not found"},
        )

    if isinstance(correction, dict):
        correction = CorrectionRequest.model_validate(correction)

    # Check if correction already exists for this counterparty
    result = await db.execute(
        select(UserCorrection).where(
            UserCorrection.user_id == user_id,
            UserCorrection.counterparty_name == correction.counterparty_name,
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        existing.accounting_category = correction.accounting_category
        existing.category_display = correction.category_display
        existing.confirmed_count += 1
    else:
        new_correction = UserCorrection(
            user_id=user_id,
            counterparty_name=correction.counterparty_name,
            accounting_category=correction.accounting_category,
            category_display=correction.category_display,
        )
        db.add(new_correction)

    await db.commit()

    return {"message": "Correction saved. Future statements will use this classification."}
