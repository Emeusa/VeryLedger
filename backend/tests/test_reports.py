import asyncio
import json
import sys
import time
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.routers.health import health_check
from app.routers import reference_transfer, statements
from app.models.statement import JobStatus
from app.services.report_metrics_service import extract_latest_net_position
from app.tasks import parse_tasks
from app.tasks.parse_tasks import STATEMENT_PARSER_PATH
from manual_classification_engine import apply_manual_classification, preview_manual_classification


class FakeDb:
    async def execute(self, query):
        return None


class SlowFailingRedis:
    async def ping(self):
        await asyncio.sleep(5)
        return True


@pytest.mark.asyncio
async def test_health_degrades_quickly_when_redis_is_slow():
    start = time.perf_counter()
    response = await health_check(FakeDb(), SlowFailingRedis())
    duration = time.perf_counter() - start

    assert response["status"] == "degraded"
    assert response["checks"]["database"] == "ok"
    assert response["checks"]["redis"] == "error"
    assert duration < 1.5


def test_celery_worker_can_import_parser_pipeline():
    parser_path = str(STATEMENT_PARSER_PATH)
    if parser_path not in sys.path:
        sys.path.insert(0, parser_path)

    from parser import parse_statement

    assert callable(parse_statement)


def test_category_report_data_filters_selected_operating_category():
    report = {
        "transactions": [
            {
                "trans_date": "2026-05-01",
                "description_raw": "Shop purchase",
                "counterparty_name": "Shop A",
                "debit": 1000,
                "credit": 0,
                "in_pnl": True,
                "pnl_side": "expense",
                "category_subgroup": "Shopping",
            },
            {
                "trans_date": "2026-05-02",
                "description_raw": "Other purchase",
                "counterparty_name": "Shop B",
                "debit": 500,
                "credit": 0,
                "in_pnl": True,
                "pnl_side": "expense",
                "category_subgroup": "Utilities",
            },
        ],
        "cash_flow_statement": {
            "account": {"platform": "opay", "number": "1234"},
            "period": {"label": "May 2026"},
            "operating": {"total_expenses": 2000, "total_income": 0},
        },
    }

    data = statements._build_category_report_data(report, "May report", "expense", "Shopping")

    assert data["summary"]["total"] == 1000
    assert data["summary"]["count"] == 1
    assert data["summary"]["share_percent"] == 50
    assert data["monthly_trend"] == [{"month": "2026-05", "count": 1, "total": 1000.0}]
    assert data["transactions"][0]["description"] == "Shop purchase"


def test_category_report_data_includes_gambling_return_category():
    report = {
        "transactions": [
            {
                "trans_date": "2026-05-03",
                "description_raw": "Betting payout",
                "counterparty_name": "BetCo",
                "debit": 0,
                "credit": 7500,
                "accounting_category": "income_gambling_return",
                "category_display": "Gambling Returns",
                "category_subgroup": "Gambling",
                "in_pnl": False,
                "pnl_side": "income",
            },
        ],
        "cash_flow_statement": {
            "account": {"platform": "opay", "number": "1234"},
            "period": {"label": "May 2026"},
            "operating": {"total_expenses": 0, "total_income": 0},
            "gambling": {"total_returned": 7500, "total_staked": 0},
        },
    }

    data = statements._build_category_report_data(report, "May report", "gambling_return", "Gambling Returns")

    assert data["summary"]["total"] == 7500
    assert data["summary"]["count"] == 1
    assert data["summary"]["share_percent"] == 100
    assert data["transactions"][0]["description"] == "Betting payout"


def test_category_pdf_renderer_returns_pdf_bytes():
    data = {
        "report": {
            "label": "May report",
            "account": {"platform": "opay", "number": "1234"},
            "period": {"label": "May 2026"},
        },
        "category": {"name": "Shopping", "side": "expense"},
        "summary": {
            "total": 1000,
            "count": 1,
            "average": 1000,
            "share_percent": 50,
            "side_total": 2000,
        },
        "monthly_trend": [{"month": "2026-05", "count": 1, "total": 1000}],
        "top_counterparties": [{"name": "Shop A", "count": 1, "total": 1000}],
        "transactions": [
            {
                "date": "2026-05-01",
                "description": "Shop purchase",
                "counterparty": "Shop A",
                "amount": 1000,
            }
        ],
    }

    pdf_bytes = statements._render_category_pdf(data)

    assert pdf_bytes.startswith(b"%PDF")


def _classification_report():
    return {
        "metadata": {
            "period_start": "2026-05-01",
            "period_end": "2026-05-31",
            "account_name": "Demo",
            "account_number": "1234",
            "platform": "opay",
            "opening_balance": 0,
            "closing_balance": 0,
        },
        "reconciliation": {
            "overall_status": "PASS",
            "closing_balance_reconciles": True,
            "status_detail": "ok",
        },
        "transactions": [
            {
                "transaction_id": "tx-1",
                "trans_date": "2026-05-01",
                "description_raw": "Transfer to Ada",
                "direction": "debit",
                "debit": 1000,
                "credit": 0,
                "counterparty_name": "Ada",
                "counterparty_bank": "Bank A",
                "counterparty_account": "001234",
                "transaction_type": "transfer_out",
                "accounting_category": "review_transfer_out",
                "requires_user_review": True,
                "in_pnl": False,
                "pnl_side": None,
                "audit_trail": [],
            },
            {
                "transaction_id": "tx-2",
                "trans_date": "2026-05-02",
                "description_raw": "Transfer to Ada",
                "direction": "debit",
                "debit": 2500,
                "credit": 0,
                "counterparty_name": "Ada",
                "counterparty_bank": "Bank A",
                "counterparty_account": "001234",
                "transaction_type": "transfer_out",
                "accounting_category": "review_transfer_out",
                "requires_user_review": True,
                "in_pnl": False,
                "pnl_side": None,
                "audit_trail": [],
            },
            {
                "transaction_id": "tx-3",
                "trans_date": "2026-05-03",
                "description_raw": "Transfer from Ada",
                "direction": "credit",
                "debit": 0,
                "credit": 3000,
                "counterparty_name": "Ada",
                "counterparty_bank": "Bank A",
                "counterparty_account": "001234",
                "transaction_type": "transfer_in",
                "accounting_category": "review_transfer_in",
                "requires_user_review": True,
                "in_pnl": False,
                "pnl_side": None,
                "audit_trail": [],
            },
        ],
        "cash_flow_statement": {},
        "dashboard_summary": {},
        "summary": {},
    }


def test_classification_applies_parser_category_fields():
    report = _classification_report()

    result = statements._classify_report_transactions(
        report,
        "tx-1",
        "expense_transfer_out",
        "single",
        reviewed_at="2026-06-01T10:00:00+00:00",
    )

    transaction = report["transactions"][0]
    assert result["affected_transaction_ids"] == ["tx-1"]
    assert transaction["category_display"] == "Transfer Sent"
    assert transaction["category_group"] == "Expenses"
    assert transaction["category_subgroup"] == "Transfers"
    assert transaction["in_pnl"] is True
    assert transaction["pnl_side"] == "expense"
    assert transaction["requires_user_review"] is False
    assert transaction["classification_source"] == "user_review"


def test_custom_classification_label_overrides_display_and_breakdown_only():
    report = _classification_report()

    result = statements._classify_report_transactions(
        report,
        "tx-1",
        "expense_transfer_out",
        "single",
        custom_category_label="  Supplier   Payments  ",
        reviewed_at="2026-06-01T10:00:00+00:00",
    )

    transaction = report["transactions"][0]
    breakdown = report["cash_flow_statement"]["operating"]["expense_breakdown"]
    assert result["category_display"] == "Supplier Payments"
    assert transaction["accounting_category"] == "expense_transfer_out"
    assert transaction["category_group"] == "Expenses"
    assert transaction["pnl_side"] == "expense"
    assert transaction["category_display"] == "Supplier Payments"
    assert transaction["category_subgroup"] == "Supplier Payments"
    assert breakdown["Supplier Payments"] == {"total": 1000.0, "count": 1}


def test_blank_custom_classification_label_falls_back_to_preset():
    report = _classification_report()

    result = statements._classify_report_transactions(
        report,
        "tx-1",
        "expense_transfer_out",
        "single",
        custom_category_label=statements._clean_custom_category_label("   "),
        reviewed_at="2026-06-01T10:00:00+00:00",
    )

    transaction = report["transactions"][0]
    assert result["category_display"] == "Transfer Sent"
    assert transaction["category_display"] == "Transfer Sent"
    assert transaction["category_subgroup"] == "Transfers"


def test_custom_classification_label_is_trimmed_limited_and_validated():
    long_label = "  Supplier   Payments " + ("x" * 100)

    assert statements._clean_custom_category_label(long_label) == "Supplier Payments " + ("x" * 62)
    with pytest.raises(HTTPException) as exc_info:
        statements._clean_custom_category_label(" !!! ")

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["code"] == "INVALID_CUSTOM_LABEL"


def test_similar_classification_does_not_mix_transfer_direction():
    report = _classification_report()

    result = statements._classify_report_transactions(
        report,
        "tx-1",
        "expense_transfer_out",
        "similar",
        reviewed_at="2026-06-01T10:00:00+00:00",
    )

    assert set(result["affected_transaction_ids"]) == {"tx-1", "tx-2"}
    assert report["transactions"][2]["accounting_category"] == "review_transfer_in"
    assert report["transactions"][2]["requires_user_review"] is True


def test_single_classification_can_edit_already_classified_transaction():
    report = _classification_report()
    report["transactions"][0].update({
        "accounting_category": "expense_fuel",
        "category_display": "Fuel",
        "category_group": "Expenses",
        "category_subgroup": "Fuel",
        "requires_user_review": False,
        "review_status": "reviewed",
        "user_classified": True,
    })

    result = statements._classify_report_transactions(
        report,
        "tx-1",
        "expense_transfer_out",
        "single",
        reviewed_at="2026-06-01T10:00:00+00:00",
    )

    assert result["affected_transaction_ids"] == ["tx-1"]
    assert result["affected_count"] == 1
    assert report["transactions"][0]["category_display"] == "Transfer Sent"
    assert report["transactions"][0]["requires_user_review"] is False
    assert report["transactions"][0]["review_status"] == "reviewed"
    assert report["transactions"][1]["accounting_category"] == "review_transfer_out"
    assert report["transactions"][1]["requires_user_review"] is True


def test_parser_engine_previews_edit_without_mutating_report():
    report = _classification_report()
    report["transactions"][0].update({
        "accounting_category": "expense_fuel",
        "category_display": "Fuel",
        "category_group": "Expenses",
        "category_subgroup": "Fuel",
        "requires_user_review": False,
        "review_status": "reviewed",
        "user_classified": True,
    })

    preview = preview_manual_classification(
        report,
        "tx-1",
        "expense_transfer_out",
        "single",
    )

    assert preview["operation_type"] == "edit"
    assert preview["affected_transaction_ids"] == ["tx-1"]
    assert report["transactions"][0]["category_display"] == "Fuel"


def test_parser_engine_similar_updates_only_review_eligible_matches():
    report = _classification_report()
    report["transactions"][1].update({
        "accounting_category": "expense_fuel",
        "category_display": "Fuel",
        "category_group": "Expenses",
        "category_subgroup": "Fuel",
        "requires_user_review": False,
        "review_status": "reviewed",
        "user_classified": True,
    })

    result = apply_manual_classification(
        report,
        "tx-1",
        "expense_transfer_out",
        "similar",
        reviewed_at="2026-06-01T10:00:00+00:00",
    )

    assert result["operation_type"] == "classify"
    assert result["affected_transaction_ids"] == ["tx-1"]
    assert report["transactions"][0]["category_display"] == "Transfer Sent"
    assert report["transactions"][1]["accounting_category"] == "expense_fuel"


def test_invalid_classification_category_is_rejected():
    with pytest.raises(HTTPException) as exc_info:
        statements._classify_report_transactions(
            _classification_report(),
            "tx-1",
            "review_transfer_out",
            "single",
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["code"] == "INVALID_CATEGORY"


class FakeScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeScalars:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class FakeListResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return FakeScalars(self.values)


class FakeClassificationDb:
    def __init__(self, job, custom_label=None):
        self.job = job
        self.custom_label = custom_label
        self.execute_count = 0
        self.added = []
        self.committed = False
        self.flushed = False
        self.rolled_back = False

    async def execute(self, query):
        self.execute_count += 1
        if self.execute_count == 1:
            return FakeScalarResult(self.job)
        return FakeScalarResult(self.custom_label)

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        self.flushed = True

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True


class FakeDownloadDb:
    def __init__(self, job):
        self.job = job
        self.committed = False

    async def execute(self, query):
        return FakeScalarResult(self.job)

    async def commit(self):
        self.committed = True


class FakeTask:
    def __init__(self):
        self.calls = []

    def apply_async(self, args=None, kwargs=None):
        self.calls.append({"args": args, "kwargs": kwargs})
        return SimpleNamespace(id="task-1")


class FakeTaskResultSource:
    def __init__(self, state, result=None):
        self.state = state
        self.result = result

    def AsyncResult(self, task_id):
        return SimpleNamespace(state=self.state, result=self.result)


async def fake_classification_report_download(storage_key):
    return json.dumps(_classification_report()).encode("utf-8")


async def fake_classification_load_report(job, redis):
    return _classification_report()


async def fake_classification_save_report(job, report, redis):
    job.saved_report = report


async def fake_mark_resolved(transaction_ids, method, db, *, user_id=None, job_id=None):
    db.resolved = {
        "transaction_ids": list(transaction_ids),
        "method": method,
        "user_id": user_id,
        "job_id": job_id,
    }
    return len(transaction_ids)


def auth_user(plan="business"):
    return {"sub": "user-1", "profile": SimpleNamespace(plan=plan)}


@pytest.mark.asyncio
async def test_classification_endpoint_saves_synchronously(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
        requires_review_count=3,
    )
    db = FakeClassificationDb(job)
    monkeypatch.setattr(statements, "load_report", fake_classification_load_report)
    monkeypatch.setattr(statements, "save_report", fake_classification_save_report)
    monkeypatch.setattr(statements, "mark_resolved", fake_mark_resolved)

    response = await statements.classify_report_transactions(
        job_id,
        {
            "transaction_id": "tx-1",
            "accounting_category": "expense_transfer_out",
            "scope": "similar",
        },
        db,
        auth_user("business"),
    )

    assert response["status"] == "completed"
    assert response["operation_type"] == "classify"
    assert response["affected_transaction_ids"] == ["tx-1", "tx-2"]
    assert response["affected_count"] == 2
    assert response["unresolved_count"] == 1
    assert response["pdf_updated"] is False
    assert db.resolved == {
        "transaction_ids": ["tx-1", "tx-2"],
        "method": "bulk",
        "user_id": "user-1",
        "job_id": job_id,
    }
    assert db.committed is True


@pytest.mark.asyncio
async def test_json_download_does_not_regenerate_pdf(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
    )
    db = FakeDownloadDb(job)

    async def fail_upload_file(*args, **kwargs):
        raise AssertionError("JSON download should not upload a PDF")

    def fail_render(report):
        raise AssertionError("JSON download should not render a PDF")

    async def fake_presigned_url(storage_key, expiry_seconds=300):
        assert storage_key == job.json_report_key
        return "https://signed.example/report.json"

    monkeypatch.setattr(statements, "upload_file", fail_upload_file)
    monkeypatch.setattr(statements, "_render_full_report_pdf_bytes", fail_render)
    monkeypatch.setattr(statements, "generate_presigned_url", fake_presigned_url)

    response = await statements.download_report(job_id, "json", db, auth_user())

    assert response["download_url"] == "https://signed.example/report.json"
    assert response["format"] == "json"
    assert db.committed is False


@pytest.mark.asyncio
async def test_pdf_download_regenerates_and_uploads_before_signing(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key=None,
    )
    db = FakeDownloadDb(job)
    report = {
        "cash_flow_statement": {"account": {}, "period": {}, "unresolved": {}},
        "dashboard_summary": {"monthly_breakdown": []},
    }
    calls = {}

    async def fake_load_report(load_job, redis):
        assert load_job is job
        return report

    def fake_render(render_report):
        calls["render_report"] = render_report
        return b"%PDF regenerated"

    async def fake_upload_file(file_bytes, storage_key, content_type, metadata=None):
        calls["upload"] = {
            "file_bytes": file_bytes,
            "storage_key": storage_key,
            "content_type": content_type,
            "metadata": metadata,
        }
        return True

    async def fake_presigned_url(storage_key, expiry_seconds=300):
        calls["signed_key"] = storage_key
        return "https://signed.example/report.pdf"

    monkeypatch.setattr(statements, "load_report", fake_load_report)
    monkeypatch.setattr(statements, "_render_full_report_pdf_bytes", fake_render)
    monkeypatch.setattr(statements, "upload_file", fake_upload_file)
    monkeypatch.setattr(statements, "generate_presigned_url", fake_presigned_url)

    response = await statements.download_report(job_id, "pdf", db, auth_user())

    expected_key = f"reports/user-1/{job_id}/report.pdf"
    assert calls["render_report"] == report
    assert calls["upload"]["file_bytes"] == b"%PDF regenerated"
    assert calls["upload"]["storage_key"] == expected_key
    assert calls["upload"]["content_type"] == "application/pdf"
    assert calls["signed_key"] == expected_key
    assert job.pdf_report_key == expected_key
    assert db.committed is True
    assert response["download_url"] == "https://signed.example/report.pdf"
    assert response["format"] == "pdf"


@pytest.mark.asyncio
async def test_classification_endpoint_saves_custom_label(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
        requires_review_count=3,
    )
    db = FakeClassificationDb(job)
    monkeypatch.setattr(statements, "load_report", fake_classification_load_report)
    monkeypatch.setattr(statements, "save_report", fake_classification_save_report)
    monkeypatch.setattr(statements, "mark_resolved", fake_mark_resolved)

    response = await statements.classify_report_transactions(
        job_id,
        {
            "transaction_id": "tx-1",
            "accounting_category": "expense_transfer_out",
            "scope": "single",
            "custom_category_label": "  Supplier   Payments  ",
        },
        db,
        auth_user("free"),
    )

    assert response["status"] == "completed"
    assert response["operation_type"] == "classify"
    assert response["category_display"] == "Supplier Payments"
    assert db.flushed is True
    assert db.committed is True
    assert len(db.added) == 1
    saved_label = db.added[0]
    assert saved_label.user_id == "user-1"
    assert saved_label.accounting_category == "expense_transfer_out"
    assert saved_label.label == "Supplier Payments"
    assert saved_label.normalized_label == "supplier payments"


@pytest.mark.asyncio
async def test_classification_endpoint_rejects_bulk_on_free_plan(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
        requires_review_count=3,
    )
    db = FakeClassificationDb(job)

    with pytest.raises(HTTPException) as exc_info:
        await statements.classify_report_transactions(
            job_id,
            {
                "transaction_id": "tx-1",
                "accounting_category": "expense_transfer_out",
                "scope": "similar",
            },
            db,
            auth_user("free"),
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["code"] == "FEATURE_NOT_ON_PLAN"
    assert exc_info.value.detail["feature"] == "bulk_classification"


@pytest.mark.asyncio
async def test_classification_endpoint_rejects_edit_on_free_plan(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
        requires_review_count=3,
    )
    report = _classification_report()
    report["transactions"][0].update({
        "accounting_category": "expense_fuel",
        "category_display": "Fuel",
        "category_group": "Expenses",
        "category_subgroup": "Fuel",
        "requires_user_review": False,
        "review_status": "reviewed",
        "user_classified": True,
    })

    async def fake_load_report(load_job, redis):
        assert load_job is job
        return report

    db = FakeClassificationDb(job)
    monkeypatch.setattr(statements, "load_report", fake_load_report)

    with pytest.raises(HTTPException) as exc_info:
        await statements.classify_report_transactions(
            job_id,
            {
                "transaction_id": "tx-1",
                "accounting_category": "expense_transfer_out",
                "scope": "single",
            },
            db,
            auth_user("free"),
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["code"] == "FEATURE_NOT_ON_PLAN"
    assert exc_info.value.detail["feature"] == "classification_edit"


@pytest.mark.asyncio
async def test_classification_endpoint_allows_edit_on_business_plan(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
        requires_review_count=3,
    )
    report = _classification_report()
    report["transactions"][0].update({
        "accounting_category": "expense_fuel",
        "category_display": "Fuel",
        "category_group": "Expenses",
        "category_subgroup": "Fuel",
        "requires_user_review": False,
        "review_status": "reviewed",
        "user_classified": True,
    })

    async def fake_load_report(load_job, redis):
        assert load_job is job
        return report

    db = FakeClassificationDb(job)
    monkeypatch.setattr(statements, "load_report", fake_load_report)
    monkeypatch.setattr(statements, "save_report", fake_classification_save_report)
    monkeypatch.setattr(statements, "mark_resolved", fake_mark_resolved)

    response = await statements.classify_report_transactions(
        job_id,
        {
            "transaction_id": "tx-1",
            "accounting_category": "expense_transfer_out",
            "scope": "single",
        },
        db,
        auth_user("business"),
    )

    assert response["status"] == "completed"
    assert response["operation_type"] == "edit"
    assert response["affected_transaction_ids"] == ["tx-1"]
    assert db.resolved["method"] == "manual"
    assert db.committed is True


@pytest.mark.asyncio
async def test_classification_endpoint_allows_bulk_on_practice_plan(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
        requires_review_count=3,
    )
    db = FakeClassificationDb(job)
    monkeypatch.setattr(statements, "load_report", fake_classification_load_report)
    monkeypatch.setattr(statements, "save_report", fake_classification_save_report)
    monkeypatch.setattr(statements, "mark_resolved", fake_mark_resolved)

    response = await statements.classify_report_transactions(
        job_id,
        {
            "transaction_id": "tx-1",
            "accounting_category": "expense_transfer_out",
            "scope": "similar",
        },
        db,
        auth_user("practice"),
    )

    assert response["status"] == "completed"
    assert response["operation_type"] == "classify"
    assert response["affected_transaction_ids"] == ["tx-1", "tx-2"]
    assert db.resolved["method"] == "bulk"


@pytest.mark.asyncio
async def test_classification_task_status_returns_completed_result(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(id=uuid.UUID(job_id), user_id="user-1")
    task_result = {
        "job_id": job_id,
        "status": "completed",
        "operation_type": "edit",
        "affected_transaction_ids": ["tx-1"],
        "affected_count": 1,
    }
    monkeypatch.setattr(
        statements,
        "classify_report_transactions_task",
        FakeTaskResultSource("SUCCESS", task_result),
    )

    response = await statements.get_classification_task_status(
        job_id,
        "task-1",
        FakeClassificationDb(job),
        auth_user("business"),
    )

    assert response["status"] == "completed"
    assert response["result"] == task_result


@pytest.mark.asyncio
async def test_classification_task_status_returns_failed(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(id=uuid.UUID(job_id), user_id="user-1")
    monkeypatch.setattr(
        statements,
        "classify_report_transactions_task",
        FakeTaskResultSource("FAILURE", RuntimeError("boom")),
    )

    response = await statements.get_classification_task_status(
        job_id,
        "task-1",
        FakeClassificationDb(job),
        auth_user("business"),
    )

    assert response["status"] == "failed"
    assert response["error"] == "Classification failed. Please try again."


@pytest.mark.asyncio
async def test_custom_label_reuse_increments_existing_label():
    existing = SimpleNamespace(
        label="Supplier payments",
        use_count=2,
        updated_at=None,
    )
    db = FakeClassificationDb(job=None, custom_label=existing)
    db.execute_count = 1

    result = await statements._upsert_custom_category_label(
        db,
        "user-1",
        "expense_transfer_out",
        "Supplier Payments",
    )

    assert result is existing
    assert existing.label == "Supplier Payments"
    assert existing.use_count == 3
    assert existing.updated_at is not None
    assert db.added == []


@pytest.mark.asyncio
async def test_list_custom_category_labels_returns_user_labels():
    now = statements.datetime.now(statements.timezone.utc)
    labels = [
        SimpleNamespace(
            id=uuid.uuid4(),
            accounting_category="expense_transfer_out",
            label="Supplier Payments",
            use_count=2,
            created_at=now,
            updated_at=now,
        )
    ]

    class FakeLabelListDb:
        async def execute(self, query):
            return FakeListResult(labels)

    response = await statements.list_custom_category_labels(
        "expense_transfer_out",
        FakeLabelListDb(),
        {"sub": "user-1"},
    )

    assert response["labels"] == [
        {
            "id": str(labels[0].id),
            "accounting_category": "expense_transfer_out",
            "label": "Supplier Payments",
            "use_count": 2,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }
    ]


@pytest.mark.asyncio
async def test_classification_endpoint_fails_when_save_unavailable(monkeypatch):
    job_id = str(uuid.uuid4())
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
        requires_review_count=3,
    )
    db = FakeClassificationDb(job)

    monkeypatch.setattr(statements, "load_report", fake_classification_load_report)

    async def fail_save_report(job, report, redis):
        raise RuntimeError("storage down")

    monkeypatch.setattr(statements, "save_report", fail_save_report)

    with pytest.raises(HTTPException) as exc_info:
        await statements.classify_report_transactions(
            job_id,
            {
                "transaction_id": "tx-1",
                "accounting_category": "expense_transfer_out",
                "scope": "single",
            },
            db,
            auth_user("free"),
        )

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail["code"] == "CLASSIFICATION_SAVE_FAILED"
    assert db.committed is False
    assert db.rolled_back is True


@pytest.mark.asyncio
async def test_classification_endpoint_rejects_incomplete_or_unknown_job():
    job_id = str(uuid.uuid4())
    incomplete_db = FakeClassificationDb(SimpleNamespace(status=JobStatus.PROCESSING))

    with pytest.raises(HTTPException) as incomplete:
        await statements.classify_report_transactions(
            job_id,
            {"transaction_id": "tx-1", "accounting_category": "expense_transfer_out"},
            incomplete_db,
            auth_user("free"),
        )

    with pytest.raises(HTTPException) as missing:
        await statements.classify_report_transactions(
            job_id,
            {"transaction_id": "tx-1", "accounting_category": "expense_transfer_out"},
            FakeClassificationDb(None),
            auth_user("free"),
        )

    assert incomplete.value.status_code == 400
    assert incomplete.value.detail["code"] == "JOB_NOT_COMPLETE"
    assert missing.value.status_code == 404
    assert missing.value.detail["code"] == "JOB_NOT_FOUND"


class FakeSyncQuery:
    def __init__(self, job):
        self.job = job

    def filter(self, *args):
        return self

    def first(self):
        return self.job


class FakeSyncDb:
    def __init__(self, job):
        self.job = job
        self.committed = False
        self.rolled_back = False
        self.closed = False
        self.executed_queries = []

    def query(self, model):
        return FakeSyncQuery(self.job)

    def execute(self, query):
        self.executed_queries.append(query)
        return SimpleNamespace(rowcount=2)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class FakeBody:
    def __init__(self, content):
        self.content = content

    def read(self):
        return self.content


class FakeStorageClient:
    def __init__(self, report):
        self.report = report
        self.puts = []

    def get_object(self, Bucket, Key):
        return {"Body": FakeBody(json.dumps(self.report).encode("utf-8"))}

    def put_object(self, **kwargs):
        self.puts.append(kwargs)


def test_classification_task_updates_json_cache_and_review_count(monkeypatch):
    job_id = str(uuid.uuid4())
    report = _classification_report()
    job = SimpleNamespace(
        id=uuid.UUID(job_id),
        user_id="user-1",
        status=JobStatus.COMPLETED,
        json_report_key="reports/user-1/report.json",
        pdf_report_key="reports/user-1/report.pdf",
        requires_review_count=3,
    )
    db = FakeSyncDb(job)
    storage = FakeStorageClient(report)
    result = parse_tasks._process_classification_update(
        job_id,
        "user-1",
        "tx-1",
        "expense_transfer_out",
        "similar",
        db_session=db,
        storage_client=storage,
    )

    assert result["status"] == "completed"
    assert result["affected_count"] == 2
    assert job.requires_review_count == 1
    saved_report = json.loads(storage.puts[0]["Body"].decode("utf-8"))
    assert job.latest_net_position == extract_latest_net_position(saved_report)
    assert db.committed is True
    assert db.rolled_back is False
    assert len(db.executed_queries) == 1
    assert [put["ContentType"] for put in storage.puts] == ["application/json"]


def test_reference_transfer_rebuilds_unresolved_summary_after_apply():
    report = _classification_report()
    report["transactions"][0].update({
        "accounting_category": "expense_transfer_out",
        "category_display": "Transfer Sent",
        "category_group": "Expenses",
        "category_subgroup": "Transfers",
        "pnl_side": "expense",
        "in_pnl": True,
        "requires_user_review": False,
        "pre_classified_from_reference": True,
    })

    reference_transfer._refresh_report_after_classification(report)

    unresolved = report["cash_flow_statement"]["unresolved"]
    assert unresolved["count"] == 2
    assert all(
        transaction["transaction_id"] != "tx-1"
        for transaction in unresolved["transactions"]
    )
    assert report["summary"]["requires_review"] == 2
    assert report["summary"]["accounting_review_pending"] == 2


def test_reference_transfer_excludes_resolved_review_categories_from_unresolved():
    report = _classification_report()
    for transaction in report["transactions"]:
        transaction.update({
            "requires_user_review": False,
            "pre_classified_from_reference": True,
        })

    reference_transfer._refresh_report_after_classification(report)

    unresolved = report["cash_flow_statement"]["unresolved"]
    assert unresolved["count"] == 0
    assert unresolved["transactions"] == []
    assert unresolved["warning"] is None
    assert report["summary"]["requires_review"] == 0
    assert report["summary"]["accounting_review_pending"] == 0


def test_reference_transfer_skips_review_category_mappings():
    parser_path = str(STATEMENT_PARSER_PATH)
    if parser_path not in sys.path:
        sys.path.insert(0, parser_path)

    from reference_transfer_engine import extract_classification_mappings

    mappings = extract_classification_mappings([
        {
            "transaction_id": "ref-review",
            "counterparty_name": "Ada",
            "direction": "debit",
            "transaction_type": "transfer_out",
            "accounting_category": "review_transfer_out",
            "category_display": "Transfer Sent - Review Required",
            "category_subgroup": "Transfers",
            "requires_user_review": False,
            "pre_classified_from_reference": True,
            "confidence": "high",
        },
        {
            "transaction_id": "ref-final",
            "counterparty_name": "Bola",
            "direction": "debit",
            "transaction_type": "transfer_out",
            "accounting_category": "expense_transfer_out",
            "category_display": "Supplier Payments",
            "category_group": "Expenses",
            "category_subgroup": "Supplier Payments",
            "requires_user_review": False,
            "user_classified": True,
            "confidence": "medium",
            "pnl_side": "expense",
            "in_pnl": True,
        },
    ])

    assert "debit|ADA|transfer_out" not in mappings
    assert mappings["debit|BOLA|transfer_out"]["category_subgroup"] == "Supplier Payments"


def test_reference_transfer_exact_fingerprint_classifies_no_counterparty_rows():
    parser_path = str(STATEMENT_PARSER_PATH)
    if parser_path not in sys.path:
        sys.path.insert(0, parser_path)

    from reference_transfer_engine import (
        apply_reference_classifications,
        compute_coverage_preview,
        extract_classification_mappings,
    )

    reference = [
        {
            "transaction_id": "ref-1",
            "trans_date": "2026-05-10",
            "description_raw": "Opaque transfer reference ABC123",
            "counterparty_name": None,
            "direction": "credit",
            "transaction_type": "transfer_in",
            "debit": 0,
            "credit": 50000,
            "accounting_category": "income_transfer_in",
            "category_display": "Business Revenue",
            "category_group": "Income",
            "category_subgroup": "Business Revenue",
            "requires_user_review": False,
            "user_classified": True,
            "confidence": "medium",
            "pnl_side": "income",
            "in_pnl": True,
        }
    ]
    target = [
        {
            "transaction_id": "target-1",
            "trans_date": "2026-05-10",
            "description_raw": "Opaque transfer reference ABC123",
            "counterparty_name": None,
            "direction": "credit",
            "transaction_type": "transfer_in",
            "debit": 0,
            "credit": 50000,
            "accounting_category": "unresolved_needs_review",
            "requires_user_review": True,
            "confidence": "medium",
        }
    ]

    mappings = extract_classification_mappings(reference)
    preview = compute_coverage_preview(target, mappings)
    updated, audit = apply_reference_classifications(
        target,
        mappings,
        ["target-1"],
        "reference-job",
        "2026-05-01",
        "2026-05-31",
    )

    assert preview["will_classify_count"] == 1
    assert audit["target-1"]["new_category"] == "income_transfer_in"
    assert updated[0]["requires_user_review"] is False
    assert updated[0]["category_subgroup"] == "Business Revenue"
    assert updated[0]["classification_source"] == "reference_transfer"


def test_reference_transfer_exact_fingerprint_ignores_high_confidence_only_rows():
    parser_path = str(STATEMENT_PARSER_PATH)
    if parser_path not in sys.path:
        sys.path.insert(0, parser_path)

    from reference_transfer_engine import compute_coverage_preview, extract_classification_mappings

    reference = [
        {
            "transaction_id": "ref-1",
            "trans_date": "2026-05-10",
            "description_raw": "Opaque transfer reference ABC123",
            "counterparty_name": None,
            "direction": "credit",
            "transaction_type": "transfer_in",
            "debit": 0,
            "credit": 50000,
            "accounting_category": "income_transfer_in",
            "category_display": "Transfer Received",
            "category_group": "Income",
            "category_subgroup": "Transfers",
            "requires_user_review": False,
            "confidence": "high",
            "pnl_side": "income",
            "in_pnl": True,
        }
    ]
    target = [
        {
            "transaction_id": "target-1",
            "trans_date": "2026-05-10",
            "description_raw": "Opaque transfer reference ABC123",
            "counterparty_name": None,
            "direction": "credit",
            "transaction_type": "transfer_in",
            "debit": 0,
            "credit": 50000,
            "accounting_category": "unresolved_needs_review",
            "requires_user_review": True,
            "confidence": "medium",
        }
    ]

    mappings = extract_classification_mappings(reference)
    preview = compute_coverage_preview(target, mappings)

    assert mappings == {}
    assert preview["will_classify_count"] == 0


def test_reference_transfer_user_confirmed_gambling_return_is_transferable():
    parser_path = str(STATEMENT_PARSER_PATH)
    if parser_path not in sys.path:
        sys.path.insert(0, parser_path)

    from reference_transfer_engine import apply_reference_classifications, extract_classification_mappings

    report = _classification_report()
    report["transactions"][2].update({
        "trans_date": "2026-05-10",
        "description_raw": "Betting payout ABC",
        "counterparty_name": None,
        "direction": "credit",
        "transaction_type": "transfer_in",
        "credit": 3000,
        "debit": 0,
    })
    reference = [
        {
            "transaction_id": "ref-gambling",
            "trans_date": "2026-05-10",
            "description_raw": "Betting payout ABC",
            "counterparty_name": None,
            "direction": "credit",
            "transaction_type": "transfer_in",
            "debit": 0,
            "credit": 3000,
            "accounting_category": "income_gambling_return",
            "category_display": "Gambling Returns",
            "category_group": "Income",
            "category_subgroup": "Gambling",
            "requires_user_review": False,
            "user_classified": True,
            "confidence": "medium",
            "pnl_side": "income",
            "in_pnl": False,
        }
    ]

    mappings = extract_classification_mappings(reference)
    updated, audit = apply_reference_classifications(
        report["transactions"],
        mappings,
        ["tx-3"],
        "reference-job",
        "2026-04-01",
        "2026-04-30",
    )
    report["transactions"] = updated
    reference_transfer._refresh_report_after_classification(report)

    transaction = report["transactions"][2]
    assert audit["tx-3"]["new_category"] == "income_gambling_return"
    assert transaction["requires_user_review"] is False
    assert transaction["pre_classified_from_reference"] is True
    assert report["cash_flow_statement"]["gambling"]["total_returned"] == 3000
    assert report["cash_flow_statement"]["operating"]["total_income"] == 0


def test_reference_transfer_final_category_rebuilds_operating_breakdown():
    parser_path = str(STATEMENT_PARSER_PATH)
    if parser_path not in sys.path:
        sys.path.insert(0, parser_path)

    from reference_transfer_engine import apply_reference_classifications

    report = _classification_report()
    mappings = {
        "debit|ADA|transfer_out": {
            "counterparty_name": "Ada",
            "direction": "debit",
            "transaction_type": "transfer_out",
            "accounting_category": "expense_transfer_out",
            "category_display": "Supplier Payments",
            "category_group": "Expenses",
            "category_subgroup": "Supplier Payments",
            "pnl_side": "expense",
            "in_pnl": True,
            "source_confidence": "medium",
            "was_user_classified": True,
        }
    }

    updated, audit = apply_reference_classifications(
        report["transactions"],
        mappings,
        ["tx-1"],
        "reference-job",
        "2026-04-01",
        "2026-04-30",
    )
    report["transactions"] = updated
    reference_transfer._refresh_report_after_classification(report)

    transaction = report["transactions"][0]
    breakdown = report["cash_flow_statement"]["operating"]["expense_breakdown"]
    assert audit["tx-1"]["new_category"] == "expense_transfer_out"
    assert transaction["requires_user_review"] is False
    assert transaction["pre_classified_from_reference"] is True
    assert transaction["review_status"] == "pre_classified"
    assert transaction["classification_source"] == "reference_transfer"
    assert transaction["category_subgroup"] == "Supplier Payments"
    assert breakdown["Supplier Payments"] == {"total": 1000.0, "count": 1}
    assert report["cash_flow_statement"]["unresolved"]["count"] == 2
