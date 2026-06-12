from types import SimpleNamespace

from app.services.queue_sync_service import (
    mark_resolved_sync,
    populate_from_report_sync,
)


class FakeSyncSession:
    def __init__(self, rowcount=0):
        self.rowcount = rowcount
        self.statements = []
        self.added = []

    def execute(self, statement):
        self.statements.append(statement)
        return SimpleNamespace(rowcount=self.rowcount)

    def add_all(self, records):
        self.added.extend(records)


def test_populate_from_report_sync_inserts_only_review_required_rows():
    session = FakeSyncSession()
    count = populate_from_report_sync(
        user_id="user-1",
        job_id="job-1",
        client_account_id=None,
        db_session=session,
        transactions=[
            {
                "transaction_id": "tx-review",
                "requires_user_review": True,
                "trans_date": "2026-06-01T10:00:00",
                "description_raw": "Review me",
                "debit": 60000,
                "credit": 0,
                "direction": "debit",
                "accounting_category": "review_transfer_out",
                "classification_note": "Needs confirmation",
                "confidence": "low",
            },
            {
                "transaction_id": "tx-ok",
                "requires_user_review": False,
                "debit": 100,
                "credit": 0,
            },
            {
                "requires_user_review": True,
                "debit": 100,
                "credit": 0,
            },
        ],
    )

    assert count == 1
    assert len(session.statements) == 1
    assert len(session.added) == 1
    record = session.added[0]
    assert record.user_id == "user-1"
    assert record.job_id == "job-1"
    assert record.transaction_id == "tx-review"
    assert record.amount == 60000.0
    assert record.is_large_amount is True
    assert record.is_resolved is False


def test_mark_resolved_sync_scopes_by_user_and_job():
    session = FakeSyncSession(rowcount=1)

    count = mark_resolved_sync(
        ["tx-1"],
        "manual",
        session,
        user_id="user-1",
        job_id="job-1",
    )

    assert count == 1
    statement_text = str(session.statements[0])
    assert "unresolved_transactions.user_id" in statement_text
    assert "unresolved_transactions.job_id" in statement_text
    assert "resolved_by_method" in statement_text
