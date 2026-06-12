from datetime import datetime, timedelta, timezone

import pytest

from app.models.statement import PlanName, Subscription, UsageRecord
from app.services import plan_limits
from app.services.plan_limits import (
    ALL_EXPORT_FORMATS,
    PLAN_LIMITS,
    check_upload_allowed,
    compute_page_equivalent,
    get_all_plans_display,
    get_effective_client_limit,
    get_export_catalog_for_plan,
    get_limits,
    record_upload_usage,
)


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeDb:
    def __init__(self, results):
        self.results = list(results)
        self.added = []
        self.executed_queries = []

    async def execute(self, query):
        self.executed_queries.append(query)
        return FakeResult(self.results.pop(0) if self.results else None)

    def add(self, value):
        self.added.append(value)


def usage_record(
    uploads_used=0,
    pages_used=0,
    upload_warning_sent=False,
    page_warning_sent=False,
):
    now = datetime.now(timezone.utc)
    return UsageRecord(
        user_id='user-1',
        period_start=now - timedelta(days=1),
        period_end=now + timedelta(days=29),
        plan_at_period_start=PlanName.BUSINESS,
        uploads_used=uploads_used,
        pages_used=pages_used,
        upload_warning_sent=upload_warning_sent,
        page_warning_sent=page_warning_sent,
    )


def test_plan_limits_core_values_and_feature_flags():
    free = get_limits(PlanName.FREE)
    business = get_limits(PlanName.BUSINESS)
    practice = get_limits(PlanName.PRACTICE)

    assert PLAN_LIMITS.keys() == {PlanName.FREE, PlanName.BUSINESS, PlanName.PRACTICE}
    assert free.uploads_per_month == 2
    assert free.reference_transfer is False
    assert free.classification_edit is False
    assert free.export_formats == ('pdf',)
    assert business.price_kobo == 800000
    assert business.category_reports is True
    assert business.reference_transfer is False
    assert business.classification_edit is True
    assert business.export_formats == ('pdf', 'xlsx', 'csv3', 'csv4')
    assert practice.price_kobo == 2000000
    assert practice.reference_transfer is True
    assert practice.client_accounts is True
    assert practice.branded_reports is True
    assert practice.review_queue is True
    assert practice.classification_edit is True
    assert practice.extra_client_price_kobo == 200000
    assert practice.export_formats == ALL_EXPORT_FORMATS


def test_effective_client_limit_includes_practice_addons_only_when_base_allows_clients():
    assert get_effective_client_limit(PlanName.FREE, 5) == 0
    assert get_effective_client_limit(PlanName.BUSINESS, 5) == 0
    assert get_effective_client_limit(PlanName.PRACTICE) == 10
    assert get_effective_client_limit(PlanName.PRACTICE, 3) == 13


def test_compute_page_equivalent_for_pdf_excel_and_unknown():
    assert compute_page_equivalent('pdf_text', pdf_page_count=0) == 1
    assert compute_page_equivalent('pdf_image', pdf_page_count=12) == 12
    assert compute_page_equivalent('excel', row_count=0) == 1
    assert compute_page_equivalent('excel', row_count=500) == 1
    assert compute_page_equivalent('excel', row_count=501) == 2
    assert compute_page_equivalent('csv') == 1


@pytest.mark.asyncio
async def test_check_upload_allowed_denies_when_upload_limit_reached():
    usage = usage_record(uploads_used=2, pages_used=5)

    result = await check_upload_allowed(
        'user-1',
        PlanName.FREE,
        1,
        FakeDb([usage]),
    )

    assert result['allowed'] is False
    assert result['reason'] == 'UPLOAD_LIMIT_REACHED'
    assert result['uploads_used'] == 2
    assert result['uploads_limit'] == 2
    assert result['reset_date'] == usage.period_end.isoformat()


@pytest.mark.asyncio
async def test_check_upload_allowed_denies_when_page_limit_would_be_exceeded():
    result = await check_upload_allowed(
        'user-1',
        PlanName.BUSINESS,
        6,
        FakeDb([usage_record(uploads_used=1, pages_used=45)]),
    )

    assert result['allowed'] is False
    assert result['reason'] == 'PAGE_LIMIT_REACHED'
    assert result['pages_requested'] == 6
    assert result['pages_limit'] == 50


@pytest.mark.asyncio
async def test_check_upload_allowed_returns_current_usage_when_allowed():
    result = await check_upload_allowed(
        'user-1',
        PlanName.BUSINESS,
        3,
        FakeDb([usage_record(uploads_used=1, pages_used=10)]),
    )

    assert result == {
        'allowed': True,
        'uploads_used': 1,
        'uploads_limit': 5,
        'pages_used': 10,
        'pages_limit': 50,
        'pages_to_add': 3,
    }


@pytest.mark.asyncio
async def test_record_upload_usage_increments_existing_usage(monkeypatch):
    warnings = []

    async def fake_send_usage_warning(user_id, resource, used, limit):
        warnings.append((user_id, resource, used, limit))

    monkeypatch.setattr(plan_limits, '_send_usage_warning', fake_send_usage_warning)
    usage = usage_record(uploads_used=3, pages_used=35)

    await record_upload_usage(
        'user-1',
        PlanName.BUSINESS,
        5,
        FakeDb([usage]),
    )

    assert usage.uploads_used == 4
    assert usage.pages_used == 40
    assert usage.upload_warning_sent is True
    assert usage.page_warning_sent is True
    assert warnings == [
        ('user-1', 'uploads', 4, 5),
        ('user-1', 'pages', 40, 50),
    ]


@pytest.mark.asyncio
async def test_record_upload_usage_creates_usage_record_when_missing():
    now = datetime.now(timezone.utc)
    subscription = Subscription(
        user_id='user-1',
        plan=PlanName.PRACTICE,
        current_period_start=now - timedelta(days=3),
        current_period_end=now + timedelta(days=27),
    )
    db = FakeDb([None, subscription])

    await record_upload_usage('user-1', PlanName.PRACTICE, 9, db)

    assert len(db.added) == 1
    usage = db.added[0]
    assert usage.user_id == 'user-1'
    assert usage.plan_at_period_start == PlanName.PRACTICE
    assert usage.period_start == subscription.current_period_start
    assert usage.period_end == subscription.current_period_end
    assert usage.uploads_used == 1
    assert usage.pages_used == 9


def test_get_all_plans_display_returns_pricing_metadata_for_all_plans():
    plans = get_all_plans_display()

    assert [plan['plan'] for plan in plans] == ['free', 'business', 'practice']
    practice = next(plan for plan in plans if plan['plan'] == 'practice')
    assert practice['price_display'] == '₦20,000/month'
    assert practice['features']['client_accounts'] is True
    assert practice['features']['reference_transfer'] is True
    assert practice['extra_client_price_display'] == '₦2,000/month per extra client'


def flatten_formats(catalog):
    return {
        item['key']: item
        for group in catalog
        for item in group['formats']
    }


def test_all_export_formats_contains_requested_keys():
    assert ALL_EXPORT_FORMATS == (
        'pdf', 'xlsx',
        'csv3', 'csv4',
        'quickbooks', 'sage', 'zoho',
        'ofx', 'qif', 'qbo',
        'camt053', 'camt054', 'bai2',
    )


def test_get_export_catalog_for_free_plan_marks_only_pdf_available():
    formats = flatten_formats(get_export_catalog_for_plan(PlanName.FREE))
    available = {key for key, value in formats.items() if value['is_available']}

    assert available == {'pdf'}
    assert formats['pdf']['required_plan'] == 'free'
    assert formats['xlsx']['required_plan'] == 'business'
    assert formats['quickbooks']['required_plan'] == 'practice'


def test_get_export_catalog_for_business_plan_marks_standard_exports_available():
    formats = flatten_formats(get_export_catalog_for_plan(PlanName.BUSINESS))
    available = {key for key, value in formats.items() if value['is_available']}

    assert available == {'pdf', 'xlsx', 'csv3', 'csv4'}
    assert formats['csv3']['required_plan'] == 'business'
    assert formats['qbo']['required_plan'] == 'practice'


def test_get_export_catalog_for_practice_plan_marks_all_exports_available():
    formats = flatten_formats(get_export_catalog_for_plan(PlanName.PRACTICE))
    available = {key for key, value in formats.items() if value['is_available']}

    assert available == set(ALL_EXPORT_FORMATS)
    assert set(formats) == set(ALL_EXPORT_FORMATS)
