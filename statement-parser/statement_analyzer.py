"""Business-facing analysis helpers for parsed statement output."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


HIGH_BETTING_RATIO = 0.20
HEAVY_CASH_WITHDRAWAL_RATIO = 0.30
HIGH_UNCLASSIFIED_RATE = 10.0


def analyze_statement(parsed_output: dict) -> dict:
    """Build a compact, JSON-safe behavior report from parser output."""
    parsed_output = parsed_output if isinstance(parsed_output, dict) else {}
    metadata = _dict_value(parsed_output.get("metadata"))
    transactions = _list_of_dicts(parsed_output.get("transactions"))
    reconciliation = _dict_value(parsed_output.get("reconciliation"))
    summary = _dict_value(parsed_output.get("summary"))
    cash_flow_report = _dict_value(parsed_output.get("cash_flow_statement"))

    cashflow = _build_cashflow(transactions, cash_flow_report)
    betting = _build_betting(transactions, cash_flow_report)
    loans = _build_loans(transactions, cash_flow_report)
    savings = _build_savings(transactions, cash_flow_report)
    cash_withdrawals = _build_cash_withdrawals(transactions, cash_flow_report)
    bank_charges = _build_bank_charges(transactions)
    reversals = _build_reversals(transactions, cash_flow_report)
    quality = _build_quality(reconciliation, summary, transactions)

    report = {
        "metadata": {
            "platform": _string_value(metadata.get("platform")),
            "account_number": _optional_string(metadata.get("account_number")),
            "period_start": _optional_string(metadata.get("period_start")),
            "period_end": _optional_string(metadata.get("period_end")),
        },
        "cashflow": cashflow,
        "income_sources": _top_income_sources(transactions),
        "expense_categories": _expense_categories(transactions),
        "betting": betting,
        "loans": loans,
        "savings": savings,
        "cash_withdrawals": cash_withdrawals,
        "bank_charges": bank_charges,
        "reversals": reversals,
        "quality": quality,
        "risk_flags": [],
    }
    report["risk_flags"] = _build_risk_flags(
        cashflow,
        betting,
        cash_withdrawals,
        reversals,
        quality,
    )

    return report


def _build_cashflow(transactions: list[dict], cash_flow_report: dict | None = None) -> dict:
    operating = _dict_value(cash_flow_report.get("operating") if cash_flow_report else None)
    counts = _dict_value(cash_flow_report.get("transaction_counts") if cash_flow_report else None)
    if operating:
        total_inflow = _round_money(_money(operating.get("total_income")))
        total_outflow = _round_money(_money(operating.get("total_expenses")))
        return {
            "total_inflow": total_inflow,
            "total_outflow": total_outflow,
            "net_cashflow": _round_money(total_inflow - total_outflow),
            "total_transactions": int(_number(counts.get("total"))),
            "credit_transactions": sum(1 for transaction in transactions if _money(transaction.get("credit")) > 0),
            "debit_transactions": sum(1 for transaction in transactions if _money(transaction.get("debit")) > 0),
            "basis": "cash-basis operating receipts/payments",
        }

    total_inflow = _round_money(sum(_money(transaction.get("credit")) for transaction in transactions))
    total_outflow = _round_money(sum(_money(transaction.get("debit")) for transaction in transactions))
    credit_count = sum(1 for transaction in transactions if _money(transaction.get("credit")) > 0)
    debit_count = sum(1 for transaction in transactions if _money(transaction.get("debit")) > 0)

    return {
        "total_inflow": total_inflow,
        "total_outflow": total_outflow,
        "net_cashflow": _round_money(total_inflow - total_outflow),
        "total_transactions": len(transactions),
        "credit_transactions": credit_count,
        "debit_transactions": debit_count,
    }


def _top_income_sources(transactions: list[dict], limit: int = 10) -> list[dict]:
    grouped: dict[str, dict[str, Any]] = defaultdict(lambda: {"amount": 0.0, "count": 0})
    use_accounting = _has_accounting_fields(transactions)

    for transaction in transactions:
        if use_accounting and not (
            transaction.get("in_pnl") is True
            and transaction.get("pnl_side") == "income"
        ):
            continue

        credit = _money(transaction.get("credit"))
        if credit <= 0:
            continue

        label = _counterparty_label(transaction)
        grouped[label]["amount"] += credit
        grouped[label]["count"] += 1

    return _sorted_group_rows(grouped, limit)


def _expense_categories(transactions: list[dict]) -> list[dict]:
    grouped: dict[str, dict[str, Any]] = defaultdict(lambda: {"amount": 0.0, "count": 0})
    use_accounting = _has_accounting_fields(transactions)

    for transaction in transactions:
        if use_accounting and not (
            transaction.get("in_pnl") is True
            and transaction.get("pnl_side") == "expense"
        ):
            continue

        debit = _money(transaction.get("debit"))
        if debit <= 0:
            continue

        if use_accounting:
            category = (
                _string_value(transaction.get("category_subgroup"))
                or _string_value(transaction.get("category_display"))
                or _string_value(transaction.get("accounting_category"))
                or "unclassified"
            )
        else:
            category = _string_value(transaction.get("transaction_type")) or "unclassified"
        grouped[category]["amount"] += debit
        grouped[category]["count"] += 1

    return _sorted_group_rows(grouped, None)


def _build_betting(transactions: list[dict], cash_flow_report: dict | None = None) -> dict:
    gambling = _dict_value(cash_flow_report.get("gambling") if cash_flow_report else None)
    if gambling:
        return {
            "total_staked": _money(gambling.get("total_staked")),
            "total_returned": _money(gambling.get("total_returned")),
            "net_betting_position": _money(gambling.get("net_position")),
            "transaction_count": int(_money(gambling.get("stake_count")) + _money(gambling.get("return_count"))),
        }

    stakes = [transaction for transaction in transactions if transaction.get("transaction_type") == "betting_stake"]
    returns = [transaction for transaction in transactions if transaction.get("transaction_type") == "betting_return"]
    total_staked = _round_money(sum(_money(transaction.get("debit")) for transaction in stakes))
    total_returned = _round_money(sum(_money(transaction.get("credit")) for transaction in returns))

    return {
        "total_staked": total_staked,
        "total_returned": total_returned,
        "net_betting_position": _round_money(total_returned - total_staked),
        "transaction_count": len(stakes) + len(returns),
    }


def _build_loans(transactions: list[dict], cash_flow_report: dict | None = None) -> dict:
    liabilities = _dict_value(cash_flow_report.get("liabilities") if cash_flow_report else None)
    if liabilities:
        disbursement_total = _money(liabilities.get("loans_received"))
        repayment_total = _money(liabilities.get("loans_repaid"))
        return {
            "loan_disbursement_total": disbursement_total,
            "loan_repayment_total": repayment_total,
            "net_loan_position": _round_money(disbursement_total - repayment_total),
            "transaction_count": int(
                _money(liabilities.get("loan_received_count"))
                + _money(liabilities.get("loan_repaid_count"))
            ),
        }

    disbursements = [
        transaction
        for transaction in transactions
        if transaction.get("transaction_type") == "loan_disbursement"
    ]
    repayments = [
        transaction
        for transaction in transactions
        if transaction.get("transaction_type") == "loan_repayment"
    ]
    disbursement_total = _round_money(sum(_money(transaction.get("credit")) for transaction in disbursements))
    repayment_total = _round_money(sum(_money(transaction.get("debit")) for transaction in repayments))

    return {
        "loan_disbursement_total": disbursement_total,
        "loan_repayment_total": repayment_total,
        "net_loan_position": _round_money(disbursement_total - repayment_total),
        "transaction_count": len(disbursements) + len(repayments),
    }


def _build_savings(transactions: list[dict], cash_flow_report: dict | None = None) -> dict:
    excluded = _dict_value(cash_flow_report.get("excluded") if cash_flow_report else None)
    if excluded:
        savings_in = _money(excluded.get("savings_withdrawn"))
        savings_out = _money(excluded.get("savings_deposited"))
        return {
            "savings_in": savings_in,
            "savings_out": savings_out,
            "net_savings_movement": _round_money(savings_in - savings_out),
            "transaction_count": int(
                _money(excluded.get("savings_withdrawal_count"))
                + _money(excluded.get("savings_deposit_count"))
            ),
        }

    savings_transactions = [
        transaction
        for transaction in transactions
        if transaction.get("transaction_type") == "savings_transfer"
    ]
    savings_in = _round_money(sum(_money(transaction.get("credit")) for transaction in savings_transactions))
    savings_out = _round_money(sum(_money(transaction.get("debit")) for transaction in savings_transactions))

    return {
        "savings_in": savings_in,
        "savings_out": savings_out,
        "net_savings_movement": _round_money(savings_in - savings_out),
        "transaction_count": len(savings_transactions),
    }


def _build_cash_withdrawals(transactions: list[dict], cash_flow_report: dict | None = None) -> dict:
    excluded = _dict_value(cash_flow_report.get("excluded") if cash_flow_report else None)
    if excluded:
        return {
            "total": _money(excluded.get("cash_withdrawals")),
            "transaction_count": int(_money(excluded.get("cash_withdrawal_count"))),
        }

    withdrawals = [
        transaction
        for transaction in transactions
        if transaction.get("transaction_type") == "pos_withdrawal"
    ]
    total = _round_money(sum(_money(transaction.get("debit")) for transaction in withdrawals))

    return {
        "total": total,
        "transaction_count": len(withdrawals),
    }


def _build_bank_charges(transactions: list[dict]) -> dict:
    if _has_accounting_fields(transactions):
        charges = [
            transaction
            for transaction in transactions
            if transaction.get("accounting_category") in {
                "expense_bank_charges",
                "expense_bank_fees",
                "expense_tax_stamp_duty",
                "expense_tax_emtl",
                "expense_tax_vat",
                "expense_tax_wht",
                "expense_card_fees",
                "expense_sms_fees",
            }
        ]
    else:
        charges = [
            transaction
            for transaction in transactions
            if transaction.get("transaction_type") == "bank_charge"
        ]
    total = _round_money(sum(_money(transaction.get("debit")) for transaction in charges))

    return {
        "total": total,
        "transaction_count": len(charges),
    }


def _build_reversals(transactions: list[dict], cash_flow_report: dict | None = None) -> dict:
    excluded = _dict_value(cash_flow_report.get("excluded") if cash_flow_report else None)
    if excluded:
        return {
            "count": int(_money(excluded.get("reversal_count"))),
            "amount": _money(excluded.get("reversals_total")),
        }

    reversed_transactions = [
        transaction
        for transaction in transactions
        if bool(transaction.get("is_reversal"))
        or transaction.get("transaction_type") == "transfer_reversal"
    ]
    total_amount = _round_money(
        sum(
            max(_money(transaction.get("debit")), _money(transaction.get("credit")))
            for transaction in reversed_transactions
        )
    )

    return {
        "count": len(reversed_transactions),
        "amount": total_amount,
    }


def _build_quality(reconciliation: dict, summary: dict, transactions: list[dict]) -> dict:
    return {
        "reconciliation_status": _string_value(reconciliation.get("overall_status")) or "unknown",
        "status_detail": _optional_string(reconciliation.get("status_detail")),
        "classification_rate": _number(summary.get("classification_rate")),
        "unclassified_count": int(_number(summary.get("unclassified"))),
        "low_confidence_count": int(_number(summary.get("low_confidence"))),
        "ocr_count": int(_number(summary.get("ocr_transactions"))),
        "transaction_count": len(transactions),
    }


def _build_risk_flags(
    cashflow: dict,
    betting: dict,
    cash_withdrawals: dict,
    reversals: dict,
    quality: dict,
) -> list[str]:
    flags = []
    total_outflow = _money(cashflow.get("total_outflow"))

    if quality["reconciliation_status"] == "FAIL":
        flags.append("Reconciliation failed; parsed rows may be incomplete.")
    elif quality["reconciliation_status"] == "PASS_WITH_WARNINGS":
        flags.append("Reconciliation passed with warnings; review statement quality notes.")

    if _money(betting.get("total_staked")) > 0:
        betting_ratio = _safe_ratio(_money(betting.get("total_staked")), total_outflow)
        if betting_ratio >= HIGH_BETTING_RATIO:
            flags.append("High betting activity relative to total outflow.")

    if _money(cash_withdrawals.get("total")) > 0:
        cash_ratio = _safe_ratio(_money(cash_withdrawals.get("total")), total_outflow)
        if cash_ratio >= HEAVY_CASH_WITHDRAWAL_RATIO:
            flags.append("Heavy POS or cash withdrawal activity.")

    if _money(reversals.get("amount")) > 0 or int(reversals.get("count") or 0) > 0:
        flags.append("Reversed or failed transactions detected.")

    if quality["low_confidence_count"] > 0 or quality["ocr_count"] > 0:
        flags.append("Low-confidence OCR transactions require manual review.")

    if (
        quality["transaction_count"] > 0
        and quality["classification_rate"] < (100.0 - HIGH_UNCLASSIFIED_RATE)
    ):
        flags.append("High unclassified transaction rate; review narration patterns.")

    return flags


def _counterparty_label(transaction: dict) -> str:
    for field in ("counterparty_name", "payer_name", "platform", "provider", "description_raw"):
        value = _optional_string(transaction.get(field))
        if value:
            return value
    return "Unknown"


def _has_accounting_fields(transactions: list[dict]) -> bool:
    return any("accounting_category" in transaction for transaction in transactions)


def _sorted_group_rows(grouped: dict[str, dict[str, Any]], limit: int | None) -> list[dict]:
    rows = [
        {
            "name": name,
            "amount": _round_money(values["amount"]),
            "count": int(values["count"]),
        }
        for name, values in grouped.items()
    ]
    rows.sort(key=lambda row: (-row["amount"], row["name"]))
    return rows[:limit] if limit is not None else rows


def _money(value: Any) -> float:
    try:
        if value is None:
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _number(value: Any) -> float:
    return _money(value)


def _round_money(value: float) -> float:
    return round(float(value), 2)


def _safe_ratio(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _string_value(value: Any) -> str:
    return str(value or "").strip()


def _optional_string(value: Any) -> str | None:
    text = _string_value(value)
    return text or None


def _dict_value(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _list_of_dicts(value: Any) -> list[dict]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]
