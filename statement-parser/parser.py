"""Production statement parser pipeline."""

import os
import csv
import json
import logging
import subprocess
import sys
import re
import time
import uuid
import warnings
from datetime import datetime
from pathlib import Path

from platform_detector import detect_file_type, detect_platform
from excel_extractor import extract_from_excel
from pdf_extractor import extract_from_text_pdf, extract_from_image_pdf
from narration_parser import parse_narration
from reconciler import reconcile
from schema import build_transaction, build_metadata
from classifier import classify_transaction, LARGE_TRANSFER_THRESHOLD
from report_generator import (
    build_cash_flow_statement,
    build_dashboard_summary,
    build_pdf_report,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

MAX_STATEMENT_FILE_SIZE_BYTES = 50 * 1024 * 1024
MAX_PROFILE_FILE_SIZE_BYTES = 256 * 1024
MAX_REVIEW_CORRECTIONS_FILE_SIZE_BYTES = 2 * 1024 * 1024
MAX_REVIEW_CORRECTION_ROWS = 10000
MAX_PROFILE_MATERIALITY_THRESHOLD = 1_000_000_000.0
MAX_PARSE_SECONDS = 180.0
PDF_EXTRACTION_TIMEOUT_SECONDS = 120.0
ALLOWED_EVIDENCE_STATUSES = {"missing", "reviewed", "supported", "unsupported", "partial"}
RESERVED_WINDOWS_FILENAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def parse_statement(
    filepath,
    save_output=True,
    generate_pdf=True,
    accounting_profile_path=None,
    review_corrections_path=None,
    pdf_timeout_seconds=PDF_EXTRACTION_TIMEOUT_SECONDS,
):
    """Parse a statement file end-to-end and return normalized output."""
    path = Path(filepath)
    started_at = time.perf_counter()

    if not path.exists():
        raise FileNotFoundError(f"Statement file not found: {filepath}")
    if not path.is_file():
        raise ValueError(f"Statement path is not a file: {filepath}")
    if os.path.getsize(path) == 0:
        raise ValueError(f"Statement file is empty: {filepath}")
    if os.path.getsize(path) > MAX_STATEMENT_FILE_SIZE_BYTES:
        raise ValueError(
            f"Statement file is too large: {os.path.getsize(path):,} bytes "
            f"(limit {MAX_STATEMENT_FILE_SIZE_BYTES:,} bytes)"
        )

    logger.info("Starting parse: %s", path.name)

    file_type = detect_file_type(str(path))
    if file_type == "unknown":
        raise ValueError("Unsupported file type. Accepted formats: .xlsx, .pdf")

    platform = detect_platform(str(path), file_type)
    if platform == "unknown":
        logger.warning("Platform not detected — will attempt generic parsing")

    logger.info("Detected: %s | %s", platform, file_type)

    try:
        if file_type == "excel":
            raw_result = extract_from_excel(str(path), platform)
        elif file_type == "pdf_text":
            raw_result = _extract_pdf_with_timeout(
                str(path),
                file_type,
                platform,
                pdf_timeout_seconds,
            )
        elif file_type == "pdf_image":
            raw_result = _extract_pdf_with_timeout(
                str(path),
                file_type,
                platform,
                pdf_timeout_seconds,
            )
        else:
            raise ValueError("Unsupported file type. Accepted formats: .xlsx, .pdf")
    except Exception as exc:
        raise RuntimeError(
            f"{exc} Extraction failed — file may be corrupted or password protected"
        ) from exc
    _check_elapsed(started_at, "extraction")

    raw_metadata = dict(raw_result.get("metadata") or {})
    raw_transactions = list(raw_result.get("transactions") or [])
    logger.info("Extracted %s raw transactions", len(raw_transactions))

    raw_metadata.setdefault("platform", platform)
    raw_metadata.setdefault("file_type", file_type)
    raw_metadata.setdefault("source_filename", path.name)
    metadata = build_metadata(raw_metadata)
    accounting_profile = _load_accounting_profile(accounting_profile_path)
    review_corrections = _load_review_corrections(review_corrections_path)

    transactions = []
    for source_index, raw_transaction in enumerate(raw_transactions, start=1):
        transaction_source = dict(raw_transaction or {})
        transaction_source["source_platform"] = platform
        transaction_source["source_file_type"] = file_type
        transaction_source.setdefault("source_index", source_index)
        transaction_source.setdefault("extraction_method", file_type)
        transaction_source.setdefault(
            "transaction_id",
            _stable_transaction_id(path.name, source_index, transaction_source),
        )
        transaction_source.setdefault("source_confidence", transaction_source.get("confidence"))
        transactions.append(build_transaction(transaction_source))

    logger.info("Normalized %s transactions to universal schema", len(transactions))

    classified_count = 0
    unclassified_count = 0
    for transaction in transactions:
        parsed = parse_narration(
            transaction["description_raw"],
            transaction["direction"],
            platform,
        )
        _merge_narration_fields(transaction, parsed)

        if transaction["transaction_type"] == "unclassified":
            unclassified_count += 1
        else:
            classified_count += 1

    classification_rate = (
        round(classified_count / len(transactions) * 100, 1) if transactions else 0
    )
    logger.info(
        "Narration parsing complete — %s classified (%s%%), %s unclassified",
        classified_count,
        classification_rate,
        unclassified_count,
    )
    _check_elapsed(started_at, "narration parsing")

    reconciliation_metadata = _metadata_for_reconciliation(metadata, raw_metadata)
    reconciliation_transactions = _transactions_for_reconciliation(transactions)
    reconciliation_report = reconcile(
        reconciliation_metadata,
        reconciliation_transactions,
        platform=platform,
    )

    logger.info("Reconciliation status: %s", reconciliation_report["overall_status"])
    if reconciliation_report["overall_status"] == "FAIL":
        logger.error(
            "Reconciliation failed. Discrepancy: %s",
            reconciliation_report.get("closing_balance_difference"),
        )
    elif reconciliation_report["overall_status"] == "PASS_WITH_WARNINGS":
        logger.warning("%s", reconciliation_report.get("status_detail", ""))
    _check_elapsed(started_at, "reconciliation")

    reconciled_transactions = _transactions_after_reconciliation(
        transactions,
        reconciliation_report,
    )
    accounting_policy = _build_accounting_policy(
        metadata,
        raw_metadata,
        accounting_profile,
        accounting_profile_path,
    )

    classified_transactions = []
    review_count = 0

    for transaction in reconciled_transactions:
        accounting_transaction = _apply_accounting_registry(
            transaction,
            accounting_policy,
        )
        accounting_transaction = _apply_review_correction(
            accounting_transaction,
            review_corrections,
        )
        accounting_transaction["materiality_threshold"] = accounting_policy["large_transfer_threshold"]
        accounting_transaction["strict_transfer_review"] = accounting_policy["strict_transfer_review"]
        classified = classify_transaction(accounting_transaction)
        classified_transactions.append(classified)
        if classified.get("requires_user_review"):
            review_count += 1

    classification_error_count = sum(
        1
        for transaction in classified_transactions
        if transaction.get("review_reason") == "classification_error"
    )

    logger.info(
        "Classification complete — %s transactions require user review",
        review_count,
    )
    _check_elapsed(started_at, "classification")

    cash_flow = build_cash_flow_statement(
        classified_transactions,
        metadata,
        reconciliation_report,
    )
    cash_flow["accounting_policy"] = {
        "profile_version": accounting_policy.get("profile_version"),
        "strict_transfer_review": accounting_policy.get("strict_transfer_review"),
        "large_transfer_threshold": accounting_policy.get("large_transfer_threshold"),
    }
    cash_flow["review_queue_summary"]["material_threshold"] = accounting_policy["large_transfer_threshold"]
    dashboard = build_dashboard_summary(cash_flow, classified_transactions)
    review_queue = _build_review_queue(classified_transactions)

    account_num = metadata.get("account_number") or "unknown"
    period_start = metadata.get("period_start") or "unknown"
    period_end = metadata.get("period_end") or "unknown"
    pdf_filename = None
    if generate_pdf:
        pdf_filename = str(_output_path(f"{account_num}_{period_start}_{period_end}_report.pdf"))
        os.makedirs("output", exist_ok=True)
        build_pdf_report(cash_flow, pdf_filename)
        logger.info("PDF report saved: %s", pdf_filename)
    _check_elapsed(started_at, "report generation")

    classification_rate = (
        round(classified_count / len(classified_transactions) * 100, 1)
        if classified_transactions
        else 0
    )

    review_queue_path = None
    if save_output:
        review_queue_path = str(_save_review_queue(review_queue, metadata, path))

    parse_duration_seconds = round(time.perf_counter() - started_at, 3)
    extraction_warning_count = _extraction_warning_count(
        raw_result,
        reconciliation_report,
        classified_transactions,
    )
    processing_metrics = {
        "parse_duration_seconds": parse_duration_seconds,
        "classification_error_count": classification_error_count,
        "extraction_warning_count": extraction_warning_count,
    }

    output = {
        "parser_version": "1.0.0",
        "parsed_at": _utc_timestamp(),
        "parse_duration_seconds": parse_duration_seconds,
        "source_file": path.name,
        "metadata": metadata,
        "accounting_policy": accounting_policy,
        "accounting_profile_version": accounting_policy.get("profile_version"),
        "review_corrections_path": str(review_corrections_path) if review_corrections_path else None,
        "transactions": classified_transactions,
        "reconciliation": reconciliation_report,
        "cash_flow_statement": cash_flow,
        "dashboard_summary": dashboard,
        "review_queue": review_queue,
        "review_queue_path": review_queue_path,
        "pdf_report_path": pdf_filename,
        "processing_metrics": processing_metrics,
        "summary": {
            "total_transactions": len(classified_transactions),
            "classified": classified_count,
            "unclassified": unclassified_count,
            "classification_rate": classification_rate,
            "requires_review": review_count,
            "parse_duration_seconds": parse_duration_seconds,
            "classification_error_count": classification_error_count,
            "extraction_warning_count": extraction_warning_count,
            "accounting_review_pending": sum(1 for transaction in classified_transactions if transaction.get("review_status") == "pending"),
            "reviewed_transactions": sum(1 for transaction in classified_transactions if transaction.get("review_status") == "reviewed"),
            "ocr_transactions": sum(1 for transaction in classified_transactions if transaction.get("ocr_extracted")),
            "low_confidence": sum(1 for transaction in classified_transactions if transaction.get("confidence") == "low"),
        },
    }

    if save_output:
        output_path = _save_output(output, metadata, path)
        logger.info("Saved output: %s", output_path)

    _print_summary(output, platform, file_type)
    return output


def _merge_narration_fields(transaction, parsed):
    if not isinstance(parsed, dict):
        return

    mapped_fields = {
        "plan_name": "plan",
        "merchant_name": "merchant",
    }

    for key, value in parsed.items():
        if key == "raw_description":
            continue
        if key == "flag":
            flag = str(value or "").strip()
            if flag and flag not in transaction["flags"]:
                transaction["flags"].append(flag)
            continue

        target_key = mapped_fields.get(key, key)
        if target_key in transaction:
            transaction[target_key] = _clean_schema_value(value)

    if transaction["ocr_extracted"]:
        transaction["confidence"] = "low"
    elif transaction["amount_source"] == "parsed_columns" and transaction["transaction_type"] is not None:
        transaction["confidence"] = "high"
    else:
        transaction["confidence"] = transaction["confidence"] or "medium"

    if transaction["transaction_type"]:
        transaction["parser_rule"] = transaction["transaction_type"]


def _clean_schema_value(value):
    if isinstance(value, str):
        return value.strip() or None
    return value


def _metadata_for_reconciliation(metadata, raw_metadata):
    reconciliation_metadata = dict(metadata)

    if "opening_balance" not in raw_metadata:
        reconciliation_metadata.pop("opening_balance", None)
    if "closing_balance" not in raw_metadata:
        reconciliation_metadata.pop("closing_balance", None)

    return reconciliation_metadata


def _extract_pdf_with_timeout(filepath, file_type, platform, timeout_seconds=None):
    timeout_seconds = float(timeout_seconds or PDF_EXTRACTION_TIMEOUT_SECONDS)
    command = [
        sys.executable,
        "-c",
        _PDF_EXTRACTION_WORKER_CODE,
        file_type,
        filepath,
        platform,
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"PDF extraction timed out after {timeout_seconds:.0f}s; "
            "file may be too large or malformed"
        ) from exc

    if completed.returncode != 0:
        detail = _last_subprocess_error_line(completed.stderr)
        raise RuntimeError(f"PDF extraction worker failed: {detail}")

    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("PDF extraction worker returned invalid output") from exc


def _last_subprocess_error_line(stderr):
    lines = [line.strip() for line in str(stderr or "").splitlines() if line.strip()]
    if not lines:
        return "unknown error"
    return lines[-1][:300]


_PDF_EXTRACTION_WORKER_CODE = r"""
import json
import sys

from pdf_extractor import extract_from_image_pdf, extract_from_text_pdf

file_type, filepath, platform = sys.argv[1:4]
if file_type == "pdf_text":
    result = extract_from_text_pdf(filepath, platform)
elif file_type == "pdf_image":
    result = extract_from_image_pdf(filepath, platform)
else:
    raise ValueError("Unsupported PDF file type")
print(json.dumps(result, ensure_ascii=False))
"""


def _transactions_for_reconciliation(transactions):
    prepared_transactions = []

    for transaction in transactions:
        prepared = dict(transaction)
        prepared["description"] = transaction["description_raw"]
        prepared_transactions.append(prepared)

    return prepared_transactions


def _transactions_after_reconciliation(transactions, reconciliation_report):
    checked_transactions = reconciliation_report.get("transactions")
    if not isinstance(checked_transactions, list):
        return [dict(transaction) for transaction in transactions]

    checked_by_id = {
        transaction.get("transaction_id"): transaction
        for transaction in checked_transactions
        if transaction.get("transaction_id")
    }
    merged_transactions = []

    for index, transaction in enumerate(transactions):
        merged = dict(transaction)
        checked = checked_by_id.get(transaction.get("transaction_id"))
        if checked is None and index < len(checked_transactions):
            checked = checked_transactions[index]

        if isinstance(checked, dict):
            original_reversal = bool(merged.get("is_reversal"))
            checked_reversal = bool(checked.get("is_reversal"))
            merged["is_reversal"] = checked_reversal
            if (
                checked_reversal != original_reversal
                or bool(checked.get("requires_review"))
                or bool(checked.get("review_reason"))
            ):
                merged["reconciliation_adjustment"] = True

        merged_transactions.append(merged)

    return merged_transactions


def _load_accounting_profile(accounting_profile_path=None):
    if accounting_profile_path:
        profile_path = Path(accounting_profile_path)
    else:
        profile_path = Path(__file__).resolve().with_name("accounting_profile.json")

    if not profile_path.exists():
        if accounting_profile_path:
            raise FileNotFoundError(f"Accounting profile not found: {accounting_profile_path}")
        return {}
    if profile_path.stat().st_size > MAX_PROFILE_FILE_SIZE_BYTES:
        raise ValueError(
            f"Accounting profile is too large: {profile_path.stat().st_size:,} bytes "
            f"(limit {MAX_PROFILE_FILE_SIZE_BYTES:,} bytes)"
        )

    with profile_path.open("r", encoding="utf-8") as handle:
        profile = json.load(handle)

    if not isinstance(profile, dict):
        raise ValueError("Accounting profile must be a JSON object")
    _validate_accounting_profile(profile)

    profile["profile_path"] = str(profile_path)
    return profile


def _load_review_corrections(review_corrections_path=None):
    if not review_corrections_path:
        return {}

    corrections_path = Path(review_corrections_path)
    if not corrections_path.exists():
        raise FileNotFoundError(f"Review corrections file not found: {review_corrections_path}")
    if corrections_path.stat().st_size > MAX_REVIEW_CORRECTIONS_FILE_SIZE_BYTES:
        raise ValueError(
            f"Review corrections file is too large: {corrections_path.stat().st_size:,} bytes "
            f"(limit {MAX_REVIEW_CORRECTIONS_FILE_SIZE_BYTES:,} bytes)"
        )

    if corrections_path.suffix.lower() == ".json":
        with corrections_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, dict):
            rows = (
                payload.get("reviewed_transactions")
                or payload.get("corrections")
                or payload.get("review_queue")
                or []
            )
        else:
            rows = payload
    else:
        with corrections_path.open("r", newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))

    if not isinstance(rows, list):
        raise ValueError("Review corrections must be a list of rows")
    if len(rows) > MAX_REVIEW_CORRECTION_ROWS:
        raise ValueError(
            f"Review corrections has too many rows: {len(rows):,} "
            f"(limit {MAX_REVIEW_CORRECTION_ROWS:,})"
        )

    corrections = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        _validate_review_correction_row(row)
        transaction_id = str(row.get("transaction_id") or "").strip()
        if not transaction_id:
            continue
        corrections[transaction_id] = row

    return corrections


def _apply_review_correction(transaction, review_corrections):
    correction = review_corrections.get(transaction.get("transaction_id"))
    if not correction:
        return dict(transaction)

    reviewed = dict(transaction)
    reviewed_category = _clean_schema_value(correction.get("reviewed_category"))
    if reviewed_category:
        reviewed["reviewed_category"] = reviewed_category

    for field in ("review_note", "reviewed_by", "reviewed_at", "evidence_status"):
        value = _clean_schema_value(correction.get(field))
        if value is not None:
            reviewed[field] = value

    if reviewed.get("reviewed_category") and not reviewed.get("reviewed_at"):
        reviewed["reviewed_at"] = _utc_timestamp()
    if reviewed.get("reviewed_category") and not reviewed.get("evidence_status"):
        reviewed["evidence_status"] = "reviewed"

    supporting_refs = _list_from_correction(correction.get("supporting_document_refs"))
    if supporting_refs:
        reviewed["supporting_document_refs"] = supporting_refs

    audit_trail = list(reviewed.get("audit_trail") or [])
    audit_trail.append({
        "at": reviewed.get("reviewed_at"),
        "source": "review_correction_import",
        "reviewed_category": reviewed.get("reviewed_category"),
        "reviewed_by": reviewed.get("reviewed_by"),
    })
    reviewed["audit_trail"] = audit_trail
    return reviewed


def _validate_accounting_profile(profile):
    if "strict_transfer_review" in profile and not isinstance(profile["strict_transfer_review"], bool):
        raise ValueError("Accounting profile strict_transfer_review must be true or false")

    if "materiality_threshold" in profile:
        threshold = _float_or_default(profile.get("materiality_threshold"), -1.0)
        if threshold < 0 or threshold > MAX_PROFILE_MATERIALITY_THRESHOLD:
            raise ValueError(
                "Accounting profile materiality_threshold must be between 0 and "
                f"{MAX_PROFILE_MATERIALITY_THRESHOLD:,.2f}"
            )

    registry = profile.get("counterparty_registry")
    if registry is not None and not isinstance(registry, dict):
        raise ValueError("Accounting profile counterparty_registry must be an object")

    if isinstance(registry, dict):
        for key, value in registry.items():
            if key not in {
                "own_account_numbers",
                "own_names",
                "own_aliases",
                "known_customers",
                "known_vendors",
                "known_lenders",
                "known_savings_wallets",
            }:
                logger.warning("Ignoring unknown accounting profile registry key: %s", key)
                continue
            if value is not None and not isinstance(value, (list, tuple, set, str)):
                raise ValueError(f"Accounting profile registry field {key} must be a string or list")


def _validate_review_correction_row(row):
    from classifier import CATEGORIES

    reviewed_category = _clean_schema_value(row.get("reviewed_category"))
    if reviewed_category and reviewed_category not in CATEGORIES:
        raise ValueError(f"Unknown reviewed_category in corrections file: {reviewed_category}")

    evidence_status = _clean_schema_value(row.get("evidence_status"))
    if evidence_status and evidence_status not in ALLOWED_EVIDENCE_STATUSES:
        raise ValueError(f"Unknown evidence_status in corrections file: {evidence_status}")


def _stable_transaction_id(source_filename, source_index, transaction_source):
    seed = "|".join([
        str(source_filename or ""),
        str(source_index or ""),
        str(transaction_source.get("trans_date") or transaction_source.get("date") or ""),
        str(transaction_source.get("description_raw") or transaction_source.get("description") or ""),
        str(transaction_source.get("debit") or ""),
        str(transaction_source.get("credit") or ""),
        str(transaction_source.get("balance_after") or transaction_source.get("balance") or ""),
    ])
    return str(uuid.uuid5(uuid.NAMESPACE_URL, seed))


def _build_accounting_policy(metadata, raw_metadata, accounting_profile=None, accounting_profile_path=None):
    accounting_profile = accounting_profile if isinstance(accounting_profile, dict) else {}
    raw_registry = raw_metadata.get("counterparty_registry")
    raw_registry = raw_registry if isinstance(raw_registry, dict) else {}
    profile_registry = accounting_profile.get("counterparty_registry")
    profile_registry = profile_registry if isinstance(profile_registry, dict) else {}

    materiality_threshold = _float_or_default(
        accounting_profile.get("materiality_threshold"),
        LARGE_TRANSFER_THRESHOLD,
    )
    strict_transfer_review = accounting_profile.get("strict_transfer_review")
    if strict_transfer_review is None:
        strict_transfer_review = True

    registry = {
        "own_account_numbers": _unique_values(
            [metadata.get("account_number")]
            + _list_value(profile_registry.get("own_account_numbers"))
            + _list_value(raw_registry.get("own_account_numbers"))
        ),
        "own_names": _unique_values(
            [metadata.get("account_name")]
            + _list_value(profile_registry.get("own_names"))
            + _list_value(profile_registry.get("own_aliases"))
            + _list_value(raw_registry.get("own_names"))
            + _list_value(raw_registry.get("own_aliases"))
        ),
        "known_customers": _unique_values(
            _list_value(profile_registry.get("known_customers"))
            + _list_value(raw_registry.get("known_customers"))
        ),
        "known_vendors": _unique_values(
            _list_value(profile_registry.get("known_vendors"))
            + _list_value(raw_registry.get("known_vendors"))
        ),
        "known_lenders": _unique_values(
            _list_value(profile_registry.get("known_lenders"))
            + _list_value(raw_registry.get("known_lenders"))
        ),
        "known_savings_wallets": _unique_values(
            _list_value(profile_registry.get("known_savings_wallets"))
            + _list_value(raw_registry.get("known_savings_wallets"))
        ),
    }

    return {
        "profile_version": accounting_profile.get("profile_version") or "default",
        "profile_path": str(accounting_profile_path) if accounting_profile_path else accounting_profile.get("profile_path"),
        "basis": "Cash Basis",
        "strict_transfer_review": bool(strict_transfer_review),
        "large_transfer_threshold": materiality_threshold,
        "counterparty_registry": registry,
        "policy_note": (
            "Generic transfers require review before they are treated as "
            "operating receipts or operating payments."
        ),
    }


def _apply_accounting_registry(transaction, accounting_policy):
    enriched = dict(transaction)
    registry = accounting_policy.get("counterparty_registry") or {}
    flags = list(enriched.get("flags") or [])

    own_names = {
        _normalize_identity(name)
        for name in registry.get("own_names", [])
        if _normalize_identity(name)
    }
    own_accounts = {
        _digits_only(account)
        for account in registry.get("own_account_numbers", [])
        if _digits_only(account)
    }
    known_customers = {
        _normalize_identity(name)
        for name in registry.get("known_customers", [])
        if _normalize_identity(name)
    }
    known_vendors = {
        _normalize_identity(name)
        for name in registry.get("known_vendors", [])
        if _normalize_identity(name)
    }
    known_lenders = {
        _normalize_identity(name)
        for name in registry.get("known_lenders", [])
        if _normalize_identity(name)
    }
    known_savings = {
        _normalize_identity(name)
        for name in registry.get("known_savings_wallets", [])
        if _normalize_identity(name)
    }

    counterparty_names = [
        enriched.get("counterparty_name"),
        enriched.get("payer_name"),
    ]
    normalized_names = {
        _normalize_identity(name)
        for name in counterparty_names
        if _normalize_identity(name)
    }
    counterparty_account = _digits_only(enriched.get("counterparty_account"))

    if (
        (counterparty_account and counterparty_account in own_accounts)
        or bool(normalized_names & own_names)
    ):
        enriched["is_self_transfer"] = True
        _append_flag(flags, "registry_own_counterparty_match")

    if normalized_names & known_customers:
        _append_flag(flags, "registry_known_customer")
        enriched["known_counterparty_type"] = "customer"
    if normalized_names & known_vendors:
        _append_flag(flags, "registry_known_vendor")
        enriched["known_counterparty_type"] = "vendor"
    if normalized_names & known_lenders:
        _append_flag(flags, "registry_known_lender")
        enriched["known_counterparty_type"] = "lender"
    if normalized_names & known_savings:
        _append_flag(flags, "registry_known_savings_wallet")
        enriched["known_counterparty_type"] = "savings_wallet"

    enriched["flags"] = flags
    return enriched


def _build_review_queue(transactions):
    review_items = []

    for transaction in transactions:
        if not transaction.get("requires_user_review"):
            continue

        review_items.append({
            "transaction_id": transaction.get("transaction_id"),
            "date": transaction.get("trans_date"),
            "description": transaction.get("description_raw"),
            "direction": transaction.get("direction"),
            "credit": transaction.get("credit", 0.0),
            "debit": transaction.get("debit", 0.0),
            "transaction_type": transaction.get("transaction_type"),
            "accounting_category": transaction.get("accounting_category"),
            "suggested_category": transaction.get("accounting_category"),
            "reviewed_category": transaction.get("reviewed_category"),
            "reviewed_by": transaction.get("reviewed_by"),
            "reviewed_at": transaction.get("reviewed_at"),
            "review_note": transaction.get("review_note"),
            "review_status": transaction.get("review_status"),
            "review_reason": transaction.get("review_reason"),
            "evidence_status": transaction.get("evidence_status"),
            "supporting_document_refs": ";".join(transaction.get("supporting_document_refs") or []),
            "classification_note": transaction.get("classification_note"),
            "classification_source": transaction.get("classification_source"),
            "classification_confidence": transaction.get("classification_confidence"),
            "counterparty_name": transaction.get("counterparty_name"),
            "counterparty_bank": transaction.get("counterparty_bank"),
            "counterparty_account": transaction.get("counterparty_account"),
            "source_platform": transaction.get("source_platform"),
            "source_file_type": transaction.get("source_file_type"),
            "source_sheet": transaction.get("source_sheet"),
            "source_row": transaction.get("source_row"),
            "source_page": transaction.get("source_page"),
            "source_index": transaction.get("source_index"),
            "extraction_method": transaction.get("extraction_method"),
            "parser_rule": transaction.get("parser_rule"),
            "reconciliation_adjustment": transaction.get("reconciliation_adjustment"),
        })

    return review_items


def _save_output(output, metadata, source_path):
    account = metadata.get("account_number") or source_path.stem
    period_start = metadata.get("period_start") or "unknown_start"
    period_end = metadata.get("period_end") or "unknown_end"
    output_path = _output_path(f"{account}_{period_start}_{period_end}_parsed.json")
    output_path.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return output_path


def _save_review_queue(review_queue, metadata, source_path):
    account = metadata.get("account_number") or source_path.stem
    period_start = metadata.get("period_start") or "unknown_start"
    period_end = metadata.get("period_end") or "unknown_end"
    output_path = _output_path(f"{account}_{period_start}_{period_end}_review_queue.csv")

    fieldnames = [
        "transaction_id",
        "date",
        "description",
        "direction",
        "credit",
        "debit",
        "transaction_type",
        "accounting_category",
        "suggested_category",
        "reviewed_category",
        "reviewed_by",
        "reviewed_at",
        "review_note",
        "review_status",
        "review_reason",
        "evidence_status",
        "supporting_document_refs",
        "classification_note",
        "classification_source",
        "classification_confidence",
        "counterparty_name",
        "counterparty_bank",
        "counterparty_account",
        "source_platform",
        "source_file_type",
        "source_sheet",
        "source_row",
        "source_page",
        "source_index",
        "extraction_method",
        "parser_rule",
        "reconciliation_adjustment",
    ]

    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(review_queue)

    return output_path


def _output_path(filename):
    output_dir = Path(os.environ.get("STATEMENT_PARSER_OUTPUT_DIR", "output")).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = (output_dir / _safe_filename(filename)).resolve()
    if output_dir != output_path.parent:
        raise ValueError(f"Refusing to write outside output directory: {output_path}")
    return output_path


def _safe_filename(value, max_length=180):
    raw = str(value or "output").strip()
    safe = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "_", raw)
    safe = re.sub(r"\s+", " ", safe).strip(" .")
    safe = re.sub(r"_+", "_", safe)
    while ".." in safe:
        safe = safe.replace("..", "_")
    if not safe:
        safe = "output"

    stem, dot, suffix = safe.partition(".")
    if stem.upper() in RESERVED_WINDOWS_FILENAMES:
        stem = f"{stem}_file"
    safe = f"{stem}{dot}{suffix}" if dot else stem

    if len(safe) > max_length:
        if "." in safe:
            stem, extension = safe.rsplit(".", 1)
            safe = f"{stem[: max_length - len(extension) - 1]}.{extension}"
        else:
            safe = safe[:max_length]
    return safe


def _list_value(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, set):
        return list(value)
    return [value]


def _list_from_correction(value):
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, tuple):
        return [str(item).strip() for item in value if str(item).strip()]

    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            return _list_from_correction(parsed)
        except Exception:
            pass
    separators = [";", "|", ","]
    for separator in separators:
        if separator in text:
            return [part.strip() for part in text.split(separator) if part.strip()]
    return [text]


def _float_or_default(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _unique_values(value):
    values = []
    seen = set()

    for item in _list_value(value):
        text = str(item or "").strip()
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        values.append(text)

    return values


def _append_flag(flags, flag):
    if flag not in flags:
        flags.append(flag)


def _normalize_identity(value):
    text = str(value or "").upper()
    return "".join(char for char in text if char.isalnum())


def _digits_only(value):
    return "".join(char for char in str(value or "") if char.isdigit())


def _utc_timestamp():
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=".*datetime.datetime.utcnow.*",
            category=DeprecationWarning,
        )
        return datetime.utcnow().isoformat()


def _check_elapsed(started_at, stage):
    elapsed = time.perf_counter() - started_at
    if elapsed > MAX_PARSE_SECONDS:
        raise RuntimeError(
            f"Parsing exceeded {MAX_PARSE_SECONDS:.0f}s during {stage}; "
            "file may be too large or malformed"
        )


def _extraction_warning_count(raw_result, reconciliation_report, transactions):
    warnings_count = 0
    raw_warnings = (raw_result or {}).get("warnings") or []
    if isinstance(raw_warnings, list):
        warnings_count += len(raw_warnings)

    pdf_quality = (reconciliation_report or {}).get("pdf_extraction_quality") or {}
    if pdf_quality.get("needs_review"):
        warnings_count += 1

    warnings_count += sum(
        1
        for transaction in transactions
        if transaction.get("ocr_extracted") or transaction.get("confidence") == "low"
    )
    return warnings_count


def _print_summary(output, platform, file_type):
    metadata = output["metadata"]
    summary = output["summary"]
    reconciliation = output["reconciliation"]

    print("══════════════════════════════════════════════════")
    print(" STATEMENT PARSER — RESULTS")
    print("══════════════════════════════════════════════════")
    print(f" Platform:        {platform}")
    print(f" File type:       {file_type}")
    print(f" Account:         {metadata.get('account_name')}")
    print(f" Account number:  {metadata.get('account_number')}")
    print(f" Period:          {metadata.get('period_start')} to {metadata.get('period_end')}")
    print(f" Opening balance: ₦{metadata.get('opening_balance', 0.0):,.2f}")
    print(f" Closing balance: ₦{metadata.get('closing_balance', 0.0):,.2f}")
    print("──────────────────────────────────────────────────")
    print(f" Transactions:    {summary['total_transactions']}")
    print(f" Narration typed: {summary['classified']} ({summary['classification_rate']}%)")
    print(f" Narration open:  {summary['unclassified']}")
    print(f" Low confidence:  {summary['low_confidence']}")
    print(f" OCR extracted:   {summary['ocr_transactions']}")
    print("──────────────────────────────────────────────────")
    print(f" Accounting review: {summary.get('requires_review', 0)} transactions")
    print(f" Parse duration:     {summary.get('parse_duration_seconds', 0.0):,.3f}s")
    print(f" Classifier errors:  {summary.get('classification_error_count', 0)}")
    print(f" Extract warnings:   {summary.get('extraction_warning_count', 0)}")
    print(f" Review export:      {output.get('review_queue_path') or 'not generated'}")
    print(f" PDF report:         {output.get('pdf_report_path') or 'not generated'}")
    print("──────────────────────────────────────────────────")
    print(f" Reconciliation:  {reconciliation.get('overall_status')}")
    print(f" {reconciliation.get('status_detail')}")
    print("══════════════════════════════════════════════════")


def _run_pdf_verification():
    import json
    import os
    from report_generator import build_pdf_report, FONT_HAS_NAIRA, FONT_BASE

    print(f'Font loaded: {FONT_BASE}')
    print(f'Naira symbol supported: {FONT_HAS_NAIRA}')

    with open('output/7026995207_2026-01-01_2026-05-19_parsed.json', encoding='utf-8') as f:
        full_report = json.load(f)

    cash_flow = full_report.get('cash_flow_statement')
    if not cash_flow:
        print('ERROR: No cash_flow_statement in report - run full pipeline first')
        exit(1)

    if full_report.get('dashboard_summary'):
        cash_flow['dashboard_summary'] = full_report['dashboard_summary']

    print(f'Unresolved transactions in data: {cash_flow["unresolved"]["count"]}')
    print(f'Unresolved in list: {len(cash_flow["unresolved"]["transactions"])}')
    assert cash_flow['unresolved']['count'] == len(cash_flow['unresolved']['transactions']), (
        'FAIL: transaction list is truncated - count does not match list length'
    )
    print('Unresolved count matches list: PASS')

    pdf_path = 'output/test_report_v2.pdf'
    result = build_pdf_report(cash_flow, pdf_path)

    file_size = os.path.getsize(result)
    print(f'PDF generated: {result}')
    print(f'File size: {file_size:,} bytes ({file_size/1024:.0f} KB)')
    assert file_size > 50_000, f'FAIL: PDF too small ({file_size} bytes) - charts missing'
    print('File size check: PASS (>50KB indicates charts are included)')

    with open(result, 'rb') as f:
        header = f.read(5)
    assert header == b'%PDF-', f'FAIL: Not a valid PDF - header: {header}'
    print('Valid PDF: PASS')

    print()
    print('Open output/test_report_v2.pdf and verify:')
    print('  1. No black boxes - Naira symbols render correctly')
    print('  2. Cover block shows account name, period, opening/closing balance')
    print('  3. KPI row shows 5 coloured metric cards')
    print('  4. Monthly cash flow bar chart appears')
    print('  5. Income donut chart + Expense bar chart side by side')
    print('  6. Page header shows on every page')
    print('  7. Page footer shows page numbers')
    print('  8. ALL unresolved transactions listed (not truncated)')
    print('  9. Signature block at end')


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 1:
        _run_pdf_verification()
        sys.exit(0)

        from reference_transfer_engine import (
            extract_classification_mappings,
            compute_coverage_preview,
            apply_reference_classifications,
            check_staleness,
        )
        import json

        # Load the OPay statement as the reference
        with open('output/7026995207_2026-01-01_2026-05-19_parsed.json') as f:
            reference_report = json.load(f)

        ref_transactions = reference_report['transactions']

        print('=== STEP 1: EXTRACT MAPPINGS FROM REFERENCE ===')
        mappings = extract_classification_mappings(ref_transactions)
        print(f'Total mappings extracted:  {len(mappings)}')
        user_confirmed = sum(1 for m in mappings.values() if m['was_user_classified'])
        auto_high = sum(1 for m in mappings.values() if not m['was_user_classified'])
        print(f'User-confirmed mappings:   {user_confirmed}')
        print(f'Auto high-confidence:      {auto_high}')
        print()

        # Show sample mappings
        print('Sample mappings:')
        for i, (key, mapping) in enumerate(list(mappings.items())[:5]):
            print(f'  {key[:60]:<60} → {mapping["category_display"]}')

        print()
        print('=== STEP 2: COMPUTE COVERAGE PREVIEW ===')
        # Use same statement as both reference and target to simulate
        # (In real use these would be different statements from same account)
        preview = compute_coverage_preview(ref_transactions, mappings)
        print(f'Total transactions:          {preview["total_transactions"]}')
        print(f'Will classify:               {preview["will_classify_count"]}')
        print(f'Skip (already classified):   {preview["will_skip_already_classified"]}')
        print(f'Skip (deterministic):        {preview["will_skip_deterministic"]}')
        print(f'Skip (high confidence):      {preview["will_skip_high_confidence"]}')
        print(f'Skip (no match):             {preview["will_skip_no_match"]}')
        print(f'Coverage:                    {preview["coverage_pct"]}%')
        print(f'Meets threshold (>=20%):     {preview["meets_threshold"]}')

        print()
        print('Top counterparties in preview:')
        for cp in preview['counterparty_summary'][:5]:
            print(f'  {cp["counterparty_name"]:<35} {cp["count"]:>3}x → {cp["category_display"]}')

        print()
        print('=== STEP 3: STALENESS CHECK ===')
        stale_result = check_staleness('2026-05-19')
        print(f'Is stale (>12 months): {stale_result["is_stale"]}')
        print(f'Months old:           {stale_result["months_old"]}')

        stale_old = check_staleness('2024-01-01')
        print(f'Old date stale:       {stale_old["is_stale"]}')
        print(f'Staleness message:    {stale_old["staleness_message"]}')

        print()
        print('=== STEP 4: DIRECTION RULE VERIFICATION ===')
        # A credit key and debit key for the same counterparty must be different
        sample_credit = {'counterparty_name': 'EMEDIONG STEPHEN PETER',
                         'direction': 'credit', 'transaction_type': 'transfer_in'}
        sample_debit  = {'counterparty_name': 'EMEDIONG STEPHEN PETER',
                         'direction': 'debit', 'transaction_type': 'transfer_out'}

        from similarity_engine import build_similarity_key
        ck = build_similarity_key(sample_credit)
        dk = build_similarity_key(sample_debit)
        print(f'Credit key: {ck}')
        print(f'Debit key:  {dk}')
        print(f'Keys differ (must be True): {ck != dk}')
        sys.exit(0)

    if len(sys.argv) < 2:
        print("Usage: python parser.py <path_to_statement_file> [--profile profile.json] [--reviews corrections.csv|json] [--no-pdf]")
        print("Example: python parser.py test_statements/opay_statement.xlsx")
        sys.exit(1)

    filepath = sys.argv[1]
    profile_path = None
    reviews_path = None
    generate_pdf = True
    args = sys.argv[2:]
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--profile" and index + 1 < len(args):
            profile_path = args[index + 1]
            index += 2
        elif arg == "--reviews" and index + 1 < len(args):
            reviews_path = args[index + 1]
            index += 2
        elif arg == "--no-pdf":
            generate_pdf = False
            index += 1
        else:
            print(f"ERROR: Unknown or incomplete argument: {arg}")
            sys.exit(1)

    try:
        result = parse_statement(
            filepath,
            generate_pdf=generate_pdf,
            accounting_profile_path=profile_path,
            review_corrections_path=reviews_path,
        )
        sys.exit(0)
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        sys.exit(1)
    except ValueError as e:
        print(f"ERROR: {e}")
        sys.exit(1)
    except RuntimeError as e:
        print(f"ERROR: {e}")
        sys.exit(1)
