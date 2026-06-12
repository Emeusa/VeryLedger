"""Manual classification and edit engine for parsed report dictionaries."""

import re
from datetime import datetime, timezone
from typing import Optional

from classifier import CATEGORIES
from report_generator import build_cash_flow_statement, build_dashboard_summary

REVIEW_CATEGORIES = {"unresolved_needs_review", "review_transfer_in", "review_transfer_out"}


class ManualClassificationError(ValueError):
    """Domain error raised when a manual classification request is invalid."""

    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def clean_custom_category_label(label: object) -> Optional[str]:
    if not isinstance(label, str):
        return None

    cleaned = " ".join(label.strip().split())
    if not cleaned:
        return None
    if not re.search(r"[A-Za-z0-9]", cleaned):
        raise ManualClassificationError(
            "INVALID_CUSTOM_LABEL",
            "Custom label must contain readable text",
        )
    return cleaned[:80]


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


def is_review_eligible(transaction: dict) -> bool:
    return bool(transaction.get("requires_user_review")) or transaction.get("accounting_category") in REVIEW_CATEGORIES


def _valid_transactions(report: dict) -> list[dict]:
    return [
        transaction
        for transaction in report.get("transactions") or []
        if isinstance(transaction, dict)
    ]


def _target_transaction(transactions: list[dict], transaction_id: str) -> dict:
    target = next(
        (transaction for transaction in transactions if transaction.get("transaction_id") == transaction_id),
        None,
    )
    if target is None:
        raise ManualClassificationError(
            "TRANSACTION_NOT_FOUND",
            "Transaction not found in this report",
            status_code=404,
        )
    return target


def _validate_inputs(
    report: dict,
    transaction_id: str,
    accounting_category: str,
    scope: str,
) -> tuple[list[dict], dict]:
    if accounting_category not in CATEGORIES or accounting_category in REVIEW_CATEGORIES:
        raise ManualClassificationError(
            "INVALID_CATEGORY",
            "Select a valid final accounting category",
        )
    if scope not in {"single", "similar"}:
        raise ManualClassificationError(
            "INVALID_SCOPE",
            "Scope must be single or similar",
        )

    transactions = _valid_transactions(report)
    target = _target_transaction(transactions, transaction_id)

    if scope == "similar" and not is_review_eligible(target):
        raise ManualClassificationError(
            "TRANSACTION_NOT_REVIEWABLE",
            "Bulk classification can only start from a transaction that needs review",
        )

    return transactions, target


def _affected_transactions(transactions: list[dict], target: dict, scope: str) -> list[dict]:
    if scope == "single":
        return [target]

    match_key = _classification_match_key(target)
    if match_key is None:
        return [target]

    return [
        transaction
        for transaction in transactions
        if is_review_eligible(transaction) and _classification_match_key(transaction) == match_key
    ]


def _operation_type(target: dict, scope: str) -> str:
    if scope == "similar" or is_review_eligible(target):
        return "classify"
    return "edit"


def preview_manual_classification(
    report: dict,
    transaction_id: str,
    accounting_category: str,
    scope: str,
) -> dict:
    transactions, target = _validate_inputs(report, transaction_id, accounting_category, scope)
    affected = _affected_transactions(transactions, target, scope)

    return {
        "operation_type": _operation_type(target, scope),
        "affected_transaction_ids": [
            str(transaction.get("transaction_id"))
            for transaction in affected
            if transaction.get("transaction_id")
        ],
        "affected_count": len(affected),
    }


def _apply_category_to_transaction(
    transaction: dict,
    accounting_category: str,
    reviewed_at: str,
    custom_category_label: str | None = None,
    operation_type: str = "classify",
    bulk_classified: bool = False,
) -> None:
    category = CATEGORIES[accounting_category]
    display = custom_category_label or category.get("display")
    subgroup = custom_category_label or category.get("subgroup")
    audit_source = (
        "bulk_classification"
        if bulk_classified
        else "classification_edit" if operation_type == "edit" else "manual_classification"
    )
    audit_trail = list(transaction.get("audit_trail") or [])
    audit_trail.append({
        "at": reviewed_at,
        "source": audit_source,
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
        "classification_note": (
            "User-reviewed classification updated"
            if operation_type == "edit"
            else "User-reviewed classification applied"
        ),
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


def refresh_report_after_manual_classification(report: dict) -> None:
    from parser import _build_review_queue

    transactions = _valid_transactions(report)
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


def apply_manual_classification(
    report: dict,
    transaction_id: str,
    accounting_category: str,
    scope: str,
    custom_category_label: str | None = None,
    reviewed_at: str | None = None,
) -> dict:
    custom_category_label = clean_custom_category_label(custom_category_label)
    transactions, target = _validate_inputs(report, transaction_id, accounting_category, scope)
    affected = _affected_transactions(transactions, target, scope)
    operation_type = _operation_type(target, scope)

    reviewed_at = reviewed_at or datetime.now(timezone.utc).isoformat()
    for transaction in affected:
        _apply_category_to_transaction(
            transaction,
            accounting_category,
            reviewed_at,
            custom_category_label,
            operation_type=operation_type,
            bulk_classified=scope == "similar",
        )

    refresh_report_after_manual_classification(report)
    unresolved_count = report.get("cash_flow_statement", {}).get("unresolved", {}).get("count", 0)

    return {
        "operation_type": operation_type,
        "affected_transaction_ids": [
            str(transaction.get("transaction_id"))
            for transaction in affected
            if transaction.get("transaction_id")
        ],
        "affected_count": len(affected),
        "unresolved_count": unresolved_count,
        "category_display": custom_category_label or CATEGORIES[accounting_category].get("display"),
    }
