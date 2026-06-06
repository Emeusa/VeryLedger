"""PDF extraction helpers for bank statements."""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any, Iterable

import pdfplumber
import pytesseract
from pdf2image import convert_from_path


logger = logging.getLogger(__name__)

MAX_TEXT_PDF_PAGES = 100
MAX_OCR_PDF_PAGES = 10
OCR_DPI = 250
TABLE_FIRST_PLATFORMS = {"access", "palmpay"}

COLUMN_SYNONYMS = {
    "trans_date": [
        "trans. date",
        "transaction date",
        "trans date",
        "txn date",
        "date",
        "posted date",
        "posting date",
        "entry date",
        "transaction date/time",
        "date/time",
    ],
    "value_date": ["value date", "val date", "value dt", "settlement date"],
    "description": [
        "description",
        "narration",
        "transaction detail",
        "transaction details",
        "details",
        "remarks",
        "particulars",
        "transaction description",
        "transaction narration",
        "reference/narration",
        "payment details",
        "memo",
    ],
    "debit": [
        "debit(₦)",
        "debit (ngn)",
        "debit",
        "money out (ngn)",
        "money out",
        "withdrawal",
        "withdrawals",
        "dr",
        "amount (dr)",
        "debit amount",
        "paid out",
        "outflow",
    ],
    "credit": [
        "credit(₦)",
        "credit (ngn)",
        "credit",
        "money in (ngn)",
        "money in",
        "deposit",
        "deposits",
        "cr",
        "amount (cr)",
        "credit amount",
        "paid in",
        "inflow",
    ],
    "balance": [
        "balance after(₦)",
        "balance (ngn)",
        "balance",
        "bal",
        "running balance",
        "ledger balance",
        "available balance",
        "balance after",
        "account balance",
    ],
    "reference": [
        "transaction reference",
        "transaction id",
        "reference",
        "ref",
        "txn ref",
        "reference number",
        "tran id",
        "trans ref",
        "session id",
        "trans. id",
    ],
}

METADATA_SYNONYMS = {
    "account_name": [
        "account name",
        "name",
        "customer name",
        "account holder",
        "account holder name",
    ],
    "account_number": [
        "account number",
        "account no",
        "acct no",
        "acct number",
        "phone number",
        "wallet number",
        "nuban",
    ],
    "opening_balance": [
        "opening balance",
        "opening bal",
        "open balance",
        "beginning balance",
        "brought forward",
    ],
    "closing_balance": [
        "closing balance",
        "closing bal",
        "ending balance",
        "carried forward",
        "available balance",
        "ledger balance",
    ],
    "total_debit": [
        "total debit",
        "total debits",
        "total withdrawals",
        "total withdrawal",
        "total money out",
        "total outflow",
        "total payments",
        "total dr",
    ],
    "total_credit": [
        "total credit",
        "total credits",
        "total deposits",
        "total deposit",
        "total money in",
        "total inflow",
        "total receipts",
        "total cr",
    ],
    "period": [
        "period",
        "statement period",
        "date range",
        "transaction period",
        "report period",
    ],
}

DATE_PATTERN = (
    r"(?:\d{4}[/-]\d{1,2}[/-]\d{1,2}"
    r"|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|\d{1,2}-[A-Za-z]{3}-\d{2,4}"
    r"|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}"
    r"|(?:[A-Za-z]+,\s+)?[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4})"
)
DATE_TIME_PATTERN = rf"{DATE_PATTERN}(?:\s+\d{{1,2}}:\d{{2}}(?::\d{{2}})?(?:\s*[AP]M)?)?"
DATE_START_RE = re.compile(rf"^\s*({DATE_TIME_PATTERN})\b", re.IGNORECASE)
MONEY_RE = re.compile(r"(?:NGN|N|₦)?\s*[+\-]?\(?\d[\d,]*(?:\.\d+)?\)?", re.IGNORECASE)
NULL_AMOUNT_VALUES = {"", "-", "--", "nil", "n/a", "na", "none"}
SUBTOTAL_MARKERS = (
    "total",
    "subtotal",
    "balance brought forward",
    "brought forward",
    "carried forward",
    "page total",
)


def extract_from_text_pdf(filepath: str, platform: str) -> dict:
    """Extract metadata and transactions from a text-based PDF statement."""
    page_texts = []
    tables = []
    platform_key = str(platform or "").lower()

    with pdfplumber.open(filepath) as pdf:
        if getattr(pdf, "is_encrypted", False):
            raise ValueError("Password-protected PDFs are not supported")
        if len(pdf.pages) > MAX_TEXT_PDF_PAGES:
            raise ValueError(
                f"PDF has too many pages: {len(pdf.pages)} "
                f"(limit {MAX_TEXT_PDF_PAGES})"
            )
        for page in pdf.pages:
            tables.extend(page.extract_tables() or [])

        table_text = _tables_to_text(tables)
        metadata = _extract_metadata(table_text, platform)
        if platform_key not in TABLE_FIRST_PLATFORMS or not _metadata_is_sufficient(metadata, platform_key):
            for page in pdf.pages:
                page_texts.append(page.extract_text() or "")
            full_text = "\n".join(page_texts)
            metadata = _extract_metadata("\n".join((full_text, table_text)), platform)

    transactions = _extract_table_transactions(tables, platform)
    transactions = _post_process_text_transactions(transactions, metadata, platform)
    metadata["transaction_count"] = len(transactions)

    return {
        "metadata": metadata,
        "transactions": transactions,
    }


def extract_from_image_pdf(filepath: str, platform: str) -> dict:
    """Extract metadata and low-confidence transactions from an OCR PDF statement."""
    page_texts = []

    page_images = convert_from_path(
        filepath,
        dpi=OCR_DPI,
        first_page=1,
        last_page=MAX_OCR_PDF_PAGES,
    )
    if len(page_images) == MAX_OCR_PDF_PAGES:
        logger.warning("OCR limited to first %s pages", MAX_OCR_PDF_PAGES)

    for page_image in page_images:
        page_texts.append(pytesseract.image_to_string(page_image) or "")

    full_text = "\n".join(page_texts)
    metadata = _extract_metadata(full_text, platform)
    transactions = _extract_ocr_transactions(full_text)
    metadata["transaction_count"] = len(transactions)

    return {
        "metadata": metadata,
        "transactions": transactions,
    }


def map_column_headers(headers: list[Any]) -> dict[int, str | None]:
    """Map raw PDF table headers to universal transaction field names."""
    column_map: dict[int, str | None] = {}

    for index, header in enumerate(headers):
        normalized_header = _normalize_label(header)
        compact_header = _compact_label(header)
        matched_field = None

        if normalized_header:
            for field_name, synonyms in COLUMN_SYNONYMS.items():
                if _matches_any_label(normalized_header, compact_header, synonyms):
                    matched_field = field_name
                    break

        column_map[index] = matched_field

    return column_map


def clean_amount(value: Any, platform: str | None = None) -> float:
    """Clean a statement amount cell and return a positive float."""
    if value is None:
        return 0.0

    if isinstance(value, (int, float)):
        return float(value)

    text = _clean_cell(value)
    if text.lower() in NULL_AMOUNT_VALUES:
        return 0.0

    cleaned = (
        text.replace("₦", "")
        .replace("NGN", "")
        .replace("ngn", "")
        .replace(",", "")
        .replace(" ", "")
        .replace("+", "")
        .replace("-", "")
    )
    cleaned = re.sub(r"[^0-9.()]", "", cleaned)
    if not cleaned:
        logger.warning("Could not parse amount value: %r", value)
        return 0.0

    cleaned = cleaned.strip("()")
    try:
        return float(cleaned)
    except ValueError:
        logger.warning("Could not parse amount value: %r", value)
        return 0.0


def is_reversal_transaction(description: Any) -> bool:
    """Return True when a PDF narration identifies a reversal transaction."""
    text = _clean_cell(description)
    if not text:
        return False

    lowered = text.lower()
    return (
        lowered.startswith("reversal of-")
        or lowered.startswith("reversal of ")
        or "reversal" in lowered
        or lowered.startswith("rev/")
    )


def inject_opening_balance(transactions: list[dict], opening_balance: float | int | None) -> list[dict]:
    """Handle the first transaction by using metadata opening balance."""
    if not transactions:
        return transactions

    first = transactions[0]
    first_balance = first.get("balance_after")
    if first_balance is None:
        return transactions

    if "opening balance" in str(first.get("description", "")).lower():
        first["debit"] = 0.0
        first["credit"] = 0.0
        first["direction"] = "unknown"
        first["is_opening_balance_row"] = True

        if len(transactions) > 1:
            _apply_balance_delta_to_transaction(transactions[1], first_balance)

        return transactions

    if opening_balance is None:
        return transactions

    _apply_balance_delta_to_transaction(first, float(opening_balance))
    return transactions


def resolve_transaction_amounts(transactions: list[dict]) -> list[dict]:
    """
    Uses running balance delta to validate and correct debit/credit amounts.

    Rows without a balance are left untouched because there is no balance-delta
    ground truth to compare against.
    """
    corrected = []

    for index, transaction in enumerate(transactions):
        if transaction.get("balance_after") is None:
            corrected.append(transaction)
            continue

        if index == 0:
            transaction.setdefault("amount_source", "parsed_columns")
            corrected.append(transaction)
            continue

        previous_balance = corrected[index - 1].get("balance_after")
        if previous_balance is None:
            transaction.setdefault("amount_source", "parsed_columns")
            corrected.append(transaction)
            continue

        _correct_transaction_from_delta(transaction, float(previous_balance))
        corrected.append(transaction)

    return corrected


def clean_description_of_embedded_amounts(description: str, platform: str) -> str:
    """Remove amounts that were merged into PDF description text."""
    if not description:
        return description

    cleaned = _clean_cell(description)

    if str(platform or "").lower() == "access":
        reversal_pattern = r"(C\d{2}|B\d{2})-?([\d,]+\.\d{2})$"
        cleaned = re.sub(reversal_pattern, "", cleaned).strip()

        access_pattern = r"(C\d{2}|B\d{2})[\s]?([\d,]+\.\d{2})$"
        cleaned = re.sub(access_pattern, "", cleaned).strip()

    trailing_negative = r"\s*-\s*([\d,]+\.\d{2})$"
    cleaned = re.sub(trailing_negative, "", cleaned).strip()

    trailing_amount = r"[\s\-]+\d+[\s]*[\d,]+\.\d{2}$"
    cleaned = re.sub(trailing_amount, "", cleaned).strip()

    return cleaned


def parse_flexible_date(raw_date: Any) -> str | None:
    """Parse common Nigerian statement date formats into ISO strings."""
    if raw_date is None:
        return None

    if isinstance(raw_date, datetime):
        return raw_date.isoformat()

    if isinstance(raw_date, date):
        return raw_date.isoformat()

    text = _clean_cell(raw_date)
    if not text:
        return None

    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip()
    candidates = [text, text.replace(",", "")]

    formats = (
        "%d-%b-%y",
        "%d-%b-%Y",
        "%m/%d/%Y %I:%M:%S %p",
        "%m/%d/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%d %b %Y %H:%M:%S",
        "%d %b %Y",
        "%m/%d/%Y",
        "%m/%d/%y",
        "%d/%m/%y",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y",
        "%d-%m-%y",
        "%A %B %d %Y",
        "%a %b %d %Y",
        "%B %d %Y",
        "%b %d %Y",
    )

    for candidate in candidates:
        for date_format in formats:
            try:
                parsed = datetime.strptime(candidate, date_format)
            except ValueError:
                continue

            if any(token in date_format for token in ("%H", "%I")):
                return parsed.isoformat()
            return parsed.date().isoformat()

    if _should_ignore_unparseable_date(raw_date, text):
        return None

    logger.warning("Could not parse date value: %r", raw_date)
    return None


def _extract_metadata(text: str, platform: str) -> dict:
    metadata = {"platform": platform}

    for metadata_key in (
        "account_name",
        "account_number",
        "period",
        "opening_balance",
        "closing_balance",
        "total_debit",
        "total_credit",
    ):
        value = _extract_metadata_field(text, metadata_key, platform)
        if value in (None, ""):
            continue

        if metadata_key in {"opening_balance", "closing_balance", "total_debit", "total_credit"}:
            metadata[metadata_key] = clean_amount(value, platform)
        elif metadata_key == "account_number":
            metadata[metadata_key] = re.sub(r"\D", "", str(value))
        elif metadata_key == "period":
            period_text = _clean_cell(value)
            metadata["period"] = period_text
            period_start, period_end = _parse_period_range(period_text, platform)
            if period_start:
                metadata["period_start"] = period_start
            if period_end:
                metadata["period_end"] = period_end
        else:
            metadata[metadata_key] = _clean_cell(value)

    return metadata


def _metadata_is_sufficient(metadata: dict, platform: str) -> bool:
    if not metadata.get("account_number"):
        return False
    if not metadata.get("period_start") or not metadata.get("period_end"):
        return False

    if platform == "access":
        return (
            metadata.get("opening_balance") is not None
            and metadata.get("closing_balance") is not None
        )
    if platform == "palmpay":
        return (
            metadata.get("total_debit") is not None
            and metadata.get("total_credit") is not None
        )
    return False


def _extract_table_transactions(tables: Iterable[list[list[Any]]], platform: str) -> list[dict]:
    transactions = []
    active_column_map: dict[int, str | None] | None = None
    active_field_order: list[str] = []

    for table in tables:
        header_index = None
        table_column_map = None

        for row_index, row in enumerate(table):
            candidate_map = map_column_headers(row)
            if _known_column_count(candidate_map) >= 3:
                header_index = row_index
                table_column_map = candidate_map
                break

        if table_column_map is not None:
            active_column_map = table_column_map
            active_field_order = _field_order_from_map(active_column_map)
            data_rows = table[header_index + 1 :]
            use_dense_mapping = False
        elif active_column_map is not None:
            data_rows = table
            use_dense_mapping = True
        else:
            continue

        for row in data_rows:
            if _is_empty_row(row):
                continue

            row_uses_dense_mapping = use_dense_mapping or len(row) <= max(active_column_map) if active_column_map else True
            transaction = _transaction_from_row(
                row,
                active_column_map,
                active_field_order,
                platform,
                row_uses_dense_mapping,
            )
            if _should_skip_transaction(transaction):
                continue

            transactions.append(transaction)

    return transactions


def _transaction_from_row(
    row: list[Any],
    column_map: dict[int, str | None],
    field_order: list[str],
    platform: str,
    use_dense_mapping: bool,
) -> dict:
    row_values = _map_dense_row(row, field_order) if use_dense_mapping else _map_positioned_row(row, column_map)

    raw_trans_date = row_values.get("trans_date") or row_values.get("value_date")
    raw_value_date = row_values.get("value_date") or raw_trans_date
    description = _clean_cell(row_values.get("description"))
    is_reversal = is_reversal_transaction(description)
    if is_reversal:
        debit = 0.0
        credit = 0.0
    else:
        debit = clean_amount(row_values.get("debit"), platform)
        credit = clean_amount(row_values.get("credit"), platform)

    balance_after = clean_amount(row_values.get("balance"), platform) if "balance" in row_values else None
    reference = _clean_cell(row_values.get("reference")) or None

    transaction = {
        "trans_date": parse_flexible_date(raw_trans_date),
        "value_date": _date_only(parse_flexible_date(raw_value_date)),
        "description": description,
        "debit": debit,
        "credit": credit,
        "balance_after": balance_after,
        "direction": "credit" if credit > 0 else "debit",
        "channel": "",
        "reference": reference,
    }
    if is_reversal:
        transaction["is_reversal"] = True

    return transaction


def _post_process_text_transactions(transactions: list[dict], metadata: dict, platform: str) -> list[dict]:
    transactions = [
        transaction
        for transaction in transactions
        if not _is_subtotal_text(transaction.get("description", ""))
    ]
    transactions = inject_opening_balance(transactions, metadata.get("opening_balance"))
    transactions = resolve_transaction_amounts(transactions)

    processed_transactions = []
    opening_balance_rows_removed = 0
    for transaction in transactions:
        transaction["description"] = clean_description_of_embedded_amounts(
            transaction.get("description", ""),
            platform,
        )
        if transaction.get("is_opening_balance_row"):
            opening_balance_rows_removed += 1
            continue
        if _is_subtotal_text(transaction.get("description", "")):
            continue
        processed_transactions.append(transaction)

    if opening_balance_rows_removed == 1 and len(processed_transactions) == len(transactions) - 1:
        logger.info("Opening Balance row excluded from transaction count as expected.")

    return processed_transactions


def _apply_balance_delta_to_transaction(transaction: dict, previous_balance: float) -> None:
    if transaction.get("balance_after") is None:
        return

    delta = round(float(transaction["balance_after"]) - float(previous_balance), 2)
    if delta < 0:
        transaction["debit"] = abs(delta)
        transaction["credit"] = 0.0
        transaction["direction"] = "debit"
        transaction["amount_source"] = "balance_delta"
    elif delta > 0:
        transaction["credit"] = delta
        transaction["debit"] = 0.0
        transaction["direction"] = "credit"
        transaction["amount_source"] = "balance_delta"


def _correct_transaction_from_delta(transaction: dict, previous_balance: float) -> None:
    current_balance = transaction.get("balance_after")
    if current_balance is None:
        return

    delta = round(float(current_balance) - float(previous_balance), 2)
    parsed_debit = round(clean_amount(transaction.get("debit")), 2)
    parsed_credit = round(clean_amount(transaction.get("credit")), 2)
    expected_debit = round(abs(delta), 2) if delta < 0 else 0.0
    expected_credit = round(delta, 2) if delta > 0 else 0.0

    if parsed_debit == 0.0 and parsed_credit == 0.0 and delta != 0.0:
        transaction["debit"] = expected_debit
        transaction["credit"] = expected_credit
        transaction["direction"] = "credit" if expected_credit > 0 else "debit"
        transaction["amount_source"] = "balance_delta"
        return

    if parsed_debit > 0 and expected_credit > 0:
        transaction["debit"] = 0.0
        transaction["credit"] = 0.0
        transaction["credit"] = abs(delta)
        transaction["direction"] = "credit"
        transaction["amount_source"] = "balance_delta_corrected"
        return

    if parsed_credit > 0 and expected_debit > 0:
        transaction["debit"] = 0.0
        transaction["credit"] = 0.0
        transaction["debit"] = abs(delta)
        transaction["direction"] = "debit"
        transaction["amount_source"] = "balance_delta_corrected"
        return

    if (
        abs(parsed_debit - expected_debit) > 0.05
        or abs(parsed_credit - expected_credit) > 0.05
    ) and delta != 0.0:
        transaction["debit"] = 0.0
        transaction["credit"] = 0.0
        if delta > 0:
            transaction["credit"] = abs(delta)
            transaction["direction"] = "credit"
        elif delta < 0:
            transaction["debit"] = abs(delta)
            transaction["direction"] = "debit"
        transaction["amount_source"] = "balance_delta_corrected"
        return

    transaction.setdefault("amount_source", "parsed_columns")


def _extract_ocr_transactions(text: str) -> list[dict]:
    transactions = []
    current_line = ""

    for line in _clean_ocr_lines(text):
        if DATE_START_RE.search(line):
            if current_line:
                transactions.append(_transaction_from_ocr_line(current_line))
            current_line = line
        elif current_line and not _is_subtotal_text(line):
            current_line = f"{current_line} {line.strip()}"

    if current_line:
        transactions.append(_transaction_from_ocr_line(current_line))

    return transactions


def _transaction_from_ocr_line(line: str) -> dict:
    date_match = DATE_START_RE.search(line)
    raw_date = date_match.group(1) if date_match else ""
    remainder = line[date_match.end() :] if date_match else line
    remainder = re.sub(r"\s+", " ", remainder).strip()

    columns = [part.strip() for part in re.split(r"\t+|\s{2,}", remainder) if part.strip()]
    amount_columns = []
    while columns and len(amount_columns) < 3 and _is_amountish(columns[-1]):
        amount_columns.insert(0, columns.pop())

    description = " ".join(columns).strip()
    if not amount_columns:
        amount_columns = [match.group(0) for match in MONEY_RE.finditer(remainder)][-3:]
        description = MONEY_RE.sub("", remainder).strip()

    debit, credit, balance_after = _assign_ocr_amounts(amount_columns, remainder)

    return {
        "trans_date": _trans_datetime(parse_flexible_date(raw_date)),
        "value_date": _date_only(parse_flexible_date(raw_date)),
        "description": re.sub(r"\s+", " ", description).strip(),
        "debit": debit,
        "credit": credit,
        "balance_after": balance_after,
        "direction": "credit" if credit > 0 else "debit",
        "channel": "",
        "reference": _extract_reference(remainder) or None,
        "ocr_extracted": True,
        "confidence": "low",
    }


def _assign_ocr_amounts(amounts: list[str], source_text: str) -> tuple[float, float, float | None]:
    debit = 0.0
    credit = 0.0
    balance_after = None

    if len(amounts) >= 3:
        debit = clean_amount(amounts[-3])
        credit = clean_amount(amounts[-2])
        balance_after = clean_amount(amounts[-1])
    elif len(amounts) == 2:
        amount = clean_amount(amounts[0])
        balance_after = clean_amount(amounts[1])
        if _looks_like_credit(source_text):
            credit = amount
        else:
            debit = amount
    elif len(amounts) == 1:
        amount = clean_amount(amounts[0])
        if _looks_like_credit(source_text):
            credit = amount
        else:
            debit = amount

    return debit, credit, balance_after


def _map_positioned_row(row: list[Any], column_map: dict[int, str | None]) -> dict[str, Any]:
    row_values: dict[str, Any] = {}

    for index, field_name in column_map.items():
        if field_name is None or index >= len(row):
            continue

        value = row[index]
        if field_name not in row_values or _clean_cell(value):
            row_values[field_name] = value

    return row_values


def _map_dense_row(row: list[Any], field_order: list[str]) -> dict[str, Any]:
    trimmed_row = _trim_edge_empty_cells(row)
    row_values = {}

    for index, field_name in enumerate(field_order):
        if index >= len(trimmed_row):
            break
        row_values[field_name] = trimmed_row[index]

    return row_values


def _field_order_from_map(column_map: dict[int, str | None]) -> list[str]:
    return [field_name for _, field_name in sorted(column_map.items()) if field_name is not None]


def _known_column_count(column_map: dict[int, str | None]) -> int:
    return sum(1 for field_name in column_map.values() if field_name is not None)


def _should_skip_transaction(transaction: dict) -> bool:
    description = _clean_cell(transaction.get("description"))
    if _is_subtotal_text(description):
        return True
    if clean_amount(transaction.get("debit")) == 0.0 and clean_amount(transaction.get("credit")) == 0.0 and not description:
        return True
    if not transaction.get("trans_date") and not description:
        return True

    return False


def _extract_metadata_field(text: str, metadata_key: str, platform: str) -> str | None:
    synonyms = METADATA_SYNONYMS[metadata_key]
    if metadata_key == "account_number" and str(platform).lower() == "palmpay":
        synonyms = ["phone number", *[synonym for synonym in synonyms if synonym != "phone number"]]

    if metadata_key == "period":
        return _extract_period_text(text, synonyms)

    if metadata_key in {"opening_balance", "closing_balance", "total_debit", "total_credit"}:
        return _extract_amount_after_any_label(text, synonyms)

    return _extract_text_after_any_label(text, synonyms, metadata_key)


def _extract_text_after_any_label(text: str, synonyms: list[str], metadata_key: str) -> str | None:
    sorted_synonyms = sorted(synonyms, key=len, reverse=True)
    stop_labels = _metadata_stop_labels(exclude=metadata_key)

    for line in _metadata_lines(text):
        for synonym in sorted_synonyms:
            match = re.search(rf"\b{re.escape(synonym)}\b\s*:?\s*(.+)$", line, re.IGNORECASE)
            if not match:
                continue

            value = _trim_at_stop_label(match.group(1), stop_labels)
            if value:
                return value

    return None


def _extract_amount_after_any_label(text: str, synonyms: list[str]) -> str | None:
    sorted_synonyms = sorted(synonyms, key=len, reverse=True)

    for line in _metadata_lines(text):
        for synonym in sorted_synonyms:
            match = re.search(rf"\b{re.escape(synonym)}\b\s*:?\s*(.+)?$", line, re.IGNORECASE)
            if not match:
                continue

            amount_match = MONEY_RE.search(match.group(1) or "")
            if amount_match:
                return amount_match.group(0)

    return None


def _extract_period_text(text: str, synonyms: list[str]) -> str | None:
    access_period = _extract_access_period_text(text)
    if access_period:
        return access_period

    date_range = _find_date_range(text)
    sorted_synonyms = sorted(synonyms, key=len, reverse=True)

    for line in _metadata_lines(text):
        for synonym in sorted_synonyms:
            if not re.search(rf"\b{re.escape(synonym)}\b", line, re.IGNORECASE):
                continue

            line_range = _find_date_range(line)
            if line_range:
                return line_range

            match = re.search(rf"\b{re.escape(synonym)}\b\s*:?\s*(.+)$", line, re.IGNORECASE)
            if match:
                return match.group(1).strip(" :-")

    return date_range


def _extract_access_period_text(text: str) -> str | None:
    lines = _metadata_lines(text)

    for index, line in enumerate(lines):
        if not re.search(r"\bsummary\b", line, re.IGNORECASE):
            continue

        start_match = re.search(
            r"\bsummary\s+(.+?)\s*-\s*(?:account\s+number|statement\s+period)\b",
            line,
            re.IGNORECASE,
        )
        if not start_match:
            continue

        period_end = None
        for candidate_line in lines[index : index + 4]:
            end_match = re.search(
                r"\bstatement\s+period\b\s*:?\s*(.+)$",
                candidate_line,
                re.IGNORECASE,
            )
            if end_match:
                period_end = end_match.group(1).strip(" :-")
                break

        if period_end:
            return f"{start_match.group(1).strip(' :-')} - {period_end}"

    return None


def _parse_period_range(period_text: str, platform: str | None = None) -> tuple[str | None, str | None]:
    parts = _find_date_range_parts(period_text)
    if not parts:
        parsed = _parse_period_date(period_text, platform)
        return _date_only(parsed), None

    return _date_only(_parse_period_date(parts[0], platform)), _date_only(_parse_period_date(parts[1], platform))


def _find_date_range(text: str) -> str | None:
    parts = _find_date_range_parts(text)
    if not parts:
        return None

    return f"{parts[0]} - {parts[1]}"


def _find_date_range_parts(text: str) -> tuple[str, str] | None:
    date_part = rf"(?:{DATE_TIME_PATTERN})"
    match = re.search(rf"({date_part})\s*(?:-|to|through|thru)\s*({date_part})", text, re.IGNORECASE)
    if not match:
        return None

    return match.group(1), match.group(2)


def _parse_period_date(raw_date: str, platform: str | None) -> str | None:
    text = _clean_cell(raw_date)
    if str(platform or "").lower() == "palmpay":
        for date_format in ("%m/%d/%Y", "%m/%d/%y"):
            try:
                return datetime.strptime(text, date_format).date().isoformat()
            except ValueError:
                continue

    return parse_flexible_date(text)


def _should_ignore_unparseable_date(raw_date: Any, cleaned_text: str) -> bool:
    raw_text = str(raw_date or "")
    normalized = cleaned_text.lower()

    if "\n" in raw_text or "\r" in raw_text:
        return True
    if len(cleaned_text) > 120:
        return True

    table_markers = ("posted date", "value date", "description", "debit", "credit", "balance")
    return sum(1 for marker in table_markers if marker in normalized) >= 2


def _metadata_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _metadata_stop_labels(exclude: str) -> list[str]:
    labels = []
    for key, synonyms in METADATA_SYNONYMS.items():
        if key == exclude:
            continue
        labels.extend(synonyms)
    labels.extend(["transaction date", "transaction detail", "money in", "money out", "transaction id"])
    return sorted(labels, key=len, reverse=True)


def _trim_at_stop_label(value: str, stop_labels: list[str]) -> str:
    trimmed = _clean_cell(value)
    for label in stop_labels:
        match = re.search(rf"\b{re.escape(label)}\b", trimmed, re.IGNORECASE)
        if match:
            trimmed = trimmed[: match.start()]
    return trimmed.strip(" :-")


def _tables_to_text(tables: Iterable[list[list[Any]]]) -> str:
    lines = []
    for table in tables:
        for row in table:
            row_text = " ".join(_clean_cell(value) for value in row if _clean_cell(value))
            if row_text:
                lines.append(row_text)
    return "\n".join(lines)


def _date_only(value: str | None) -> str | None:
    if not value:
        return None
    return value.split("T", 1)[0]


def _trans_datetime(value: str | None) -> str | None:
    if not value:
        return None
    if "T" in value:
        return value
    return f"{value}T00:00:00"


def _clean_ocr_lines(text: str) -> list[str]:
    lines = []

    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if len(line) < 10:
            continue
        if not re.search(r"[A-Za-z0-9]", line):
            continue
        if re.fullmatch(r"[\W_]+", line):
            continue
        lines.append(line)

    return lines


def _trim_edge_empty_cells(row: list[Any]) -> list[Any]:
    start = 0
    end = len(row)

    while start < end and not _clean_cell(row[start]):
        start += 1
    while end > start and not _clean_cell(row[end - 1]):
        end -= 1

    return row[start:end]


def _is_empty_row(row: Iterable[Any]) -> bool:
    return all(not _clean_cell(value) for value in row)


def _is_subtotal_text(text: str) -> bool:
    normalized = _clean_cell(text).lower()
    return any(marker in normalized for marker in SUBTOTAL_MARKERS)


def _is_amountish(value: Any) -> bool:
    text = _clean_cell(value)
    if text.lower() in NULL_AMOUNT_VALUES:
        return True
    return bool(MONEY_RE.fullmatch(text))


def _looks_like_credit(text: str) -> bool:
    return bool(re.search(r"\b(?:credit|cr|deposit|inflow|paid\s+in|money\s+in|transfer\s+from)\b", text, re.IGNORECASE))


def _extract_reference(text: str) -> str:
    matches = re.findall(r"\b[A-Za-z0-9][A-Za-z0-9_-]{8,}\b", text)
    return matches[-1] if matches else ""


def _matches_any_label(normalized_header: str, compact_header: str, synonyms: list[str]) -> bool:
    for synonym in synonyms:
        normalized_synonym = _normalize_label(synonym)
        compact_synonym = _compact_label(synonym)
        if normalized_header == normalized_synonym or compact_header == compact_synonym:
            return True
    return False


def _normalize_label(value: Any) -> str:
    return re.sub(r"\s+", " ", _clean_cell(value).lower()).strip()


def _compact_label(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", _normalize_label(value))


def _clean_cell(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, date):
        return value.isoformat()

    return re.sub(r"\s+", " ", str(value).replace("\n", " ")).strip()


# Backward-compatible private aliases for the OCR helpers.
def _parse_currency(value: Any) -> float:
    return clean_amount(value)


def _parse_date(value: Any) -> str | None:
    return _date_only(parse_flexible_date(value))


def _parse_trans_date(value: Any) -> str | None:
    return _trans_datetime(parse_flexible_date(value))
