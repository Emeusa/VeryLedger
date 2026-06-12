from dataclasses import dataclass
from typing import Dict

from app.models.statement import PlanName


# All available export format keys
ALL_EXPORT_FORMATS = (
    'pdf', 'xlsx',
    'csv3', 'csv4',
    'quickbooks', 'sage', 'zoho',
    'ofx', 'qif', 'qbo',
    'camt053', 'camt054', 'bai2',
)

# Format metadata for the frontend dropdown
EXPORT_FORMAT_CATALOG = {
    'pdf': {
        'label': 'PDF Report',
        'description': 'Client-ready branded report',
        'extension': 'pdf',
        'mime_type': 'application/pdf',
        'group': 'standard',
        'group_label': 'Standard',
    },
    'xlsx': {
        'label': 'Excel Workbook',
        'description': '3-sheet workbook: Summary, Transactions, Categories',
        'extension': 'xlsx',
        'mime_type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'group': 'standard',
        'group_label': 'Standard',
    },
    'csv3': {
        'label': 'CSV (3-column)',
        'description': 'Date, Description, Amount',
        'extension': 'csv',
        'mime_type': 'text/csv',
        'group': 'standard',
        'group_label': 'Standard',
    },
    'csv4': {
        'label': 'CSV (4-column)',
        'description': 'Date, Description, Debit, Credit',
        'extension': 'csv',
        'mime_type': 'text/csv',
        'group': 'standard',
        'group_label': 'Standard',
    },
    'quickbooks': {
        'label': 'QuickBooks CSV',
        'description': 'Import directly into QuickBooks',
        'extension': 'csv',
        'mime_type': 'text/csv',
        'group': 'accounting',
        'group_label': 'Accounting Software',
    },
    'sage': {
        'label': 'Sage CSV',
        'description': 'Import into Sage 50, 200, or One',
        'extension': 'csv',
        'mime_type': 'text/csv',
        'group': 'accounting',
        'group_label': 'Accounting Software',
    },
    'zoho': {
        'label': 'Zoho Books CSV',
        'description': 'Import into Zoho Books bank module',
        'extension': 'csv',
        'mime_type': 'text/csv',
        'group': 'accounting',
        'group_label': 'Accounting Software',
    },
    'ofx': {
        'label': 'OFX',
        'description': 'Open Financial Exchange - works with most software',
        'extension': 'ofx',
        'mime_type': 'application/x-ofx',
        'group': 'financial',
        'group_label': 'Financial Interchange',
    },
    'qif': {
        'label': 'QIF',
        'description': 'Quicken Interchange Format',
        'extension': 'qif',
        'mime_type': 'application/x-qif',
        'group': 'financial',
        'group_label': 'Financial Interchange',
    },
    'qbo': {
        'label': 'QBO',
        'description': 'QuickBooks Online preferred format',
        'extension': 'qbo',
        'mime_type': 'application/x-qbo',
        'group': 'financial',
        'group_label': 'Financial Interchange',
    },
    'camt053': {
        'label': 'CAMT.053',
        'description': 'ISO 20022 Bank-to-Customer Statement (XML)',
        'extension': 'xml',
        'mime_type': 'application/xml',
        'group': 'banking',
        'group_label': 'Banking Standards',
    },
    'camt054': {
        'label': 'CAMT.054',
        'description': 'ISO 20022 Debit/Credit Notification (XML)',
        'extension': 'xml',
        'mime_type': 'application/xml',
        'group': 'banking',
        'group_label': 'Banking Standards',
    },
    'bai2': {
        'label': 'BAI2',
        'description': 'Bank Administration Institute cash management format',
        'extension': 'bai2',
        'mime_type': 'text/plain',
        'group': 'banking',
        'group_label': 'Banking Standards',
    },
}

EXPORT_GROUPS_ORDER = ['standard', 'accounting', 'financial', 'banking']


@dataclass(frozen=True)
class PlanLimits:
    '''
    Immutable definition of what a plan allows.
    frozen=True means these cannot be changed at runtime.
    '''
    display_name: str
    tagline: str
    price_kobo: int
    price_display: str

    # Hard limits
    uploads_per_month: int
    pages_per_month: int
    max_business_profiles: int
    max_active_clients: int

    # Feature flags
    bulk_classification: bool
    category_reports: bool
    reference_transfer: bool
    client_accounts: bool
    branded_reports: bool
    review_queue: bool
    classification_edit: bool
    csv_export: bool
    excel_export: bool

    # Support tier
    support_tier: str

    # Trial
    trial_days: int

    # Addon pricing
    extra_client_price_kobo: int

    # Export format access
    export_formats: tuple


PLAN_LIMITS: Dict[PlanName, PlanLimits] = {
    PlanName.FREE: PlanLimits(
        display_name='Free',
        tagline='Try it before you commit',
        price_kobo=0,
        price_display='₦0',
        uploads_per_month=2,
        pages_per_month=20,
        max_business_profiles=1,
        max_active_clients=0,
        bulk_classification=False,
        category_reports=False,
        reference_transfer=False,
        client_accounts=False,
        branded_reports=False,
        review_queue=False,
        classification_edit=False,
        csv_export=False,
        excel_export=False,
        support_tier='none',
        trial_days=0,
        extra_client_price_kobo=0,
        export_formats=('pdf',),
    ),
    PlanName.BUSINESS: PlanLimits(
        display_name='Business',
        tagline='For growing Nigerian businesses',
        price_kobo=800000,
        price_display='₦8,000/month',
        uploads_per_month=5,
        pages_per_month=50,
        max_business_profiles=1,
        max_active_clients=0,
        bulk_classification=True,
        category_reports=True,
        reference_transfer=False,
        client_accounts=False,
        branded_reports=False,
        review_queue=False,
        classification_edit=True,
        csv_export=True,
        excel_export=True,
        support_tier='basic',
        trial_days=14,
        extra_client_price_kobo=0,
        export_formats=('pdf', 'xlsx', 'csv3', 'csv4'),
    ),
    PlanName.PRACTICE: PlanLimits(
        display_name='Practice',
        tagline='For accountants and bookkeepers',
        price_kobo=2000000,
        price_display='₦20,000/month',
        uploads_per_month=50,
        pages_per_month=500,
        max_business_profiles=-1,
        max_active_clients=10,
        bulk_classification=True,
        category_reports=True,
        reference_transfer=True,
        client_accounts=True,
        branded_reports=True,
        review_queue=True,
        classification_edit=True,
        csv_export=True,
        excel_export=True,
        support_tier='priority',
        trial_days=14,
        extra_client_price_kobo=200000,
        export_formats=ALL_EXPORT_FORMATS,
    ),
}


def get_limits(plan: PlanName) -> PlanLimits:
    '''Returns the limits for a given plan. Always succeeds.'''
    return PLAN_LIMITS[plan]


def get_effective_client_limit(
    plan: PlanName,
    extra_clients_purchased: int = 0,
) -> int:
    '''
    Returns the actual client limit including any purchased addons.
    Only relevant for Practice plan.
    '''
    limits = get_limits(plan)
    if limits.max_active_clients == -1:
        return -1
    if limits.max_active_clients == 0:
        return 0
    return limits.max_active_clients + extra_clients_purchased


def compute_page_equivalent(
    file_type: str,
    pdf_page_count: int = 0,
    row_count: int = 0,
) -> int:
    '''
    Converts a file into its page equivalent for usage tracking.

    PDF: count of actual pages (minimum 1)
    Excel: every 500 rows = 1 page, minimum 1
    '''
    if file_type == 'pdf_text' or file_type == 'pdf_image':
        return max(1, pdf_page_count)
    if file_type == 'excel':
        return max(1, (row_count + 499) // 500)
    return 1


async def check_upload_allowed(
    user_id: str,
    plan: PlanName,
    pages_to_add: int,
    db,
) -> dict:
    '''
    Checks whether a user is allowed to upload a statement.
    Checks both upload count and page count limits.
    '''
    from datetime import datetime, timezone

    from sqlalchemy import select

    from app.models.statement import UsageRecord

    limits = get_limits(plan)

    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(UsageRecord).where(
            UsageRecord.user_id == user_id,
            UsageRecord.period_start <= now,
            UsageRecord.period_end >= now,
        ).order_by(UsageRecord.period_start.desc()).limit(1)
    )
    usage = result.scalar_one_or_none()

    uploads_used = usage.uploads_used if usage else 0
    pages_used = usage.pages_used if usage else 0

    if limits.uploads_per_month != -1:
        if uploads_used >= limits.uploads_per_month:
            return {
                'allowed': False,
                'reason': 'UPLOAD_LIMIT_REACHED',
                'message': (
                    f'You have used all {limits.uploads_per_month} '
                    f'statement uploads for this month. '
                    f'Upgrade your plan or wait for your cycle to reset.'
                ),
                'uploads_used': uploads_used,
                'uploads_limit': limits.uploads_per_month,
                'pages_used': pages_used,
                'pages_limit': limits.pages_per_month,
                'reset_date': usage.period_end.isoformat() if usage else None,
            }

    if limits.pages_per_month != -1:
        if pages_used + pages_to_add > limits.pages_per_month:
            return {
                'allowed': False,
                'reason': 'PAGE_LIMIT_REACHED',
                'message': (
                    f'This upload would use {pages_to_add} pages, '
                    f'but you only have {limits.pages_per_month - pages_used} '
                    f'pages remaining this month. '
                    f'Upgrade your plan for more pages.'
                ),
                'uploads_used': uploads_used,
                'uploads_limit': limits.uploads_per_month,
                'pages_used': pages_used,
                'pages_limit': limits.pages_per_month,
                'pages_requested': pages_to_add,
                'reset_date': usage.period_end.isoformat() if usage else None,
            }

    return {
        'allowed': True,
        'uploads_used': uploads_used,
        'uploads_limit': limits.uploads_per_month,
        'pages_used': pages_used,
        'pages_limit': limits.pages_per_month,
        'pages_to_add': pages_to_add,
    }


async def record_upload_usage(
    user_id: str,
    plan: PlanName,
    pages_used: int,
    db,
) -> None:
    '''
    Increments usage counters after a successful upload.
    Creates a new UsageRecord if one does not exist for this period.
    Also triggers 80% warning emails if thresholds are crossed.
    '''
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select

    from app.models.statement import Subscription, UsageRecord

    now = datetime.now(timezone.utc)

    result = await db.execute(
        select(UsageRecord).where(
            UsageRecord.user_id == user_id,
            UsageRecord.period_start <= now,
            UsageRecord.period_end >= now,
        ).order_by(UsageRecord.period_start.desc()).limit(1)
    )
    usage = result.scalar_one_or_none()

    if not usage:
        sub_result = await db.execute(
            select(Subscription).where(Subscription.user_id == user_id)
        )
        sub = sub_result.scalar_one_or_none()

        period_start = sub.current_period_start if sub else now
        period_end = sub.current_period_end if sub else (now + timedelta(days=30))

        usage = UsageRecord(
            user_id=user_id,
            period_start=period_start,
            period_end=period_end,
            plan_at_period_start=plan,
            uploads_used=0,
            pages_used=0,
        )
        db.add(usage)

    usage.uploads_used += 1
    usage.pages_used += pages_used

    limits = get_limits(plan)

    if limits.uploads_per_month > 0:
        upload_pct = usage.uploads_used / limits.uploads_per_month
        if upload_pct >= 0.8 and not usage.upload_warning_sent:
            usage.upload_warning_sent = True
            await _send_usage_warning(
                user_id,
                'uploads',
                usage.uploads_used,
                limits.uploads_per_month,
            )

    if limits.pages_per_month > 0:
        page_pct = usage.pages_used / limits.pages_per_month
        if page_pct >= 0.8 and not usage.page_warning_sent:
            usage.page_warning_sent = True
            await _send_usage_warning(
                user_id,
                'pages',
                usage.pages_used,
                limits.pages_per_month,
            )


async def _send_usage_warning(
    user_id: str,
    resource: str,
    used: int,
    limit: int,
) -> None:
    '''Sends 80% usage warning. Implement with Resend later.'''
    import structlog

    logger = structlog.get_logger()
    logger.info(
        'usage_warning_triggered',
        user_id=user_id,
        resource=resource,
        used=used,
        limit=limit,
        pct=round(used / limit * 100, 1),
    )


def get_all_plans_display() -> list:
    '''Returns plan data formatted for the pricing page.'''
    return [
        {
            'plan': plan.value,
            'display_name': limits.display_name,
            'tagline': limits.tagline,
            'price_display': limits.price_display,
            'price_kobo': limits.price_kobo,
            'trial_days': limits.trial_days,
            'uploads_per_month': limits.uploads_per_month,
            'pages_per_month': limits.pages_per_month,
            'max_active_clients': limits.max_active_clients,
            'features': {
                'bulk_classification': limits.bulk_classification,
                'category_reports': limits.category_reports,
                'reference_transfer': limits.reference_transfer,
                'client_accounts': limits.client_accounts,
                'branded_reports': limits.branded_reports,
                'review_queue': limits.review_queue,
                'classification_edit': limits.classification_edit,
                'csv_export': limits.csv_export,
                'excel_export': limits.excel_export,
            },
            'support_tier': limits.support_tier,
            'extra_client_price_display': (
                f'₦{limits.extra_client_price_kobo // 100:,}/month per extra client'
                if limits.extra_client_price_kobo > 0 else None
            ),
        }
        for plan, limits in PLAN_LIMITS.items()
    ]


def get_export_catalog_for_plan(plan: PlanName) -> list:
    '''
    Returns the full format catalog with is_available flag per format.
    Used by the frontend to render the download dropdown.
    '''
    limits = get_limits(plan)
    allowed = set(limits.export_formats)

    catalog_by_group = {}
    for key, meta in EXPORT_FORMAT_CATALOG.items():
        group = meta['group']
        if group not in catalog_by_group:
            catalog_by_group[group] = {
                'group': group,
                'group_label': meta['group_label'],
                'formats': [],
            }
        catalog_by_group[group]['formats'].append({
            'key': key,
            'label': meta['label'],
            'description': meta['description'],
            'extension': meta['extension'],
            'is_available': key in allowed,
            'required_plan': _min_plan_for_format(key),
        })

    return [catalog_by_group[g] for g in EXPORT_GROUPS_ORDER if g in catalog_by_group]


def _min_plan_for_format(format_key: str) -> str:
    if format_key == 'pdf':
        return 'free'
    if format_key in ('xlsx', 'csv3', 'csv4'):
        return 'business'
    return 'practice'
