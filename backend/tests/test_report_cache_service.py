import json
import uuid
from types import SimpleNamespace

import pytest
from botocore.exceptions import ClientError

from app.services import report_cache_service


class FakeRedis:
    def __init__(self, cached=None):
        self.cached = cached
        self.get_calls = []
        self.setex_calls = []

    async def get(self, key):
        self.get_calls.append(key)
        return self.cached

    async def setex(self, key, ttl, value):
        self.setex_calls.append((key, ttl, value))


def _job(report_key="reports/job.json"):
    return SimpleNamespace(id=uuid.uuid4(), json_report_key=report_key)


@pytest.mark.asyncio
async def test_load_report_uses_cache(monkeypatch):
    report = {"transactions": [{"transaction_id": "tx-1"}]}
    redis = FakeRedis(json.dumps(report))

    async def fail_download_file(storage_key):
        raise AssertionError("storage should not be read on cache hit")

    monkeypatch.setattr(report_cache_service, "download_file", fail_download_file)

    loaded = await report_cache_service.load_report(_job(), redis)

    assert loaded == report
    assert redis.setex_calls == []


@pytest.mark.asyncio
async def test_load_report_falls_back_to_storage_and_refreshes_cache(monkeypatch):
    report = {"metadata": {"account_number": "123"}}
    redis = FakeRedis()

    async def fake_download_file(storage_key):
        assert storage_key == "reports/job.json"
        return json.dumps(report).encode("utf-8")

    monkeypatch.setattr(report_cache_service, "download_file", fake_download_file)

    job = _job()
    loaded = await report_cache_service.load_report(job, redis)

    assert loaded == report
    assert redis.setex_calls[0][0] == f"full_report:{job.id}"
    assert redis.setex_calls[0][1] == report_cache_service.REPORT_CACHE_TTL_SECONDS


@pytest.mark.asyncio
async def test_save_report_uploads_json_and_refreshes_cache(monkeypatch):
    report = {"dashboard_summary": {"headline": {"net_position": 100}}}
    redis = FakeRedis()
    uploads = []

    async def fake_upload_file(file_bytes, storage_key, content_type):
        uploads.append((file_bytes, storage_key, content_type))

    monkeypatch.setattr(report_cache_service, "upload_file", fake_upload_file)

    job = _job()
    await report_cache_service.save_report(job, report, redis)

    assert uploads[0][1] == "reports/job.json"
    assert uploads[0][2] == "application/json"
    assert json.loads(uploads[0][0].decode("utf-8")) == report
    assert redis.setex_calls[0][0] == f"full_report:{job.id}"


@pytest.mark.asyncio
async def test_load_report_maps_storage_errors_to_503(monkeypatch):
    async def fail_download_file(storage_key):
        raise ClientError(
            {"Error": {"Code": "RequestTimeout", "Message": "timeout"}},
            "GetObject",
        )

    monkeypatch.setattr(report_cache_service, "download_file", fail_download_file)

    with pytest.raises(report_cache_service.ReportLoadError) as exc_info:
        await report_cache_service.load_report(_job(), FakeRedis())

    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "REPORT_STORAGE_UNAVAILABLE"
