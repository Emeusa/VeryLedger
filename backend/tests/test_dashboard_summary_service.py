import pytest

from app.services.dashboard_summary_service import get_dashboard_summary
from app.services.report_metrics_service import extract_latest_net_position


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        return self.value


class FakeDb:
    def __init__(self, values):
        self.values = list(values)
        self.executed_queries = []

    async def execute(self, query):
        self.executed_queries.append(query)
        return FakeResult(self.values.pop(0))


@pytest.mark.asyncio
async def test_dashboard_summary_is_db_only():
    db = FakeDb([4, 12, 2, 12345.67])

    summary = await get_dashboard_summary("user-1", db)

    assert summary == {
        "latestNetPosition": 12345.67,
        "completedStatements": 4,
        "pendingReview": 12,
        "uploadedThisMonth": 2,
    }
    assert len(db.executed_queries) == 4


@pytest.mark.parametrize(
    ("report", "expected"),
    [
        (
            {"dashboard_summary": {"headline": {"net_position": "2500.5"}}},
            2500.5,
        ),
        (
            {"cash_flow_statement": {"operating": {"net_operating": -700}}},
            -700.0,
        ),
        ({"dashboard_summary": {"headline": {"net_position": None}}}, 0.0),
    ],
)
def test_extract_latest_net_position(report, expected):
    assert extract_latest_net_position(report) == expected
