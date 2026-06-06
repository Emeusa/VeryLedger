"""Statement platform detection helpers."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pdfplumber
import pytesseract
from openpyxl import load_workbook
from pdf2image import convert_from_path


logger = logging.getLogger(__name__)

EXCEL_FILE_TYPES = {"excel", "xlsx", "xlsm", "xltx", "xltm"}
PDF_FILE_TYPES = {"pdf", "text_pdf", "image_pdf", "pdf_text", "pdf_image"}
PLATFORM_DETECTION_MAX_PDF_PAGES = 2
OCR_DETECTION_MAX_PDF_PAGES = 2

FULL_TEXT_MATCHES = (
    ("palmpay", ("palmpay", "palmpay.com", "digital finance that fits your life")),
    ("opay", ("opay", "opay digital services", "opay.com")),
    ("moniepoint", ("moniepoint",)),
    ("kuda", ("kuda", "kuda.com")),
    ("nomba", ("nomba", "nomba.com")),
    ("gtbank", ("guaranty trust", "gtbank", "gtco", "gtbank.com")),
    ("zenith", ("zenith bank", "zenithbank.com")),
    ("access", ("access bank", "accessbankplc.com", "diamondxtra", "access bank plc")),
    ("firstbank", ("first bank", "firstbanknigeria", "firstbank")),
    ("uba", ("united bank for africa", "uba.com", " uba ")),
    ("wema", ("wema bank", "wemabank")),
    ("fcmb", ("fcmb", "first city monument")),
    ("union", ("union bank", "unionbankng")),
    ("sterling", ("sterling bank", "sterling.bank")),
    ("stanbic", ("stanbic ibtc", "stanbic")),
    ("ecobank", ("ecobank",)),
    ("fidelity", ("fidelity bank", "fidelitybank")),
    ("polaris", ("polaris bank", "polarisbank")),
)


@dataclass
class ExtractedContent:
    text: str
    headers: str


def detect_file_type(filepath: str) -> str:
    """Detect the broad statement file type used by the parser router."""
    suffix = Path(filepath).suffix.lower()

    if suffix in {".xlsx", ".xlsm", ".xltx", ".xltm"}:
        return "excel"

    if suffix == ".pdf":
        try:
            with pdfplumber.open(filepath) as pdf:
                if getattr(pdf, "is_encrypted", False):
                    raise ValueError("Password-protected PDFs are not supported")
                if not pdf.pages:
                    return "pdf_image"

                first_page_text = pdf.pages[0].extract_text() or ""
                return "pdf_text" if first_page_text.strip() else "pdf_image"
        except ValueError:
            raise
        except Exception:
            logger.info("PDF text inspection failed; defaulting to OCR path", exc_info=True)
            return "pdf_image"

    return "unknown"


def detect_platform(filepath: str, file_type: str) -> str:
    """Detect the platform or bank format for a statement file."""
    normalized_file_type = str(file_type or "").strip().lower()

    if normalized_file_type in EXCEL_FILE_TYPES:
        content = _extract_excel_content(filepath)
    elif normalized_file_type in PDF_FILE_TYPES:
        content = _extract_pdf_content(filepath, normalized_file_type)
    else:
        logger.info("Platform detection failed: unsupported file type %s", file_type)
        return "unknown"

    platform = _match_full_text(content.text)
    if platform != "unknown":
        _log_success("strategy_1_full_text", platform)
        return platform

    platform = _match_metadata_patterns(content.text)
    if platform != "unknown":
        _log_success("strategy_2_metadata", platform)
        return platform

    platform = _match_header_patterns(content.headers or content.text)
    if platform != "unknown":
        _log_success("strategy_3_headers", platform)
        return platform

    logger.info("Platform detection failed after all strategies")
    return "unknown"


def _extract_excel_content(filepath: str) -> ExtractedContent:
    workbook = load_workbook(filepath, read_only=True, data_only=True)

    try:
        worksheet = workbook.worksheets[0]
        values = []
        header_candidates = []

        for row in worksheet.iter_rows(values_only=True):
            row_values = [_text_value(value) for value in row if _text_value(value)]
            if not row_values:
                continue

            values.extend(row_values)
            if _row_looks_like_header(row_values):
                header_candidates.append(" ".join(row_values))
    finally:
        workbook.close()

    return ExtractedContent(
        text="\n".join(values),
        headers="\n".join(header_candidates),
    )


def _extract_pdf_content(filepath: str, file_type: str) -> ExtractedContent:
    text = ""
    headers = ""

    if file_type not in {"image_pdf", "pdf_image"}:
        text, headers = _extract_text_pdf_content(filepath)

    if text.strip() and file_type not in {"image_pdf", "pdf_image"}:
        return ExtractedContent(text=text, headers=headers)

    ocr_text = _extract_image_pdf_text(filepath)
    combined_text = "\n".join(part for part in (text, ocr_text) if part.strip())

    return ExtractedContent(text=combined_text, headers=headers)


def _extract_text_pdf_content(filepath: str) -> tuple[str, str]:
    page_texts = []
    header_rows = []

    with pdfplumber.open(filepath) as pdf:
        if getattr(pdf, "is_encrypted", False):
            raise ValueError("Password-protected PDFs are not supported")
        for page in pdf.pages[:PLATFORM_DETECTION_MAX_PDF_PAGES]:
            page_texts.append(page.extract_text() or "")

            for table in page.extract_tables() or []:
                if table:
                    header_rows.append(" ".join(_text_value(value) for value in table[0] if _text_value(value)))

    return "\n".join(page_texts), "\n".join(header_rows)


def _extract_image_pdf_text(filepath: str) -> str:
    pages = convert_from_path(
        filepath,
        first_page=1,
        last_page=OCR_DETECTION_MAX_PDF_PAGES,
    )
    return "\n".join(pytesseract.image_to_string(page) or "" for page in pages)


def _match_full_text(text: str) -> str:
    normalized_text = _normalize_text(text)
    best_platform = "unknown"
    best_score = 0

    for platform, identifiers in FULL_TEXT_MATCHES:
        score = sum(normalized_text.count(_normalize_text(identifier)) for identifier in identifiers)
        if score > best_score:
            best_platform = platform
            best_score = score

    return best_platform


def _match_metadata_patterns(text: str) -> str:
    normalized_text = _normalize_text(text)

    if _contains_all(normalized_text, ("total money in", "total money out")):
        return "palmpay"
    if _contains_all(normalized_text, ("money in (ngn)", "money out (ngn)")):
        return "palmpay"
    if "diamondxtra" in normalized_text:
        return "access"
    if _contains_all(normalized_text, ("total withdrawals", "total deposits", "cleared balance")):
        return "access"
    if _contains_any(normalized_text, ("wallet account", "opay payment gateway")):
        return "opay"

    return "unknown"


def _match_header_patterns(headers: str) -> str:
    normalized_headers = _normalize_text(headers)

    if _contains_all(normalized_headers, ("transaction detail", "money in", "money out")):
        return "palmpay"
    if _contains_all(normalized_headers, ("posted date", "debit (ngn)", "credit (ngn)")):
        return "access"

    return "unknown"


def _contains_any(text: str, identifiers: Iterable[str]) -> bool:
    return any(_normalize_text(identifier) in text for identifier in identifiers)


def _contains_all(text: str, identifiers: Iterable[str]) -> bool:
    return all(_normalize_text(identifier) in text for identifier in identifiers)


def _normalize_text(text: str) -> str:
    return f" {str(text or '').lower()} "


def _row_looks_like_header(row_values: list[str]) -> bool:
    normalized_row = _normalize_text(" ".join(row_values))
    header_words = (
        "date",
        "description",
        "narration",
        "details",
        "transaction detail",
        "debit",
        "credit",
        "money in",
        "money out",
        "balance",
        "reference",
        "transaction id",
    )
    return sum(1 for word in header_words if word in normalized_row) >= 2


def _text_value(value: object) -> str:
    if value is None:
        return ""

    return str(value).strip()


def _log_success(strategy: str, platform: str) -> None:
    logger.info("Platform detected by %s: %s", strategy, platform)
