from io import BytesIO
from types import SimpleNamespace
from datetime import datetime, timezone
import uuid

import pytest
from fastapi import HTTPException, UploadFile

from app.middleware.rate_limiter import limiter
from app.routers import statements
from app.utils.file_validator import validate_upload


@pytest.mark.asyncio
async def test_fake_pdf_rejected_by_magic_bytes():
    upload = UploadFile(filename="fake.pdf", file=BytesIO(b"this is not a pdf"))

    with pytest.raises(HTTPException) as exc_info:
        await validate_upload(upload)

    assert exc_info.value.status_code == 415
    assert exc_info.value.detail["code"] == "INVALID_FILE_TYPE"


@pytest.mark.asyncio
async def test_upload_rejects_path_like_filename():
    upload = UploadFile(filename="../statement.pdf", file=BytesIO(b"%PDF-1.7\n"))

    with pytest.raises(HTTPException) as exc_info:
        await validate_upload(upload)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["code"] == "INVALID_FILENAME"


@pytest.mark.asyncio
async def test_upload_rejects_oversized_file(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "max_file_size_mb", 1)
    upload = UploadFile(
        filename="statement.pdf",
        file=BytesIO(b"%PDF-1.7\n" + (b"x" * (1024 * 1024 + 1))),
    )

    with pytest.raises(HTTPException) as exc_info:
        await validate_upload(upload)

    assert exc_info.value.status_code == 413
    assert exc_info.value.detail["code"] == "FILE_TOO_LARGE"


def test_upload_route_has_rate_limit():
    limits = limiter._route_limits.get("app.routers.statements.upload_statement")

    assert limits
    assert str(limits[0].limit) == "5 per 1 minute"


def test_report_name_is_trimmed_and_limited():
    name = statements._clean_report_name("  March   cash flow review " + ("x" * 150))

    assert name == "March cash flow review " + ("x" * 97)
    assert len(name) == 120
    assert statements._clean_report_name("   ") is None


def test_job_summary_includes_client_display_fields():
    account_id = uuid.uuid4()
    job = SimpleNamespace(
        id=uuid.uuid4(),
        status=SimpleNamespace(value="completed"),
        report_name="May report",
        original_filename="statement.pdf",
        detected_platform="opay",
        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        transaction_count=12,
        reconciliation_status="PASS",
        client_account_id=account_id,
    )

    formatted = statements._format_job_summary(job, ("Adewale Trading", "#3b82f6"))

    assert formatted["client_account_id"] == str(account_id)
    assert formatted["client_account_name"] == "Adewale Trading"
    assert formatted["client_account_colour"] == "#3b82f6"


def test_job_summary_handles_unassigned_client():
    job = SimpleNamespace(
        id=uuid.uuid4(),
        status=SimpleNamespace(value="pending"),
        report_name=None,
        original_filename="statement.pdf",
        detected_platform=None,
        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        transaction_count=None,
        reconciliation_status=None,
        client_account_id=None,
    )

    formatted = statements._format_job_summary(job)

    assert formatted["client_account_id"] is None
    assert formatted["client_account_name"] is None
    assert formatted["client_account_colour"] is None


@pytest.mark.asyncio
async def test_upload_cleans_up_storage_when_queueing_fails(monkeypatch):
    cleanup = {"called": False}
    usage_recorded = {"called": False}

    class FakeRedis:
        async def get(self, key):
            return None

        async def setex(self, key, seconds, value):
            return True

        async def delete(self, key):
            return True

    class FakeDb:
        def add(self, item):
            self.item = item

        async def flush(self):
            return None

        async def commit(self):
            return None

        async def rollback(self):
            return None

    class FakeTask:
        def apply_async(self, *args, **kwargs):
            raise ConnectionError("broker down")

    async def fake_upload_file(*args, **kwargs):
        return True

    async def fake_delete_file(storage_key):
        cleanup["called"] = True
        return True

    async def fake_check_upload_allowed(*args, **kwargs):
        return {
            "allowed": True,
            "uploads_used": 0,
            "uploads_limit": 5,
            "pages_used": 0,
            "pages_limit": 50,
            "pages_to_add": 1,
        }

    async def fake_record_upload_usage(*args, **kwargs):
        usage_recorded["called"] = True

    monkeypatch.setattr(statements, "upload_file", fake_upload_file)
    monkeypatch.setattr(statements, "delete_file", fake_delete_file)
    monkeypatch.setattr(statements, "parse_statement_task", FakeTask())
    monkeypatch.setattr(statements, "check_upload_allowed", fake_check_upload_allowed)
    monkeypatch.setattr(statements, "record_upload_usage", fake_record_upload_usage)

    upload = UploadFile(filename="statement.pdf", file=BytesIO(b"%PDF-1.7\n"))
    fake_db = FakeDb()

    with pytest.raises(HTTPException) as exc_info:
        await statements.upload_statement.__wrapped__(
            request=SimpleNamespace(),
            file=upload,
            report_name="  March business report  ",
            db=fake_db,
            redis=FakeRedis(),
            current_user={
                "sub": "user-1",
                "profile": SimpleNamespace(statements_this_month=0, plan="business"),
            },
        )

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail["code"] == "UPLOAD_FAILED"
    assert cleanup["called"] is True
    assert fake_db.item.report_name == "March business report"
    assert usage_recorded["called"] is False


@pytest.mark.asyncio
async def test_upload_rejects_when_plan_limit_exceeded_before_storage(monkeypatch):
    storage_called = {"called": False}
    redis_called = {"called": False}

    class FakeRedis:
        async def get(self, key):
            redis_called["called"] = True
            return None

    class FakeDb:
        pass

    async def fake_check_upload_allowed(user_id, plan, pages_to_add, db):
        return {
            "allowed": False,
            "reason": "PAGE_LIMIT_REACHED",
            "message": "No pages remaining",
            "uploads_used": 1,
            "uploads_limit": 5,
            "pages_used": 50,
            "pages_limit": 50,
            "reset_date": "2026-06-30T00:00:00+00:00",
        }

    async def fake_upload_file(*args, **kwargs):
        storage_called["called"] = True

    monkeypatch.setattr(statements, "check_upload_allowed", fake_check_upload_allowed)
    monkeypatch.setattr(statements, "upload_file", fake_upload_file)

    upload = UploadFile(filename="statement.pdf", file=BytesIO(b"%PDF-1.7\n"))

    with pytest.raises(HTTPException) as exc_info:
        await statements.upload_statement.__wrapped__(
            request=SimpleNamespace(),
            file=upload,
            report_name=None,
            client_account_id=None,
            db=FakeDb(),
            redis=FakeRedis(),
            current_user={
                "sub": "user-1",
                "profile": SimpleNamespace(statements_this_month=0, plan="business"),
            },
        )

    assert exc_info.value.status_code == 429
    assert exc_info.value.detail == {
        "code": "PAGE_LIMIT_REACHED",
        "message": "No pages remaining",
        "uploads_used": 1,
        "uploads_limit": 5,
        "pages_used": 50,
        "pages_limit": 50,
        "reset_date": "2026-06-30T00:00:00+00:00",
        "upgrade_url": "/pricing",
    }
    assert storage_called["called"] is False
    assert redis_called["called"] is False


@pytest.mark.asyncio
async def test_upload_sets_page_count_and_records_usage_after_success(monkeypatch):
    recorded_usage = []

    class FakeRedis:
        async def get(self, key):
            return None

        async def setex(self, key, seconds, value):
            return True

    class FakeDb:
        def add(self, item):
            self.item = item

        async def flush(self):
            return None

        async def commit(self):
            self.committed = True

        async def rollback(self):
            self.rolled_back = True

    class FakeTask:
        def __init__(self):
            self.queued = False

        def apply_async(self, *args, **kwargs):
            self.queued = True

    async def fake_check_upload_allowed(user_id, plan, pages_to_add, db):
        return {
            "allowed": True,
            "uploads_used": 0,
            "uploads_limit": 5,
            "pages_used": 0,
            "pages_limit": 50,
            "pages_to_add": pages_to_add,
        }

    async def fake_record_upload_usage(user_id, plan, pages_to_add, db):
        recorded_usage.append((user_id, plan.value, pages_to_add))

    async def fake_upload_file(*args, **kwargs):
        return True

    fake_task = FakeTask()
    monkeypatch.setattr(statements, "check_upload_allowed", fake_check_upload_allowed)
    monkeypatch.setattr(statements, "record_upload_usage", fake_record_upload_usage)
    monkeypatch.setattr(statements, "upload_file", fake_upload_file)
    monkeypatch.setattr(statements, "parse_statement_task", fake_task)

    upload = UploadFile(filename="statement.pdf", file=BytesIO(b"%PDF-1.7\n"))
    fake_db = FakeDb()

    response = await statements.upload_statement.__wrapped__(
        request=SimpleNamespace(),
        file=upload,
        report_name="June report",
        client_account_id=None,
        db=fake_db,
        redis=FakeRedis(),
        current_user={
            "sub": "user-1",
            "profile": SimpleNamespace(statements_this_month=0, plan="business"),
        },
    )

    assert response["status"] == "pending"
    assert fake_db.item.page_count == 1
    assert fake_task.queued is True
    assert recorded_usage == [("user-1", "business", 1)]
