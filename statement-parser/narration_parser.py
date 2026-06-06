"""Narration parsing helpers for transaction descriptions."""

from __future__ import annotations

import re
from typing import Any


BETTING_PLATFORMS = {
    "bet9ja": "Bet9ja",
    "betking": "BetKing",
    "sportybet": "SportyBet",
    "bangbet": "Bangbet",
    "msport": "MSport",
    "9japay": "9jaPay",
}
COMMUNITY_KEYWORDS = ("water", "contribution", "levy", "sanitation", "ajo", "esusu")


def parse_narration(description: str, direction: str, platform: str) -> dict:
    """Parse a transaction narration into structured fields."""
    # Pattern order:
    # 1. Stamp Duty
    # 2. VAT on Transfer Fee
    # 3. Betting Return
    # 4. Betting Stake
    # 5. Merchant Payment via Nomba/OPay Gateway
    # 6. Self Transfer
    # 7. Transfer In
    # 8. POS Withdrawal
    # 9. Transfer Out
    # 10. Airtime
    # 11. Mobile Data
    # 12. Electricity/Utilities
    # 13. E-commerce/Merchant Purchase
    # 14. Cable TV
    # 15. Fuel
    # 16. NIBSS Direct Debit
    # 17. Access/PalmPay platform-specific patterns
    # 18. Community contribution flag
    # 19. Fallback
    raw_description = str(description or "").strip()
    normalized_direction = str(direction or "").strip().lower()
    base = {
        "raw_description": raw_description,
        "source_platform": platform,
        "is_self_transfer": False,
    }

    parsed = _parse_stamp_duty(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_vat_charge(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_betting_return(raw_description, normalized_direction, base)
    if parsed:
        return parsed

    parsed = _parse_betting_stake(raw_description, normalized_direction, base)
    if parsed:
        return parsed

    parsed = _parse_gateway_payment(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_inbound_transfer(raw_description, normalized_direction, base)
    if parsed:
        return parsed

    parsed = _parse_pos_withdrawal(raw_description, normalized_direction, base)
    if parsed:
        return parsed

    parsed = _parse_outbound_transfer(raw_description, normalized_direction, base)
    if parsed:
        return parsed

    parsed = _parse_airtime(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_mobile_data(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_electricity(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_merchant_purchase(raw_description, normalized_direction, base)
    if parsed:
        return parsed

    parsed = _parse_cable_tv(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_fuel(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_direct_debit(raw_description, base)
    if parsed:
        return parsed

    parsed = _parse_access_patterns(raw_description, normalized_direction, base)
    if parsed:
        return parsed

    parsed = _parse_palmpay_patterns(raw_description, normalized_direction, base)
    if parsed:
        return parsed

    return {
        **base,
        "transaction_type": "unclassified",
    }


def _parse_inbound_transfer(description: str, direction: str, base: dict) -> dict | None:
    if not re.search(r"^\s*transfer\s+from\b|\btrf\s+from\b", description, re.IGNORECASE):
        return None

    fields = _parse_transfer_fields(description, "from")
    result = {
        **base,
        "transaction_type": "transfer_in",
        **fields,
    }

    note = result.get("note", "")
    if _has_community_keyword(note):
        result["flag"] = "possible_community_collection"

    return result


def _parse_outbound_transfer(description: str, direction: str, base: dict) -> dict | None:
    if not re.search(r"^\s*transfer\s+to\b", description, re.IGNORECASE):
        return None
    if re.search(r"pos\s+(?:transfer|withdrawal|purchase)", description, re.IGNORECASE):
        return None

    return {
        **base,
        "transaction_type": "transfer_out",
        **_parse_transfer_fields(description, "to"),
    }


def _parse_pos_withdrawal(description: str, direction: str, base: dict) -> dict | None:
    if not re.search(r"pos\s+(?:transfer|withdrawal|purchase)", description, re.IGNORECASE):
        return None

    parts = _pipe_parts(_strip_transfer_prefix(description))
    return {
        **base,
        "transaction_type": "pos_withdrawal",
        "category": "cash_withdrawal",
        "agent_name": _clean_name(parts[0]) if parts else "",
        "agent_bank": parts[1] if len(parts) > 1 else "",
    }


def _parse_airtime(description: str, base: dict) -> dict | None:
    if not re.search(r"\bairtime\b", description, re.IGNORECASE):
        return None

    parts = _pipe_parts(description)
    return {
        **base,
        "transaction_type": "airtime",
        "phone_number": _extract_phone_number(description),
        "network": _extract_network(description, parts),
    }


def _parse_mobile_data(description: str, base: dict) -> dict | None:
    if not re.search(r"\bmobile\s+data\b|\bdata\b", description, re.IGNORECASE):
        return None

    parts = _pipe_parts(description)
    return {
        **base,
        "transaction_type": "mobile_data",
        "phone_number": _extract_phone_number(description),
        "provider": parts[2] if len(parts) > 2 else _extract_provider(description),
        "plan_name": parts[3] if len(parts) > 3 else "",
    }


def _parse_betting_stake(description: str, direction: str, base: dict) -> dict | None:
    if direction != "debit":
        return None
    if not (re.search(r"\bbetting\b", description, re.IGNORECASE) or _extract_betting_platform(description)):
        return None

    return {
        **base,
        "transaction_type": "betting_stake",
        "platform": _extract_betting_platform(description),
    }


def _parse_betting_return(description: str, direction: str, base: dict) -> dict | None:
    if direction != "credit":
        return None

    betting_platform = _extract_betting_platform(description)
    if not betting_platform or betting_platform == "9jaPay":
        return None

    return {
        **base,
        "transaction_type": "betting_return",
        "platform": betting_platform,
    }


def _parse_electricity(description: str, base: dict) -> dict | None:
    if not re.search(r"electricity|buypower|aedc|ekedc|ibedc|phedc|\bjed\b|prepaid", description, re.IGNORECASE):
        return None

    return {
        **base,
        "transaction_type": "electricity",
        "meter_number": _extract_meter_number(description),
        "provider": _extract_utility_provider(description),
        "kwh": _extract_kwh(description),
    }


def _parse_gateway_payment(description: str, base: dict) -> dict | None:
    if not re.search(r"opay payment gateway|nomba financial services|payment for order", description, re.IGNORECASE):
        return None

    return {
        **base,
        "transaction_type": "merchant_payment_received",
        "payer_name": _extract_gateway_payer(description),
        "platform": "Nomba",
    }


def _parse_stamp_duty(description: str, base: dict) -> dict | None:
    if not re.search(r"stamp\s+duty", description, re.IGNORECASE):
        return None

    return {
        **base,
        "transaction_type": "bank_charge",
        "charge_type": "stamp_duty",
        "amount_fixed": 50.00,
    }


def _parse_vat_charge(description: str, base: dict) -> dict | None:
    if not re.search(r"vat\s+on\s+transfer", description, re.IGNORECASE):
        return None

    return {
        **base,
        "transaction_type": "bank_charge",
        "charge_type": "vat",
    }


def _parse_merchant_purchase(description: str, direction: str, base: dict) -> dict | None:
    if direction != "debit":
        return None
    if not re.search(r"third-party merchant order|jumia|konga|paystack", description, re.IGNORECASE):
        return None

    return {
        **base,
        "transaction_type": "merchant_purchase",
        "merchant_name": _extract_merchant_name(description),
    }


def _parse_direct_debit(description: str, base: dict) -> dict | None:
    if not re.search(r"nibss|direct\s+debit", description, re.IGNORECASE):
        return None

    return {
        **base,
        "transaction_type": "direct_debit",
        "initiator": _first_pipe_value(description),
    }


def _parse_access_patterns(description: str, direction: str, base: dict) -> dict | None:
    if str(base.get("source_platform", "")).strip().lower() != "access":
        return None

    normalized = description.lower()

    if normalized.startswith("reversal of-nip") or normalized.startswith("reversal of nip"):
        return {
            **base,
            "transaction_type": "transfer_reversal",
            "is_reversal": True,
            **_parse_access_nip_fields(description),
        }

    if normalized.startswith("nip/"):
        transaction_type = "transfer_in" if direction == "credit" else "transfer_out"
        return {
            **base,
            "transaction_type": transaction_type,
            **_parse_access_nip_fields(description),
        }

    if "airtel/debitsessioncharge/mainmenuothersairtime" in normalized:
        return {
            **base,
            "transaction_type": "airtime",
            "phone_number": _extract_phone_number(description),
            "network": "Airtel",
        }

    if "airtel/debitsessioncharge" in normalized:
        return {
            **base,
            "transaction_type": "bank_charge",
            "charge_type": "debit_session_charge",
            "provider": "Airtel",
            "phone_number": _extract_phone_number(description),
        }

    if "fgn electronic money transfer levy" in normalized or "electronic money transfer levy" in normalized:
        return {
            **base,
            "transaction_type": "bank_charge",
            "charge_type": "electronic_money_transfer_levy",
        }

    if "sms alert fee" in normalized:
        return {
            **base,
            "transaction_type": "bank_charge",
            "charge_type": "sms_alert_fee",
        }

    if "card maint fee" in normalized or "card maintenance" in normalized:
        return {
            **base,
            "transaction_type": "bank_charge",
            "charge_type": "card_maintenance_fee",
        }

    if "wht on credit interest" in normalized:
        return {
            **base,
            "transaction_type": "bank_charge",
            "charge_type": "withholding_tax",
        }

    if "credit interest capitalization" in normalized:
        return {
            **base,
            "transaction_type": "interest",
            "note": "credit_interest_capitalization",
        }

    if "amt includes comm & vat" in normalized or "comm & vat" in normalized:
        return {
            **base,
            "transaction_type": "bank_charge",
            "charge_type": "commission_vat",
        }

    if re.search(r"^[A-Z0-9]{10,}.*newcre", description, re.IGNORECASE):
        return {
            **base,
            "transaction_type": "transfer_in",
            "note": description,
        }

    if ":" in description and direction == "credit":
        name, account = description.split(":", 1)
        return {
            **base,
            "transaction_type": "transfer_in",
            "counterparty_name": _clean_name(name),
            "counterparty_account": account.strip(),
        }

    if direction == "credit" and description and "/" not in description:
        return {
            **base,
            "transaction_type": "transfer_in",
            "counterparty_name": _clean_name(description),
        }

    return None


def _parse_palmpay_patterns(description: str, direction: str, base: dict) -> dict | None:
    if str(base.get("source_platform", "")).strip().lower() != "palmpay":
        return None

    normalized = description.lower()

    if normalized.startswith("received from "):
        return {
            **base,
            "transaction_type": "transfer_in",
            "counterparty_name": _clean_name(description[len("received from ") :]),
        }

    if normalized.startswith("send to "):
        return {
            **base,
            "transaction_type": "transfer_out",
            "counterparty_name": _clean_name(description[len("send to ") :]),
        }

    if "electronic money transfer levy" in normalized:
        return {
            **base,
            "transaction_type": "bank_charge",
            "charge_type": "electronic_money_transfer_levy",
        }

    if normalized in {"cashbox interest", "trial cash interest"}:
        return {
            **base,
            "transaction_type": "interest",
            "provider": "PalmPay",
            "note": normalized.replace(" ", "_"),
        }

    if normalized in {"cashbox auto save", "cashbox withdraw"}:
        return {
            **base,
            "transaction_type": "savings_transfer",
            "provider": "PalmPay",
            "note": normalized.replace(" ", "_"),
        }

    if normalized == "disbursement-cash loan":
        return {
            **base,
            "transaction_type": "loan_disbursement",
            "lender": "PalmPay",
        }

    if normalized == "repayment-cash loan":
        return {
            **base,
            "transaction_type": "loan_repayment",
            "lender": "PalmPay",
        }

    if normalized == "palmpay virtual card":
        return {
            **base,
            "transaction_type": "card_transaction",
            "platform": "PalmPay",
        }

    return None


def _parse_cable_tv(description: str, base: dict) -> dict | None:
    match = re.search(r"dstv|gotv|showmax|startimes", description, re.IGNORECASE)
    if not match:
        return None

    return {
        **base,
        "transaction_type": "cable_tv",
        "provider": _title_provider(match.group(0)),
    }


def _parse_fuel(description: str, base: dict) -> dict | None:
    match = re.search(r"nnpc|total|oando|ardova|filling station|petroleum", description, re.IGNORECASE)
    if not match:
        return None

    return {
        **base,
        "transaction_type": "fuel",
        "vendor": _first_pipe_value(description),
    }


def _parse_access_nip_fields(description: str) -> dict:
    cleaned = re.sub(r"^\s*reversal\s+of-?", "", description, flags=re.IGNORECASE).strip()
    parts = [part.strip() for part in cleaned.split("/") if part.strip()]

    fields = {
        "counterparty_name": "",
        "counterparty_account": "",
        "note": "",
    }

    if parts and parts[0].lower() == "nip":
        parts = parts[1:]

    if parts:
        fields["counterparty_name"] = _clean_name(parts[0])
    if len(parts) > 1:
        fields["counterparty_account"] = parts[1]
    if len(parts) > 2:
        fields["note"] = " | ".join(parts[2:])

    routing_match = re.search(r"\b([CB]\d{2})\b", description, re.IGNORECASE)
    if routing_match:
        routing_code = routing_match.group(1).upper()
        fields["note"] = f"{fields['note']} | {routing_code}".strip(" |")

    return fields


def _parse_transfer_fields(description: str, transfer_word: str) -> dict:
    text = re.sub(
        rf"^\s*(?:transfer|trf)\s+{transfer_word}\s+",
        "",
        description,
        flags=re.IGNORECASE,
    ).strip()
    parts = _pipe_parts(text)

    fields: dict[str, Any] = {
        "counterparty_name": _clean_name(parts[0]) if parts else "",
        "counterparty_bank": parts[1] if len(parts) > 1 else "",
        "counterparty_account": parts[2] if len(parts) > 2 else "",
    }
    if len(parts) > 3:
        fields["note"] = " | ".join(parts[3:])
    else:
        fields["note"] = ""

    return fields


def _pipe_parts(description: str) -> list[str]:
    return [part.strip() for part in str(description or "").split("|") if part.strip()]


def _strip_transfer_prefix(description: str) -> str:
    return re.sub(r"^\s*transfer\s+(?:to|from)\s+", "", description, flags=re.IGNORECASE).strip()


def _clean_name(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(value or "")).strip()
    return cleaned


def _extract_phone_number(description: str) -> str:
    match = re.search(r"\b(?:\d[\s-]?){10,14}\b", description)
    return re.sub(r"\D", "", match.group(0)) if match else ""


def _extract_network(description: str, parts: list[str]) -> str:
    for candidate in parts:
        match = re.search(r"mtn|glo|airtel|9mobile", candidate, re.IGNORECASE)
        if match:
            return _title_provider(match.group(0))

    return ""


def _extract_provider(description: str) -> str:
    parts = _pipe_parts(description)
    return parts[0] if parts else ""


def _extract_betting_platform(description: str) -> str:
    normalized = re.sub(r"[^a-z0-9]", "", description.lower())
    for key, label in BETTING_PLATFORMS.items():
        if key in normalized:
            return label

    return ""


def _extract_meter_number(description: str) -> str:
    match = re.search(r"(?:meter|meterno|meter\s+number)?\D*(\d{6,15})", description, re.IGNORECASE)
    return match.group(1) if match else ""


def _extract_utility_provider(description: str) -> str:
    match = re.search(r"buypower|aedc|ekedc|ibedc|phedc|\bjed\b", description, re.IGNORECASE)
    return _title_provider(match.group(0)) if match else "Electricity"


def _extract_kwh(description: str) -> float | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*kwh", description, re.IGNORECASE)
    return float(match.group(1)) if match else None


def _extract_gateway_payer(description: str) -> str:
    match = re.search(r"\|\s*([^|]+?)\s+Payment\s+for\s+order\b", description, re.IGNORECASE)
    if match:
        return _clean_name(match.group(1))

    parts = _pipe_parts(description)
    return _clean_name(parts[3]) if len(parts) > 3 else _first_pipe_value(description)


def _extract_merchant_name(description: str) -> str:
    match = re.search(r"jumia|konga|paystack|third-party merchant order", description, re.IGNORECASE)
    return _title_provider(match.group(0)) if match else _first_pipe_value(description)


def _first_pipe_value(description: str) -> str:
    parts = _pipe_parts(_strip_transfer_prefix(description))
    return _clean_name(parts[0]) if parts else _clean_name(description)


def _title_provider(value: str) -> str:
    normalized = value.lower()
    known = {
        "mtn": "MTN",
        "glo": "GLO",
        "airtel": "Airtel",
        "9mobile": "9mobile",
        "dstv": "DSTV",
        "gotv": "GOTV",
        "showmax": "Showmax",
        "startimes": "Startimes",
        "aedc": "AEDC",
        "ekedc": "EKEDC",
        "ibedc": "IBEDC",
        "phedc": "PHEDC",
        "jed": "JED",
        "buypower": "BuyPower",
    }
    return known.get(normalized, value.title())


def _has_community_keyword(value: str) -> bool:
    normalized = str(value or "").lower()
    return any(keyword in normalized for keyword in COMMUNITY_KEYWORDS)
