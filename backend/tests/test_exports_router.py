import json
import uuid
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app.models.statement import JobStatus, StatementJob, UserProfile
from app.routers import exports


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeDb:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.executed_queries = []

    async def execute(self, query):
        self.executed_queries.append(query)
        return FakeResult(self.results.pop(0) if self.results else None)


class FakeRedis:
    def __init__(self, cached=None):
        self.cached = cached
        self.setex_calls = []
        self.get_calls = []

    async def get(self, key):
        self.get_calls.append(key)
        return self.cached

    async def setex(self, key, ttl, value):
        self.setex_calls.append((key, ttl, value))


def current_user(plan='practice', user_id='user-1'):
    return {
        'sub': user_id,
        'profile': UserProfile(user_id=user_id, plan=plan),
    }


def completed_job(job_id=None, user_id='user-1', json_report_key='reports/job.json'):
    return StatementJob(
        id=job_id or uuid.uuid4(),
        user_id=user_id,
        status=JobStatus.COMPLETED,
        original_filename='statement.pdf',
        json_report_key=json_report_key,
        completed_at=datetime.now(timezone.utc),
    )


def report_payload():
    return {
        'metadata': {
            'account_number': '1234567890',
            'period_start': '2026-02-01',
            'period_end': '2026-02-28',
        },
        'transactions': [
            {
                'transaction_id': 'txn-1',
                'trans_date': '2026-02-02',
                'description_raw': 'Sale',
                'direction': 'credit',
                'debit': 0,
                'credit': 1000,
            },
        ],
    }


async def response_body(response):
    chunks = []
    async for chunk in response.body_iterator:
        chunks.append(chunk)
    return b''.join(chunks)


@pytest.mark.asyncio
async def test_catalog_returns_grouped_formats_for_user_plan():
    job_id = uuid.uuid4()

    response = await exports.get_export_catalog(
        str(job_id),
        db=FakeDb([completed_job(job_id)]),
        current_user=current_user(plan='business'),
    )

    assert response['job_id'] == str(job_id)
    formats = {
        item['key']: item
        for group in response['groups']
        for item in group['formats']
    }
    assert formats['pdf']['is_available'] is True
    assert formats['xlsx']['is_available'] is True
    assert formats['quickbooks']['is_available'] is False


@pytest.mark.asyncio
async def test_catalog_rejects_invalid_job_id():
    with pytest.raises(HTTPException) as exc_info:
        await exports.get_export_catalog(
            'not-a-uuid',
            db=FakeDb(),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail['code'] == 'INVALID_JOB_ID'


@pytest.mark.asyncio
async def test_catalog_rejects_missing_or_incomplete_job():
    with pytest.raises(HTTPException) as exc_info:
        await exports.get_export_catalog(
            str(uuid.uuid4()),
            db=FakeDb([None]),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail['code'] == 'JOB_NOT_FOUND'


@pytest.mark.asyncio
async def test_download_rejects_unknown_format():
    with pytest.raises(HTTPException) as exc_info:
        await exports.download_export(
            str(uuid.uuid4()),
            'unknown',
            db=FakeDb(),
            redis=FakeRedis(),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail['code'] == 'INVALID_FORMAT'


@pytest.mark.asyncio
async def test_download_rejects_pdf_with_existing_endpoint_message():
    job_id = uuid.uuid4()

    with pytest.raises(HTTPException) as exc_info:
        await exports.download_export(
            str(job_id),
            'pdf',
            db=FakeDb(),
            redis=FakeRedis(),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail['code'] == 'PDF_EXPORT_USES_EXISTING_ENDPOINT'
    assert f'/statements/jobs/{job_id}/download/pdf' in exc_info.value.detail['message']


@pytest.mark.asyncio
async def test_download_rejects_unavailable_plan_format():
    with pytest.raises(HTTPException) as exc_info:
        await exports.download_export(
            str(uuid.uuid4()),
            'quickbooks',
            db=FakeDb(),
            redis=FakeRedis(),
            current_user=current_user(plan='business'),
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail['code'] == 'FORMAT_NOT_ON_PLAN'
    assert exc_info.value.detail['format'] == 'quickbooks'
    assert exc_info.value.detail['upgrade_url'] == '/pricing'


@pytest.mark.asyncio
async def test_download_rejects_incomplete_job():
    job = completed_job()
    job.status = JobStatus.PROCESSING

    with pytest.raises(HTTPException) as exc_info:
        await exports.download_export(
            str(job.id),
            'csv3',
            db=FakeDb([job]),
            redis=FakeRedis(json.dumps(report_payload())),
            current_user=current_user(plan='business'),
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail['code'] == 'JOB_NOT_COMPLETE'


@pytest.mark.asyncio
async def test_download_reads_cached_report_and_streams_generated_bytes(monkeypatch):
    job = completed_job()
    calls = []

    def fake_generate_export(report, format_key):
        calls.append((report, format_key))
        return b'csv-bytes'

    async def fail_download_file(storage_key):
        raise AssertionError('download_file should not be called when cache is present')

    monkeypatch.setattr(exports, 'generate_export', fake_generate_export)
    monkeypatch.setattr(exports, 'download_file', fail_download_file)

    response = await exports.download_export(
        str(job.id),
        'csv3',
        db=FakeDb([job]),
        redis=FakeRedis(json.dumps(report_payload())),
        current_user=current_user(plan='business'),
    )

    body = await response_body(response)
    assert body == b'csv-bytes'
    assert response.media_type == 'text/csv'
    assert response.headers['Content-Length'] == '9'
    assert response.headers['Content-Disposition'] == (
        'attachment; filename="1234567890_202602_202602_csv3.csv"'
    )
    assert calls[0][1] == 'csv3'


@pytest.mark.asyncio
async def test_download_cache_miss_downloads_report_and_sets_cache(monkeypatch):
    job = completed_job()
    redis = FakeRedis()
    downloaded = []

    async def fake_download_file(storage_key):
        downloaded.append(storage_key)
        return json.dumps(report_payload()).encode('utf-8')

    def fake_generate_export(report, format_key):
        return b'xlsx-bytes'

    monkeypatch.setattr(exports, 'download_file', fake_download_file)
    monkeypatch.setattr(exports, 'generate_export', fake_generate_export)

    response = await exports.download_export(
        str(job.id),
        'xlsx',
        db=FakeDb([job]),
        redis=redis,
        current_user=current_user(plan='business'),
    )

    assert await response_body(response) == b'xlsx-bytes'
    assert downloaded == ['reports/job.json']
    assert redis.setex_calls[0][0] == f'full_report:{job.id}'
    assert redis.setex_calls[0][1] == 3600
    assert response.media_type == (
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )


@pytest.mark.asyncio
async def test_download_generation_failure_returns_export_failed(monkeypatch):
    job = completed_job()

    def fake_generate_export(report, format_key):
        raise RuntimeError('boom')

    monkeypatch.setattr(exports, 'generate_export', fake_generate_export)

    with pytest.raises(HTTPException) as exc_info:
        await exports.download_export(
            str(job.id),
            'csv3',
            db=FakeDb([job]),
            redis=FakeRedis(json.dumps(report_payload())),
            current_user=current_user(plan='business'),
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail['code'] == 'EXPORT_FAILED'
