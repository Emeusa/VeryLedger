from typing import Any


def _float_or_zero(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def extract_latest_net_position(report: dict[str, Any]) -> float:
    """Return the dashboard net position from a full report with safe fallbacks."""
    dashboard_value = (
        report.get("dashboard_summary", {})
        .get("headline", {})
        .get("net_position")
    )
    if dashboard_value is not None:
        return _float_or_zero(dashboard_value)

    return _float_or_zero(
        report.get("cash_flow_statement", {})
        .get("operating", {})
        .get("net_operating", 0)
    )
