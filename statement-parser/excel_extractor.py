"""Excel extraction helpers for bank statements."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from openpyxl import load_workbook


METADATA_LABELS = {
    "accountname": ("account_name", "text"),
    "accountnumber": ("account_number", "text"),
    "accounttype": ("account_type", "text"),
    "period": ("period", "period"),
    "openingbalance": ("opening_balance", "currency"),
    "closingbalance": ("closing_balance", "currency"),
    "totaldebit": ("total_debit", "currency"),
    "totalcredit": ("total_credit", "currency"),
    "debitcount": ("debit_count", "count"),
    "creditcount": ("credit_count", "count"),
}

DATE_PATTERN = r"\d{1,4}[/-]\d{1,2}[/-]\d{1,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}"


def extract_from_excel(filepath: str, platform: str) -> dict:
    """Extract metadata and transactions from an Excel statement."""
    workbook = load_workbook(filepath, read_only=True, data_only=True)

    try:
        metadata, transactions = _extract_workbook(workbook, platform)
    finally:
        workbook.close()

    return {
        "metadata": metadata,
        "transactions": transactions,
    }


def _extract_workbook(workbook: Any, platform: str) -> tuple[dict, list[dict]]:
    sections = []
    all_transactions = []
    aggregate_metadata = None

    for worksheet in workbook.worksheets:
        try:
            header_row_index, header_map = _find_header_row(worksheet)
        except ValueError:
            continue

        sheet_metadata = _extract_metadata(worksheet, platform)
        sheet_metadata["sheet_name"] = worksheet.title

        sheet_transactions = _extract_transactions(worksheet, header_row_index, header_map)
        for transaction in sheet_transactions:
            transaction["account_type"] = sheet_metadata.get("account_type", "")
            transaction["source_sheet"] = worksheet.title

        section = dict(sheet_metadata)
        section["transaction_count"] = len(sheet_transactions)
        sections.append(section)
        all_transactions.extend(sheet_transactions)

        if aggregate_metadata is None:
            aggregate_metadata = dict(sheet_metadata)

    if aggregate_metadata is None:
        raise ValueError("Could not find a transaction header row in any worksheet.")

    aggregate_metadata["platform"] = platform
    aggregate_metadata["sheet_count"] = len(sections)
    aggregate_metadata["transaction_count"] = len(all_transactions)
    aggregate_metadata["sections"] = sections

    return aggregate_metadata, all_transactions


def _extract_metadata(worksheet: Any, platform: str) -> dict:
    metadata = {"platform": platform}

    for row in worksheet.iter_rows(min_row=1, max_row=10, values_only=True):
        row_values = list(row)

        for index, value in enumerate(row_values):
            label_key = _normalized_key(value)
            if not label_key:
                continue

            for expected_label, (metadata_key, value_type) in METADATA_LABELS.items():
                if expected_label not in label_key or metadata_key in metadata:
                    continue

                adjacent_value = row_values[index + 1] if index + 1 < len(row_values) else None
                parsed_value = _parse_metadata_value(adjacent_value, value_type)

                if parsed_value is None:
                    continue

                if value_type == "period":
                    metadata[metadata_key] = _text_value(parsed_value)
                    period_start, period_end = _parse_period(parsed_value)
                    if period_start:
                        metadata["period_start"] = period_start
                    if period_end:
                        metadata["period_end"] = period_end
                else:
                    metadata[metadata_key] = parsed_value

                break

    return metadata


def _find_header_row(worksheet: Any) -> tuple[int, dict[str, int]]:
    for row_index, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
        header_map = _build_header_map(row)

        if "trans_date" in header_map and _has_transaction_columns(header_map):
            return row_index, header_map

    raise ValueError("Could not find the transaction header row in the Excel statement.")


def _build_header_map(row: tuple[Any, ...]) -> dict[str, int]:
    header_map: dict[str, int] = {}

    for index, value in enumerate(row):
        header_key = _header_key(value)
        if header_key and header_key not in header_map:
            header_map[header_key] = index

    return header_map


def _has_transaction_columns(header_map: dict[str, int]) -> bool:
    required_matches = {"description", "debit", "credit", "balance_after"}
    return bool(required_matches.intersection(header_map))


def _extract_transactions(
    worksheet: Any,
    header_row_index: int,
    header_map: dict[str, int],
) -> list[dict]:
    transactions = []

    for row in worksheet.iter_rows(min_row=header_row_index + 1, values_only=True):
        if _is_empty_row(row):
            break

        debit = _parse_currency(_row_value(row, header_map, "debit"))
        credit = _parse_currency(_row_value(row, header_map, "credit"))

        transactions.append(
            {
                "trans_date": _parse_trans_date(_row_value(row, header_map, "trans_date")),
                "value_date": _parse_date(_row_value(row, header_map, "value_date")),
                "description": _text_value(_row_value(row, header_map, "description")),
                "debit": debit,
                "credit": credit,
                "balance_after": _parse_currency(_row_value(row, header_map, "balance_after")),
                "direction": "credit" if credit > 0 else "debit",
                "channel": _text_value(_row_value(row, header_map, "channel")),
                "reference": _text_value(_row_value(row, header_map, "reference")),
            }
        )

    return transactions


def _parse_metadata_value(value: Any, value_type: str) -> Any:
    if value_type == "currency":
        return _parse_currency(value)
    if value_type == "count":
        return _parse_count(value)
    return value


def _parse_currency(value: Any) -> float:
    if value is None:
        return 0.0

    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()
    if not text or text == "--":
        return 0.0

    cleaned = (
        text.replace("\u20a6", "")
        .replace(",", "")
        .replace(" ", "")
        .replace("--", "0")
    )
    cleaned = re.sub(r"[^0-9.\-()]", "", cleaned)

    if not cleaned:
        return 0.0

    is_negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = cleaned.strip("()")

    try:
        amount = float(cleaned)
    except ValueError:
        return 0.0

    return -amount if is_negative else amount


def _parse_count(value: Any) -> int:
    if value is None:
        return 0

    if isinstance(value, (int, float)):
        return int(value)

    cleaned = re.sub(r"[^0-9\-]", "", str(value))
    if not cleaned:
        return 0

    return int(cleaned)


def _parse_period(value: Any) -> tuple[str | None, str | None]:
    text = _text_value(value)
    if not text:
        return None, None

    date_matches = re.findall(DATE_PATTERN, text)
    if len(date_matches) >= 2:
        return _parse_date(date_matches[0]), _parse_date(date_matches[1])

    parts = re.split(r"\s+(?:to|through|thru)\s+|\s+[-\u2013\u2014]\s+", text, maxsplit=1, flags=re.IGNORECASE)
    if len(parts) < 2:
        return _parse_date(text), None

    return _parse_date(parts[0]), _parse_date(parts[1])


def _parse_trans_date(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, date):
        return datetime(value.year, value.month, value.day).isoformat()

    text = str(value).strip()
    if not text or text == "--":
        return None

    text = re.sub(r"\s+", " ", text)
    try:
        return datetime.strptime(text, "%d %b %Y %H:%M:%S").isoformat()
    except ValueError:
        parsed_date = _parse_date(value)
        if parsed_date:
            return f"{parsed_date}T00:00:00"

    return None


def _parse_date(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        return value.date().isoformat()

    if isinstance(value, date):
        return value.isoformat()

    text = str(value).strip()
    if not text or text == "--":
        return None

    text = re.sub(r"\s+", " ", text)
    text_without_time = text.split(" ")[0]

    for candidate in (text, text_without_time):
        parsed = _parse_date_with_formats(candidate)
        if parsed:
            return parsed

    match = re.search(DATE_PATTERN, text)
    if match:
        return _parse_date_with_formats(match.group(0))

    return None


def _parse_date_with_formats(value: str) -> str | None:
    formats = (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%m/%d/%Y",
        "%m-%d-%Y",
        "%d/%m/%y",
        "%d-%m-%y",
        "%m/%d/%y",
        "%m-%d-%y",
        "%d %b %Y",
        "%d %B %Y",
        "%d %b %y",
        "%d %B %y",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
        "%m-%d-%Y %H:%M:%S",
        "%d %b %Y %H:%M:%S",
        "%d %B %Y %H:%M:%S",
        "%d %b %y %H:%M:%S",
        "%d %B %y %H:%M:%S",
    )

    for date_format in formats:
        try:
            return datetime.strptime(value, date_format).date().isoformat()
        except ValueError:
            continue

    return None


def _header_key(value: Any) -> str | None:
    normalized = _normalized_key(value)

    if normalized in {"transdate", "transactiondate", "date"}:
        return "trans_date"
    if normalized == "valuedate":
        return "value_date"
    if "description" in normalized or "narration" in normalized:
        return "description"
    if normalized.startswith("debit"):
        return "debit"
    if normalized.startswith("credit"):
        return "credit"
    if "balanceafter" in normalized or ("balance" in normalized and "after" in normalized):
        return "balance_after"
    if "channel" in normalized:
        return "channel"
    if "transactionreference" in normalized or normalized in {"reference", "ref"}:
        return "reference"

    return None


def _normalized_key(value: Any) -> str:
    if value is None:
        return ""

    text = str(value).strip().lower()
    return re.sub(r"[^a-z0-9]", "", text)


def _text_value(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, datetime):
        return value.date().isoformat()

    if isinstance(value, date):
        return value.isoformat()

    if isinstance(value, float) and value.is_integer():
        return str(int(value))

    return str(value).strip()


def _row_value(row: tuple[Any, ...], header_map: dict[str, int], key: str) -> Any:
    index = header_map.get(key)
    if index is None or index >= len(row):
        return None

    return row[index]


def _is_empty_row(row: tuple[Any, ...]) -> bool:
    return all(value is None or str(value).strip() == "" for value in row)
