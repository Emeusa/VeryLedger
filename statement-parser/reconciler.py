"""Transaction reconciliation helpers."""

from __future__ import annotations

import re
from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from statistics import median
from typing import Any


TOLERANCE = Decimal("0.05")
KOBO = Decimal("0.01")
DISPLAY_NOTE = "This transaction was reversed and excluded from totals"
BETTING_KEYWORDS = ("betting", "betking", "bet9ja", "sportybet", "sporty")
REVERSAL_KEYWORDS = ("reversal", "reverse", "refund", "failed", "return", "rvs", "rev")
PDF_REVIEW_THRESHOLD_PERCENTAGE = 20.0


def classify_platform_type(platform: str) -> str:
    FINTECH_PLATFORMS = ["opay", "palmpay", "kuda", "moniepoint", "nomba"]
    TRADITIONAL_BANKS = [
        "access",
        "gtbank",
        "zenith",
        "firstbank",
        "uba",
        "wema",
        "fcmb",
        "union",
        "sterling",
        "stanbic",
        "ecobank",
        "fidelity",
        "polaris",
    ]

    normalized_platform = str(platform or "").strip().lower()
    if normalized_platform in FINTECH_PLATFORMS:
        return "fintech"
    if normalized_platform in TRADITIONAL_BANKS:
        return "traditional"
    return "unknown"


def reconcile(metadata: dict, transactions: list[dict], platform: str | None = None) -> dict:
    """Run reconciliation checks and return a complete report."""
    checked_transactions, reversal_pairs = detect_reversals(metadata, transactions)
    _mark_transactions_for_pdf_review(checked_transactions)

    platform_name = str(platform or metadata.get("platform") or "unknown").strip().lower()
    platform_type = classify_platform_type(platform_name)
    balance_check_available = _balance_check_available(metadata)
    raw_credit = _sum_money(transactions, "credit")
    raw_debit = _sum_money(transactions, "debit")
    opening_balance = _money(metadata.get("opening_balance"))
    closing_balance = _money(metadata.get("closing_balance"))
    metadata_credit = _money(metadata.get("total_credit"))
    metadata_debit = _money(metadata.get("total_debit"))

    if balance_check_available:
        computed_closing = opening_balance + raw_credit - raw_debit
        discrepancy = abs(computed_closing - closing_balance)
        balance_reconciles = _within_tolerance(computed_closing, closing_balance)
    else:
        computed_closing = None
        discrepancy = None
        balance_reconciles = False

    adjusted_totals = compute_adjusted_totals(checked_transactions)
    adjusted_credit = _money(adjusted_totals["adjusted_total_credit"])
    adjusted_debit = _money(adjusted_totals["adjusted_total_debit"])
    if balance_check_available:
        adjusted_closing = opening_balance + adjusted_credit - adjusted_debit
        adjusted_discrepancy = abs(adjusted_closing - closing_balance)
        adjusted_balance_reconciles = _within_tolerance(adjusted_closing, closing_balance)
    else:
        adjusted_closing = None
        adjusted_discrepancy = None
        adjusted_balance_reconciles = False

    credit_count = sum(1 for transaction in transactions if transaction.get("direction") == "credit")
    debit_count = sum(1 for transaction in transactions if transaction.get("direction") == "debit")
    metadata_credit_count = int(metadata.get("credit_count") or 0)
    metadata_debit_count = int(metadata.get("debit_count") or 0)

    sequential_result = _check_sequential_balance(transactions)
    duplicate_pairs = _detect_duplicates(transactions)
    community_collections = _detect_community_collections(transactions)
    betting_result = _compute_betting_position(transactions)
    amount_sources = _count_amount_sources(checked_transactions)
    pdf_extraction_quality = _build_pdf_extraction_quality(
        amount_sources,
        len(checked_transactions),
    )

    warnings = _build_warnings(
        reversal_pairs,
        credit_count,
        debit_count,
        metadata_credit_count,
        metadata_debit_count,
        sequential_result,
        duplicate_pairs,
        community_collections,
    )
    if pdf_extraction_quality["needs_review"]:
        warnings.append("PDF table extraction quality is low \u2014 review flagged transactions")
    errors = []

    adjusted_credit_match = _within_tolerance(adjusted_credit, metadata_credit)
    adjusted_debit_match = _within_tolerance(adjusted_debit, metadata_debit)
    uses_adjusted_closing = (
        balance_check_available
        and adjusted_balance_reconciles
        and not balance_reconciles
    )
    effective_credit = adjusted_credit if uses_adjusted_closing else raw_credit
    effective_debit = adjusted_debit if uses_adjusted_closing else raw_debit
    effective_closing = adjusted_closing if uses_adjusted_closing else computed_closing
    effective_discrepancy = adjusted_discrepancy if uses_adjusted_closing else discrepancy
    closing_balance_reconciles = (
        balance_check_available
        and (balance_reconciles or adjusted_balance_reconciles)
    )

    credit_total_match = _within_tolerance(effective_credit, metadata_credit)
    debit_total_match = _within_tolerance(effective_debit, metadata_debit)
    header_totals_match = credit_total_match and debit_total_match
    credit_variance = abs(effective_credit - metadata_credit)
    debit_variance = abs(effective_debit - metadata_debit)

    overall_status, status_detail = _build_status(
        balance_check_available,
        closing_balance_reconciles,
        header_totals_match,
        platform_type,
        credit_variance,
        debit_variance,
    )
    if overall_status == "FAIL":
        errors.append(status_detail)

    return {
        "overall_status": overall_status,
        "status_detail": status_detail,
        "platform_type": platform_type,
        "balance_check_available": balance_check_available,
        "closing_balance_reconciles": closing_balance_reconciles,
        "closing_balance_computed": _optional_to_float(effective_closing),
        "closing_balance_stated": _optional_to_float(closing_balance if balance_check_available else None),
        "closing_balance_difference": _optional_to_float(effective_discrepancy),
        "header_totals_match": header_totals_match,
        "credit_total_match": credit_total_match,
        "debit_total_match": debit_total_match,
        "credit_variance": _to_float(credit_variance),
        "debit_variance": _to_float(debit_variance),
        "balance_reconciles": balance_reconciles,
        "discrepancy": _optional_to_float(discrepancy),
        "adjusted_balance_reconciles": adjusted_balance_reconciles,
        "adjusted_discrepancy": _optional_to_float(adjusted_discrepancy),
        "raw_totals": {
            "parsed_credit_sum": _to_float(raw_credit),
            "parsed_debit_sum": _to_float(raw_debit),
            "total_credit": _to_float(raw_credit),
            "total_debit": _to_float(raw_debit),
            "computed_closing_balance": _optional_to_float(computed_closing),
            "metadata_total_credit": _to_float(metadata_credit),
            "metadata_total_debit": _to_float(metadata_debit),
            "metadata_closing_balance": _optional_to_float(closing_balance if balance_check_available else None),
        },
        "adjusted_totals": {
            **adjusted_totals,
            "adjusted_closing_balance": _optional_to_float(adjusted_closing),
            "metadata_total_credit": _to_float(metadata_credit),
            "metadata_total_debit": _to_float(metadata_debit),
            "metadata_closing_balance": _optional_to_float(closing_balance if balance_check_available else None),
            "credit_total_match": adjusted_credit_match,
            "debit_total_match": adjusted_debit_match,
        },
        "credit_count_match": credit_count == metadata_credit_count,
        "debit_count_match": debit_count == metadata_debit_count,
        "count_discrepancy": {
            "credit": credit_count - metadata_credit_count,
            "debit": debit_count - metadata_debit_count,
        },
        "sequential_integrity": sequential_result["sequential_integrity"],
        "broken_rows": sequential_result["broken_rows"],
        "duplicates_found": bool(duplicate_pairs),
        "duplicate_pairs": duplicate_pairs,
        "reversals_found": bool(reversal_pairs),
        "reversal_pairs": reversal_pairs,
        "community_collections": community_collections,
        "total_staked": betting_result["total_staked"],
        "total_returned": betting_result["total_returned"],
        "net_betting_position": betting_result["net_betting_position"],
        "amount_sources": amount_sources,
        "pdf_extraction_quality": pdf_extraction_quality,
        "warnings": warnings,
        "errors": errors,
        "transactions": checked_transactions,
    }


def detect_reversals(metadata: dict, transactions: list[dict]) -> tuple[list[dict], list[dict]]:
    """Flag reversal transactions and return reversal summaries."""
    checked_transactions = deepcopy(transactions)
    reversal_pairs: list[dict] = []

    _mark_debit_credit_reversal_pairs(checked_transactions, reversal_pairs)
    _mark_statement_excluded_debits(metadata, checked_transactions, reversal_pairs)

    return checked_transactions, reversal_pairs


def compute_adjusted_totals(transactions: list[dict]) -> dict:
    """Compute totals excluding transactions flagged as reversals."""
    included = [transaction for transaction in transactions if not transaction.get("is_reversal")]
    reversed_transactions = [transaction for transaction in transactions if transaction.get("is_reversal")]

    adjusted_total_credit = _sum_money(included, "credit")
    adjusted_total_debit = _sum_money(included, "debit")
    reversed_credit_excluded = _sum_money(reversed_transactions, "credit")
    reversed_debit_excluded = _sum_money(reversed_transactions, "debit")

    return {
        "adjusted_total_credit": _to_float(adjusted_total_credit),
        "adjusted_total_debit": _to_float(adjusted_total_debit),
        "reversed_amount_excluded": _to_float(reversed_credit_excluded + reversed_debit_excluded),
        "reversed_credit_excluded": _to_float(reversed_credit_excluded),
        "reversed_debit_excluded": _to_float(reversed_debit_excluded),
    }


def _balance_check_available(metadata: dict) -> bool:
    return (
        _metadata_value_present(metadata, "opening_balance")
        and _metadata_value_present(metadata, "closing_balance")
    )


def _metadata_value_present(metadata: dict, key: str) -> bool:
    if key not in metadata:
        return False

    value = metadata.get(key)
    if value is None:
        return False

    if isinstance(value, str):
        return bool(value.strip())

    return True


def _build_status(
    balance_check_available: bool,
    closing_balance_reconciles: bool,
    header_totals_match: bool,
    platform_type: str,
    credit_variance: Decimal,
    debit_variance: Decimal,
) -> tuple[str, str]:
    if not balance_check_available:
        if header_totals_match:
            return (
                "PASS_WITH_WARNINGS",
                "Balance check unavailable because opening/closing balance is missing; header totals match.",
            )
        return (
            "FAIL",
            "Balance check unavailable because opening/closing balance is missing; header totals do not match.",
        )

    if not closing_balance_reconciles:
        return "FAIL", "Closing balance does not reconcile. Parser may have missed transactions."

    if header_totals_match:
        return "PASS", "All checks passed"

    if platform_type == "traditional":
        return (
            "PASS",
            "Closing balance reconciles perfectly. "
            "Header totals differ from row sums \u2014 "
            "expected behaviour for traditional banks which exclude "
            "system entries and apply internal netting to summary figures. "
            f"Credit variance: {_format_money(credit_variance)}. "
            f"Debit variance: {_format_money(debit_variance)}.",
        )

    return (
        "PASS_WITH_WARNINGS",
        "Closing balance reconciles but header totals do not match row sums. "
        "Investigate reversal or adjustment transactions.",
    )


def _count_amount_sources(transactions: list[dict]) -> dict:
    counts = {
        "parsed_columns": 0,
        "balance_delta": 0,
        "balance_delta_corrected": 0,
    }

    for transaction in transactions:
        source = transaction.get("amount_source") or "parsed_columns"
        if source not in counts:
            source = "parsed_columns"
        counts[source] += 1

    return counts


def _has_low_pdf_extraction_quality(amount_sources: dict, transaction_count: int) -> bool:
    return _build_pdf_extraction_quality(amount_sources, transaction_count)["needs_review"]


def _build_pdf_extraction_quality(amount_sources: dict, transaction_count: int) -> dict:
    flagged_transactions = (
        amount_sources.get("balance_delta", 0)
        + amount_sources.get("balance_delta_corrected", 0)
    )
    raw_flagged_percentage = (
        flagged_transactions / transaction_count * 100
        if transaction_count > 0
        else 0.0
    )
    flagged_percentage = round(raw_flagged_percentage, 2)

    return {
        "total_transactions": transaction_count,
        "parsed_columns": amount_sources.get("parsed_columns", 0),
        "balance_delta": amount_sources.get("balance_delta", 0),
        "balance_delta_corrected": amount_sources.get("balance_delta_corrected", 0),
        "flagged_transactions": flagged_transactions,
        "flagged_percentage": flagged_percentage,
        "needs_review": raw_flagged_percentage > PDF_REVIEW_THRESHOLD_PERCENTAGE,
        "review_threshold_percentage": PDF_REVIEW_THRESHOLD_PERCENTAGE,
    }


def _mark_transactions_for_pdf_review(transactions: list[dict]) -> None:
    for transaction in transactions:
        source = transaction.get("amount_source") or "parsed_columns"
        if source == "balance_delta":
            transaction["requires_review"] = True
            transaction["review_reason"] = "Amount was derived from running balance"
        elif source == "balance_delta_corrected":
            transaction["requires_review"] = True
            transaction["review_reason"] = "Parsed amount contradicted running balance and was corrected"


def reconcile_transactions(source_transactions: list[dict], target_transactions: list[dict]) -> list[dict]:
    """Compatibility helper for matching transactions by reference."""
    target_by_reference = {
        transaction.get("reference"): transaction
        for transaction in target_transactions
        if transaction.get("reference")
    }
    reconciled = []

    for source in source_transactions:
        reference = source.get("reference")
        match = target_by_reference.get(reference)
        item = dict(source)
        item["matched"] = match is not None
        if match is not None:
            item["matched_transaction"] = dict(match)
        reconciled.append(item)

    return reconciled


def _mark_debit_credit_reversal_pairs(transactions: list[dict], reversal_pairs: list[dict]) -> None:
    dated = _dated_transactions(transactions)

    for debit_position, debit in dated:
        if debit.get("is_reversal") or debit.get("direction") != "debit":
            continue

        debit_amount = _money(debit.get("debit"))
        if debit_amount <= 0:
            continue

        debit_date = _parse_datetime(debit.get("trans_date"))
        debit_counterparty = _extract_counterparty(debit.get("description", ""))
        if debit_date is None or not debit_counterparty:
            continue

        for credit_position, credit in dated:
            if credit_position <= debit_position:
                continue
            if credit.get("is_reversal") or credit.get("direction") != "credit":
                continue

            credit_date = _parse_datetime(credit.get("trans_date"))
            if credit_date is None:
                continue

            time_delta = credit_date - debit_date
            if time_delta < timedelta(0):
                continue
            if time_delta > timedelta(hours=48):
                break

            if _money(credit.get("credit")) != debit_amount:
                continue
            if _extract_counterparty(credit.get("description", "")) != debit_counterparty:
                continue
            if not (
                _description_has_reversal_keyword(credit.get("description", ""))
                or _pair_balance_indicates_reversal(dated, debit_position, credit_position)
            ):
                continue

            _flag_reversal(
                debit,
                "debit_credit_pair",
                [credit.get("reference", "")],
            )
            _flag_reversal(
                credit,
                "debit_credit_pair",
                [debit.get("reference", "")],
            )
            reversal_pairs.append(
                {
                    "debit_ref": debit.get("reference", ""),
                    "credit_ref": credit.get("reference", ""),
                    "amount": _to_float(debit_amount),
                    "debit_date": debit.get("trans_date"),
                    "credit_date": credit.get("trans_date"),
                    "description": debit.get("description", ""),
                    "reversal_type": "debit_credit_pair",
                    "row_index": debit_position,
                }
            )
            break


def _mark_statement_excluded_debits(
    metadata: dict,
    transactions: list[dict],
    reversal_pairs: list[dict],
) -> None:
    raw_debit = _sum_money(transactions, "debit")
    metadata_debit = _money(metadata.get("total_debit"))
    excess_debit = raw_debit - metadata_debit

    if excess_debit <= TOLERANCE:
        return

    dated = _dated_transactions(transactions)

    for sorted_position in range(1, len(dated) - 1):
        original_index, transaction = dated[sorted_position]
        if transaction.get("is_reversal") or transaction.get("direction") != "debit":
            continue

        debit_amount = _money(transaction.get("debit"))
        if not _within_tolerance(debit_amount, excess_debit):
            continue

        previous_transaction = dated[sorted_position - 1][1]
        next_transaction = dated[sorted_position + 1][1]

        previous_balance = _money(previous_transaction.get("balance_after"))
        actual_balance = _money(transaction.get("balance_after"))
        expected_balance = previous_balance + _money(transaction.get("credit")) - debit_amount
        next_actual_balance = _money(next_transaction.get("balance_after"))
        next_expected_if_skipped = (
            previous_balance
            + _money(next_transaction.get("credit"))
            - _money(next_transaction.get("debit"))
        )
        next_expected_from_actual = (
            actual_balance
            + _money(next_transaction.get("credit"))
            - _money(next_transaction.get("debit"))
        )

        current_breaks = not _within_tolerance(expected_balance, actual_balance)
        next_resumes_if_skipped = _within_tolerance(next_expected_if_skipped, next_actual_balance)
        next_breaks_from_actual = not _within_tolerance(next_expected_from_actual, next_actual_balance)

        if not (current_breaks and next_resumes_if_skipped and next_breaks_from_actual):
            continue

        _flag_reversal(transaction, "statement_excluded_debit", [])
        reversal_pairs.append(
            {
                "debit_ref": transaction.get("reference", ""),
                "credit_ref": None,
                "amount": _to_float(debit_amount),
                "debit_date": transaction.get("trans_date"),
                "credit_date": None,
                "description": transaction.get("description", ""),
                "reversal_type": "statement_excluded_debit",
                "row_index": original_index,
            }
        )
        return


def _pair_balance_indicates_reversal(
    dated_transactions: list[tuple[int, dict]],
    debit_position: int,
    credit_position: int,
) -> bool:
    if debit_position <= 0:
        return False

    previous_balance = _money(dated_transactions[debit_position - 1][1].get("balance_after"))
    debit_transaction = dated_transactions[debit_position][1]
    credit_transaction = dated_transactions[credit_position][1]
    debit_balance = _money(debit_transaction.get("balance_after"))
    credit_balance = _money(credit_transaction.get("balance_after"))

    if _within_tolerance(credit_balance, previous_balance):
        return True

    return credit_position == debit_position + 1 and _within_tolerance(debit_balance, Decimal("0.00"))


def _check_sequential_balance(transactions: list[dict]) -> dict:
    dated = _dated_transactions(transactions)
    broken_rows = []

    for index in range(1, len(dated)):
        original_index, transaction = dated[index]
        previous_transaction = dated[index - 1][1]
        expected_balance = (
            _money(previous_transaction.get("balance_after"))
            + _money(transaction.get("credit"))
            - _money(transaction.get("debit"))
        )
        actual_balance = _money(transaction.get("balance_after"))
        discrepancy = abs(expected_balance - actual_balance)

        if discrepancy > TOLERANCE:
            broken_rows.append(
                {
                    "row_index": original_index,
                    "reference": transaction.get("reference", ""),
                    "trans_date": transaction.get("trans_date"),
                    "description": transaction.get("description", ""),
                    "expected_balance_after": _to_float(expected_balance),
                    "actual_balance_after": _to_float(actual_balance),
                    "discrepancy": _to_float(discrepancy),
                }
            )

    return {
        "sequential_integrity": not broken_rows,
        "broken_rows": broken_rows,
    }


def _detect_duplicates(transactions: list[dict]) -> list[dict]:
    duplicate_pairs = []
    seen_references: dict[str, int] = {}

    for index, transaction in enumerate(transactions):
        reference = transaction.get("reference")
        if reference:
            previous_index = seen_references.get(reference)
            if previous_index is not None:
                duplicate_pairs.append(
                    {
                        "type": "duplicate_reference",
                        "first_index": previous_index,
                        "second_index": index,
                        "reference": reference,
                    }
                )
            else:
                seen_references[reference] = index

    dated = _dated_transactions(transactions)
    for position, (left_index, left) in enumerate(dated):
        left_date = _parse_datetime(left.get("trans_date"))
        if left_date is None:
            continue

        left_key = _duplicate_key(left)
        if left_key is None:
            continue

        for right_index, right in dated[position + 1 :]:
            right_date = _parse_datetime(right.get("trans_date"))
            if right_date is None:
                continue
            if right_date - left_date > timedelta(seconds=60):
                break
            if _duplicate_key(right) != left_key:
                continue

            duplicate_pairs.append(
                {
                    "type": "near_duplicate",
                    "first_index": left_index,
                    "second_index": right_index,
                    "amount": _to_float(left_key[0]),
                    "direction": left_key[1],
                    "counterparty": left_key[2],
                    "time_delta_seconds": int((right_date - left_date).total_seconds()),
                }
            )

    return duplicate_pairs


def _detect_community_collections(transactions: list[dict]) -> list[dict]:
    credits = [
        (index, transaction)
        for index, transaction in _dated_transactions(transactions)
        if transaction.get("direction") == "credit" and _money(transaction.get("credit")) > 0
    ]
    groups = []
    seen_groups = set()

    for window_hours in (24, 48, 72):
        for start_position, (start_index, start_transaction) in enumerate(credits):
            start_date = _parse_datetime(start_transaction.get("trans_date"))
            if start_date is None:
                continue

            window_transactions = []
            for index, transaction in credits[start_position:]:
                trans_date = _parse_datetime(transaction.get("trans_date"))
                if trans_date is None:
                    continue
                if trans_date - start_date > timedelta(hours=window_hours):
                    break
                window_transactions.append((index, transaction))

            if len(window_transactions) < 5:
                continue

            for group in _similar_amount_groups(window_transactions):
                counterparties = {
                    _extract_counterparty(transaction.get("description", ""))
                    for _, transaction in group
                }
                counterparties.discard("")
                if len(counterparties) < 5:
                    continue

                references = tuple(sorted(transaction.get("reference", "") for _, transaction in group))
                group_key = (window_hours, references)
                if group_key in seen_groups:
                    continue
                seen_groups.add(group_key)

                amounts = [_money(transaction.get("credit")) for _, transaction in group]
                groups.append(
                    {
                        "window_hours": window_hours,
                        "start_date": group[0][1].get("trans_date"),
                        "end_date": group[-1][1].get("trans_date"),
                        "transaction_count": len(group),
                        "counterparty_count": len(counterparties),
                        "min_amount": _to_float(min(amounts)),
                        "max_amount": _to_float(max(amounts)),
                        "transactions": [
                            {
                                "row_index": index,
                                "reference": transaction.get("reference", ""),
                                "trans_date": transaction.get("trans_date"),
                                "counterparty": _extract_counterparty(transaction.get("description", "")),
                                "amount": _to_float(_money(transaction.get("credit"))),
                            }
                            for index, transaction in group
                        ],
                    }
                )

    return groups


def _compute_betting_position(transactions: list[dict]) -> dict:
    betting_transactions = [
        transaction
        for transaction in transactions
        if _is_betting_description(transaction.get("description", ""))
    ]
    total_staked = sum(
        (_money(transaction.get("debit")) for transaction in betting_transactions),
        Decimal("0.00"),
    )
    total_returned = sum(
        (_money(transaction.get("credit")) for transaction in betting_transactions),
        Decimal("0.00"),
    )

    return {
        "total_staked": _to_float(total_staked),
        "total_returned": _to_float(total_returned),
        "net_betting_position": _to_float(total_returned - total_staked),
    }


def _build_warnings(
    reversal_pairs: list[dict],
    credit_count: int,
    debit_count: int,
    metadata_credit_count: int,
    metadata_debit_count: int,
    sequential_result: dict,
    duplicate_pairs: list[dict],
    community_collections: list[dict],
) -> list[str]:
    warnings = []

    for reversal in reversal_pairs:
        warnings.append(
            "Reversed transaction excluded from totals: "
            f"\u20a6{_format_money(_money(reversal['amount']))} "
            f"on {reversal.get('debit_date')} \u2014 {reversal.get('description', '')}"
        )

    if credit_count != metadata_credit_count:
        warnings.append(
            f"Credit count mismatch: parsed {credit_count}, statement {metadata_credit_count}."
        )
    if debit_count != metadata_debit_count:
        warnings.append(
            f"Debit count mismatch: parsed {debit_count}, statement {metadata_debit_count}."
        )
    if not sequential_result["sequential_integrity"]:
        warnings.append(
            f"Sequential balance breaks found: {len(sequential_result['broken_rows'])}."
        )
    if duplicate_pairs:
        warnings.append(f"Potential duplicate transactions found: {len(duplicate_pairs)}.")
    if community_collections:
        warnings.append(f"Possible community collection groups found: {len(community_collections)}.")

    return warnings


def _similar_amount_groups(window_transactions: list[tuple[int, dict]]) -> list[list[tuple[int, dict]]]:
    amounts = [_money(transaction.get("credit")) for _, transaction in window_transactions]
    if not amounts:
        return []

    representative = median(amounts)
    if representative <= 0:
        return []

    threshold = representative * Decimal("0.10")
    group = [
        (index, transaction)
        for index, transaction in window_transactions
        if abs(_money(transaction.get("credit")) - representative) <= threshold
    ]

    return [group] if len(group) >= 5 else []


def _duplicate_key(transaction: dict) -> tuple[Decimal, str, str] | None:
    direction = transaction.get("direction")
    amount = _money(transaction.get("credit" if direction == "credit" else "debit"))
    counterparty = _extract_counterparty(transaction.get("description", ""))

    if amount <= 0 or not direction or not counterparty:
        return None

    return amount, direction, counterparty


def _flag_reversal(transaction: dict, reversal_type: str, pair_refs: list[str]) -> None:
    transaction["is_reversal"] = True
    transaction["reversal_type"] = reversal_type
    transaction["display_note"] = DISPLAY_NOTE
    transaction["reversal_pair_ref"] = [reference for reference in pair_refs if reference]


def _dated_transactions(transactions: list[dict]) -> list[tuple[int, dict]]:
    return sorted(
        enumerate(transactions),
        key=lambda item: (_parse_datetime(item[1].get("trans_date")) or datetime.min, item[0]),
    )


def _extract_counterparty(description: str) -> str:
    text = re.sub(r"\s+", " ", str(description or "")).strip()
    if not text:
        return ""

    lowered = text.lower()
    if lowered.startswith("transfer to "):
        text = text[len("transfer to ") :]
    elif lowered.startswith("transfer from "):
        text = text[len("transfer from ") :]

    parts = [part.strip() for part in text.split("|") if part.strip()]
    if not parts:
        return _normalize_counterparty(text)

    first = parts[0]
    if first.lower() == "betting" and len(parts) >= 3:
        return _normalize_counterparty(parts[2])

    return _normalize_counterparty(first)


def _normalize_counterparty(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _is_betting_description(description: str) -> bool:
    lowered = str(description or "").lower()
    return any(keyword in lowered for keyword in BETTING_KEYWORDS)


def _description_has_reversal_keyword(description: str) -> bool:
    lowered = str(description or "").lower()
    return any(keyword in lowered for keyword in REVERSAL_KEYWORDS)


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value

    text = str(value).strip()
    if not text:
        return None

    formats = (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%d %b %Y %H:%M:%S",
        "%d %b %Y",
        "%d %B %Y %H:%M:%S",
        "%d %B %Y",
    )
    for date_format in formats:
        try:
            return datetime.strptime(text, date_format)
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _sum_money(transactions: list[dict], key: str) -> Decimal:
    return sum((_money(transaction.get(key)) for transaction in transactions), Decimal("0.00"))


def _money(value: Any) -> Decimal:
    if value is None:
        return Decimal("0.00")

    text = str(value).strip()
    if not text or text == "--":
        return Decimal("0.00")

    cleaned = text.replace("\u20a6", "").replace(",", "").replace(" ", "")
    cleaned = re.sub(r"[^0-9.\-()]", "", cleaned)
    if not cleaned:
        return Decimal("0.00")

    is_negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = cleaned.strip("()")

    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return Decimal("0.00")

    if is_negative:
        amount = -amount

    return amount.quantize(KOBO, rounding=ROUND_HALF_UP)


def _within_tolerance(left: Decimal, right: Decimal) -> bool:
    return abs(left - right) <= TOLERANCE


def _to_float(value: Decimal | int | float) -> float:
    return float(_money(value))


def _optional_to_float(value: Decimal | int | float | None) -> float | None:
    if value is None:
        return None
    return _to_float(value)


def _format_money(value: Decimal) -> str:
    return f"{_to_float(value):,.2f}"
