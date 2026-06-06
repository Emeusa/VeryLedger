"""Universal schema helpers for normalized statement data."""

import uuid


TRANSACTION_FIELDS = (
    "transaction_id",
    "source_platform",
    "source_file_type",
    "source_sheet",
    "source_row",
    "source_page",
    "source_index",
    "extraction_method",
    "account_type",
    "trans_date",
    "value_date",
    "description_raw",
    "debit",
    "credit",
    "balance_after",
    "direction",
    "channel",
    "reference",
    "amount_source",
    "transaction_type",
    "counterparty_name",
    "counterparty_bank",
    "counterparty_account",
    "note",
    "phone_number",
    "network",
    "platform",
    "meter_number",
    "provider",
    "plan",
    "merchant",
    "charge_type",
    "payer_name",
    "lender",
    "is_self_transfer",
    "is_reversal",
    "is_opening_balance_row",
    "ocr_extracted",
    "confidence",
    "flags",
    "accounting_category",
    "category_display",
    "category_group",
    "category_subgroup",
    "in_pnl",
    "pnl_side",
    "classification_note",
    "requires_user_review",
    "classification_source",
    "classification_confidence",
    "review_reason",
    "review_status",
    "reviewed_category",
    "reviewed_by",
    "reviewed_at",
    "review_note",
    "evidence_status",
    "supporting_document_refs",
    "audit_trail",
    "source_confidence",
    "parser_rule",
    "reconciliation_adjustment",
    "enters_operating_cash_flow",
)

METADATA_FIELDS = (
    "account_name",
    "account_number",
    "account_type",
    "account_class",
    "currency",
    "period_start",
    "period_end",
    "opening_balance",
    "closing_balance",
    "total_credit",
    "total_debit",
    "credit_count",
    "debit_count",
    "sheet_count",
    "transaction_count",
    "platform",
    "file_type",
    "source_filename",
    "date_printed",
)

TRANSACTION_DEFAULTS = {
    "transaction_id": None,
    "source_platform": "",
    "source_file_type": "",
    "source_sheet": None,
    "source_row": None,
    "source_page": None,
    "source_index": None,
    "extraction_method": None,
    "account_type": None,
    "trans_date": None,
    "value_date": None,
    "description_raw": "",
    "debit": 0.0,
    "credit": 0.0,
    "balance_after": None,
    "direction": "unknown",
    "channel": None,
    "reference": None,
    "amount_source": "parsed_columns",
    "transaction_type": None,
    "counterparty_name": None,
    "counterparty_bank": None,
    "counterparty_account": None,
    "note": None,
    "phone_number": None,
    "network": None,
    "platform": None,
    "meter_number": None,
    "provider": None,
    "plan": None,
    "merchant": None,
    "charge_type": None,
    "payer_name": None,
    "lender": None,
    "is_self_transfer": False,
    "is_reversal": False,
    "is_opening_balance_row": False,
    "ocr_extracted": False,
    "confidence": "medium",
    "flags": [],
    "accounting_category": None,
    "category_display": None,
    "category_group": None,
    "category_subgroup": None,
    "in_pnl": False,
    "pnl_side": None,
    "classification_note": None,
    "requires_user_review": False,
    "classification_source": None,
    "classification_confidence": None,
    "review_reason": None,
    "review_status": None,
    "reviewed_category": None,
    "reviewed_by": None,
    "reviewed_at": None,
    "review_note": None,
    "evidence_status": "missing",
    "supporting_document_refs": [],
    "audit_trail": [],
    "source_confidence": None,
    "parser_rule": None,
    "reconciliation_adjustment": False,
    "enters_operating_cash_flow": False,
}

METADATA_DEFAULTS = {
    "account_name": None,
    "account_number": None,
    "account_type": None,
    "account_class": None,
    "currency": "NGN",
    "period_start": None,
    "period_end": None,
    "opening_balance": 0.0,
    "closing_balance": 0.0,
    "total_credit": 0.0,
    "total_debit": 0.0,
    "credit_count": None,
    "debit_count": None,
    "sheet_count": None,
    "transaction_count": None,
    "platform": "",
    "file_type": "",
    "source_filename": None,
    "date_printed": None,
}


def build_transaction(raw):
    """Return a transaction dict that conforms to the universal schema."""
    raw = _safe_mapping(raw)
    transaction = {}

    for field in TRANSACTION_FIELDS:
        transaction[field] = _copy_default(TRANSACTION_DEFAULTS[field])

    transaction["transaction_id"] = _string_or_none(raw.get("transaction_id"))
    if transaction["transaction_id"] is None:
        transaction["transaction_id"] = str(uuid.uuid4())

    transaction["source_platform"] = _string_value(raw.get("source_platform", raw.get("platform", "")))
    transaction["source_file_type"] = _string_value(raw.get("source_file_type", raw.get("file_type", "")))
    transaction["source_sheet"] = _string_or_none(raw.get("source_sheet"))
    transaction["source_row"] = _optional_int(raw.get("source_row"))
    transaction["source_page"] = _optional_int(raw.get("source_page"))
    transaction["source_index"] = _optional_int(raw.get("source_index"))
    transaction["extraction_method"] = _string_or_none(raw.get("extraction_method"))
    transaction["account_type"] = _string_or_none(raw.get("account_type"))
    transaction["trans_date"] = _string_or_none(raw.get("trans_date"))
    transaction["value_date"] = _string_or_none(raw.get("value_date"))
    transaction["description_raw"] = _string_value(raw.get("description_raw", raw.get("description", "")))
    transaction["debit"] = _non_negative_float(raw.get("debit"))
    transaction["credit"] = _non_negative_float(raw.get("credit"))
    transaction["balance_after"] = _optional_float(raw.get("balance_after"))
    transaction["direction"] = _direction_value(raw.get("direction"))
    transaction["channel"] = _string_or_none(raw.get("channel"))
    transaction["reference"] = _string_or_none(raw.get("reference"))
    transaction["amount_source"] = _string_value(raw.get("amount_source", "parsed_columns")) or "parsed_columns"

    for field in (
        "transaction_type",
        "counterparty_name",
        "counterparty_bank",
        "counterparty_account",
        "note",
        "phone_number",
        "network",
        "platform",
        "meter_number",
        "provider",
        "plan",
        "merchant",
        "charge_type",
        "payer_name",
        "lender",
    ):
        transaction[field] = _string_or_none(raw.get(field))

    transaction["is_self_transfer"] = _bool_value(raw.get("is_self_transfer"))
    transaction["is_reversal"] = _bool_value(raw.get("is_reversal"))
    transaction["is_opening_balance_row"] = _bool_value(raw.get("is_opening_balance_row"))
    transaction["ocr_extracted"] = _bool_value(raw.get("ocr_extracted"))
    transaction["flags"] = _list_of_strings(raw.get("flags", raw.get("flag")))
    transaction["confidence"] = _confidence_value(
        raw.get("confidence"),
        transaction["ocr_extracted"],
        transaction["amount_source"],
        transaction["transaction_type"],
    )
    transaction["accounting_category"] = _string_or_none(raw.get("accounting_category"))
    transaction["category_display"] = _string_or_none(raw.get("category_display"))
    transaction["category_group"] = _string_or_none(raw.get("category_group"))
    transaction["category_subgroup"] = _string_or_none(raw.get("category_subgroup"))
    transaction["in_pnl"] = _bool_value(raw.get("in_pnl"))
    transaction["pnl_side"] = _string_or_none(raw.get("pnl_side"))
    transaction["classification_note"] = _string_or_none(raw.get("classification_note"))
    transaction["requires_user_review"] = _bool_value(raw.get("requires_user_review"))
    transaction["classification_source"] = _string_or_none(raw.get("classification_source"))
    transaction["classification_confidence"] = _string_or_none(raw.get("classification_confidence"))
    transaction["review_reason"] = _string_or_none(raw.get("review_reason"))
    transaction["review_status"] = _string_or_none(raw.get("review_status"))
    transaction["reviewed_category"] = _string_or_none(raw.get("reviewed_category"))
    transaction["reviewed_by"] = _string_or_none(raw.get("reviewed_by"))
    transaction["reviewed_at"] = _string_or_none(raw.get("reviewed_at"))
    transaction["review_note"] = _string_or_none(raw.get("review_note"))
    transaction["evidence_status"] = _string_or_none(raw.get("evidence_status")) or "missing"
    transaction["supporting_document_refs"] = _list_of_strings(raw.get("supporting_document_refs"))
    transaction["audit_trail"] = _list_of_mappings_or_strings(raw.get("audit_trail"))
    transaction["source_confidence"] = _string_or_none(raw.get("source_confidence"))
    transaction["parser_rule"] = _string_or_none(raw.get("parser_rule"))
    transaction["reconciliation_adjustment"] = _bool_value(raw.get("reconciliation_adjustment"))
    transaction["enters_operating_cash_flow"] = _bool_value(raw.get("enters_operating_cash_flow"))

    return transaction


def build_metadata(raw):
    """Return a metadata dict that conforms to the universal schema."""
    raw = _safe_mapping(raw)
    metadata = {}

    for field in METADATA_FIELDS:
        metadata[field] = _copy_default(METADATA_DEFAULTS[field])

    for field in (
        "account_name",
        "account_number",
        "account_type",
        "account_class",
        "period_start",
        "period_end",
        "platform",
        "file_type",
        "source_filename",
        "date_printed",
    ):
        value = _string_or_none(raw.get(field))
        if value is not None:
            metadata[field] = value

    currency = _string_or_none(raw.get("currency"))
    if currency is not None:
        metadata["currency"] = currency

    for field in ("opening_balance", "closing_balance", "total_credit", "total_debit"):
        metadata[field] = _float_value(raw.get(field))

    for field in ("credit_count", "debit_count", "sheet_count", "transaction_count"):
        metadata[field] = _optional_int(raw.get(field))

    return metadata


def _safe_mapping(value):
    return value if isinstance(value, dict) else {}


def _copy_default(value):
    return list(value) if isinstance(value, list) else value


def _string_value(value):
    if value is None:
        return ""
    try:
        return str(value).strip()
    except Exception:
        return ""


def _string_or_none(value):
    text = _string_value(value)
    return text if text else None


def _float_value(value):
    if value is None:
        return 0.0

    try:
        if isinstance(value, str):
            cleaned = (
                value.replace("₦", "")
                .replace("NGN", "")
                .replace("ngn", "")
                .replace(",", "")
                .strip()
            )
            if not cleaned or cleaned in {"-", "--"}:
                return 0.0
            return float(cleaned)
        return float(value)
    except Exception:
        return 0.0


def _non_negative_float(value):
    amount = _float_value(value)
    return abs(amount)


def _optional_float(value):
    if value is None:
        return None

    try:
        if isinstance(value, str) and not value.strip():
            return None
        return _float_value(value)
    except Exception:
        return None


def _optional_int(value):
    if value is None:
        return None

    try:
        if isinstance(value, str):
            cleaned = value.replace(",", "").strip()
            if not cleaned:
                return None
            return int(float(cleaned))
        return int(value)
    except Exception:
        return None


def _bool_value(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return bool(value)


def _direction_value(value):
    direction = _string_value(value).lower()
    return direction if direction in {"credit", "debit", "unknown"} else "unknown"


def _list_of_strings(value):
    if value is None:
        return []

    if isinstance(value, list):
        source_values = value
    elif isinstance(value, tuple):
        source_values = list(value)
    elif isinstance(value, set):
        source_values = list(value)
    else:
        source_values = [value]

    flags = []
    for item in source_values:
        flag = _string_or_none(item)
        if flag is not None:
            flags.append(flag)
    return flags


def _list_of_mappings_or_strings(value):
    if value is None:
        return []

    if isinstance(value, list):
        source_values = value
    elif isinstance(value, tuple):
        source_values = list(value)
    else:
        source_values = [value]

    items = []
    for item in source_values:
        if isinstance(item, dict):
            items.append(dict(item))
        else:
            text = _string_or_none(item)
            if text is not None:
                items.append(text)
    return items


def _confidence_value(raw_confidence, ocr_extracted, amount_source, transaction_type):
    if ocr_extracted:
        return "low"
    if amount_source == "parsed_columns" and transaction_type is not None:
        return "high"

    confidence = _string_value(raw_confidence).lower()
    return confidence if confidence in {"high", "medium", "low"} else "medium"
