import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import Optional
from sqlalchemy import (
    String, Float, Integer, Boolean, DateTime,
    Text, ForeignKey, Enum, JSON, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


class JobStatus(str, PyEnum):
    PENDING = 'pending'
    PROCESSING = 'processing'
    COMPLETED = 'completed'
    FAILED = 'failed'
    EXPIRED = 'expired'


class Platform(str, PyEnum):
    OPAY = 'opay'
    PALMPAY = 'palmpay'
    MONIEPOINT = 'moniepoint'
    KUDA = 'kuda'
    NOMBA = 'nomba'
    ACCESS = 'access'
    GTBANK = 'gtbank'
    ZENITH = 'zenith'
    FIRSTBANK = 'firstbank'
    UBA = 'uba'
    WEMA = 'wema'
    FCMB = 'fcmb'
    UNKNOWN = 'unknown'


# Preset colour palette — 12 options only
CLIENT_ACCOUNT_COLOURS = [
    '#3b82f6',  # blue
    '#10b981',  # emerald
    '#f59e0b',  # amber
    '#ef4444',  # red
    '#8b5cf6',  # violet
    '#06b6d4',  # cyan
    '#f97316',  # orange
    '#84cc16',  # lime
    '#ec4899',  # pink
    '#14b8a6',  # teal
    '#6366f1',  # indigo
    '#78716c',  # stone
]

CLIENT_BUSINESS_TYPES = [
    'retail',
    'service',
    'manufacturing',
    'hospitality',
    'agriculture',
    'technology',
    'healthcare',
    'education',
    'construction',
    'logistics',
    'other',
]


class ClientAccount(Base):
    '''
    A named group that an accountant creates to organise
    statement reports for one of their clients.

    Think of it as a client folder. Each folder holds
    all the statement jobs uploaded for that client.
    '''
    __tablename__ = 'client_accounts'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # Owner — the accountant user
    user_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )

    # Identity
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    colour: Mapped[str] = mapped_column(String(7), default='#3b82f6')
    # colour must be one of CLIENT_ACCOUNT_COLOURS

    # Client profile fields
    business_type: Mapped[str] = mapped_column(String(50), nullable=True)
    contact_name: Mapped[str] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str] = mapped_column(String(20), nullable=True)
    cac_number: Mapped[str] = mapped_column(String(50), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=True)

    # Future: invite the actual client to view their reports (read-only)
    # Not implemented yet — field exists for schema stability
    invited_client_email: Mapped[str] = mapped_column(
        String(255), nullable=True
    )

    # State
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)

    # Cached counts for dashboard display — updated on job assignment
    report_count: Mapped[int] = mapped_column(Integer, default=0)
    last_report_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now()
    )

    __table_args__ = (
        Index('ix_client_accounts_user', 'user_id', 'is_archived'),
    )


class StatementJob(Base):
    __tablename__ = 'statement_jobs'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # Client account assignment — nullable (None = Unassigned)
    client_account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey('client_accounts.id', ondelete='SET NULL'),
        nullable=True,
        index=True,
        default=None
    )

    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus), default=JobStatus.PENDING, nullable=False
    )

    # File info - never store the actual file path long term
    report_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(100), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, nullable=True, default=1)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=True)
    # storage_key is deleted after processing - set to None

    # Detection results
    detected_platform: Mapped[str] = mapped_column(String(50), nullable=True)
    detected_file_type: Mapped[str] = mapped_column(String(100), nullable=True)

    # Processing results
    transaction_count: Mapped[int] = mapped_column(Integer, nullable=True)
    classification_rate: Mapped[float] = mapped_column(Float, nullable=True)
    reconciliation_status: Mapped[str] = mapped_column(String(50), nullable=True)
    requires_review_count: Mapped[int] = mapped_column(Integer, nullable=True)
    latest_net_position: Mapped[float] = mapped_column(Float, nullable=True)

    # Error handling
    error_message: Mapped[str] = mapped_column(Text, nullable=True)
    error_code: Mapped[str] = mapped_column(String(50), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)

    # Report storage keys
    json_report_key: Mapped[str] = mapped_column(String(500), nullable=True)
    pdf_report_key: Mapped[str] = mapped_column(String(500), nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    # Indexes for common queries
    __table_args__ = (
        Index('ix_jobs_user_created', 'user_id', 'created_at'),
        Index('ix_jobs_status', 'status'),
    )


class UserCorrection(Base):
    '''
    Stores user-confirmed classifications for counterparties.
    Used to auto-classify future statements without asking again.
    '''
    __tablename__ = 'user_corrections'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    counterparty_name: Mapped[str] = mapped_column(String(255), nullable=False)
    accounting_category: Mapped[str] = mapped_column(String(100), nullable=False)
    category_display: Mapped[str] = mapped_column(String(100), nullable=False)
    confirmed_count: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index('ix_corrections_user_counterparty', 'user_id', 'counterparty_name'),
    )


class UserCustomCategoryLabel(Base):
    """Stores reusable custom report labels for a user's accounting categories."""
    __tablename__ = 'user_custom_category_labels'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    accounting_category: Mapped[str] = mapped_column(String(100), nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_label: Mapped[str] = mapped_column(String(80), nullable=False)
    use_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            'user_id',
            'accounting_category',
            'normalized_label',
            name='uq_custom_label_user_category_normalized',
        ),
        Index('ix_custom_labels_user_category', 'user_id', 'accounting_category'),
    )


class UserProfile(Base):
    __tablename__ = 'user_profiles'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    # Supabase user_id - this is the auth identity

    full_name: Mapped[str] = mapped_column(String(255), nullable=True)
    business_name: Mapped[str] = mapped_column(String(255), nullable=True)
    phone_number: Mapped[str] = mapped_column(String(20), nullable=True)

    # Subscription
    plan: Mapped[str] = mapped_column(String(50), default='free')

    # Branded report fields (Practice plan only)
    firm_name: Mapped[str] = mapped_column(String(255), nullable=True)
    firm_logo_key: Mapped[str] = mapped_column(String(500), nullable=True)
    # firm_logo_key is the R2 storage key of the uploaded logo

    # Extra client addon count
    extra_clients_purchased: Mapped[int] = mapped_column(Integer, default=0)

    statements_this_month: Mapped[int] = mapped_column(Integer, default=0)
    plan_resets_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    # Preferences
    notify_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True)
    whatsapp_number: Mapped[str] = mapped_column(String(20), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ReferenceTransferLog(Base):
    '''
    Records when a user applied classifications from a previous
    statement to a new one. One record per job that received a transfer.
    '''
    __tablename__ = 'reference_transfer_logs'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )

    # The new statement that received classifications
    target_job_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )

    # The old statement that provided the classifications
    reference_job_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )

    # Account identity — both must match
    account_number: Mapped[str] = mapped_column(String(100), nullable=False)
    platform: Mapped[str] = mapped_column(String(50), nullable=False)

    # Coverage stats at time of application
    total_transactions: Mapped[int] = mapped_column(Integer, nullable=False)
    pre_classified_count: Mapped[int] = mapped_column(Integer, nullable=False)
    coverage_pct: Mapped[float] = mapped_column(Float, nullable=False)

    # Which counterparty mappings were used
    # JSON: {counterparty_name: {direction, transaction_type, category, display}}
    applied_mappings: Mapped[dict] = mapped_column(JSON, nullable=False)

    # Which transaction IDs were pre-classified and their previous state
    # JSON: {transaction_id: {previous_category, new_category}}
    affected_transactions: Mapped[dict] = mapped_column(JSON, nullable=False)

    # Reference statement metadata for display
    reference_period_start: Mapped[str] = mapped_column(String(20), nullable=True)
    reference_period_end: Mapped[str] = mapped_column(String(20), nullable=True)

    # Was the reference considered stale (> 12 months old)
    was_stale: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        Index('ix_ref_transfer_user_target', 'user_id', 'target_job_id'),
    )


class FeatureFlagScope(str, PyEnum):
    GLOBAL = 'global'        # applies to all users
    PLAN   = 'plan'          # applies to all users on a specific plan
    USER   = 'user'          # applies to one specific user


class FeatureFlag(Base):
    '''
    Controls feature availability without code changes or redeployment.

    Evaluation order: USER scope overrides PLAN scope overrides GLOBAL scope.
    A USER-level flag = False beats a GLOBAL flag = True for that user.
    '''
    __tablename__ = 'feature_flags'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # The feature name — a fixed string constant defined in code
    feature_name: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True
    )

    # Scope determines who this flag applies to
    scope: Mapped[FeatureFlagScope] = mapped_column(
        Enum(
            FeatureFlagScope,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False
    )

    # For PLAN scope: which plan this applies to
    # e.g. 'accountant', 'sme', 'personal'
    plan_name: Mapped[str] = mapped_column(
        String(50), nullable=True
    )

    # For USER scope: which specific user this applies to
    user_id: Mapped[str] = mapped_column(
        String(255), nullable=True, index=True
    )

    # Whether this flag enables or disables the feature
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    # Human-readable description for admin reference
    description: Mapped[str] = mapped_column(
        String(500), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now()
    )

    __table_args__ = (
        Index('ix_feature_flags_name_scope', 'feature_name', 'scope'),
    )


class PlanName(str, PyEnum):
    FREE     = 'free'
    BUSINESS = 'business'
    PRACTICE = 'practice'


class SubscriptionStatus(str, PyEnum):
    TRIALING  = 'trialing'
    ACTIVE    = 'active'
    PAST_DUE  = 'past_due'
    CANCELLED = 'cancelled'
    EXPIRED   = 'expired'


class Subscription(Base):
    '''
    Tracks the Paystack subscription for a user.
    One active subscription per user at any time.
    '''
    __tablename__ = 'subscriptions'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )

    # Plan details
    plan: Mapped[PlanName] = mapped_column(
        Enum(
            PlanName,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=PlanName.FREE,
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(
            SubscriptionStatus,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=SubscriptionStatus.ACTIVE,
    )

    # Paystack integration
    paystack_subscription_code: Mapped[str] = mapped_column(
        String(255), nullable=True, unique=True
    )
    paystack_customer_code: Mapped[str] = mapped_column(
        String(255), nullable=True
    )
    paystack_plan_code: Mapped[str] = mapped_column(
        String(255), nullable=True
    )
    paystack_email_token: Mapped[str] = mapped_column(
        String(255), nullable=True
    )

    # Trial tracking
    is_on_trial: Mapped[bool] = mapped_column(Boolean, default=False)
    trial_ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    has_used_trial: Mapped[bool] = mapped_column(Boolean, default=False)

    # Billing cycle
    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    current_period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Payment failure tracking
    payment_failed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    payment_retry_count: Mapped[int] = mapped_column(Integer, default=0)

    # Cancellation
    cancelled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancellation_reason: Mapped[str] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now()
    )


class UsageRecord(Base):
    '''
    Tracks monthly usage per user.
    Resets on the billing cycle date, not the calendar month.
    A new record is created each billing cycle.
    '''
    __tablename__ = 'usage_records'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )

    # Billing period this record covers
    period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    plan_at_period_start: Mapped[PlanName] = mapped_column(
        Enum(
            PlanName,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
    )

    # Counters
    uploads_used: Mapped[int] = mapped_column(Integer, default=0)
    pages_used: Mapped[int] = mapped_column(Integer, default=0)

    # Warning flags - track whether 80% email was sent
    upload_warning_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    page_warning_sent: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now()
    )

    __table_args__ = (
        Index('ix_usage_user_period', 'user_id', 'period_start'),
    )


class SubscriptionAddon(Base):
    '''
    Tracks active addons for a subscription.
    Currently: extra_clients (Practice plan only).
    '''
    __tablename__ = 'subscription_addons'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )
    addon_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )
    # 'extra_clients' | 'extra_pages' (future)

    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price_kobo: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    # Stored in kobo (NGN 2,000 = 200000 kobo)

    paystack_subscription_code: Mapped[str] = mapped_column(
        String(255), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class UnresolvedTransaction(Base):
    '''
    Lightweight mirror of transactions that require user review.
    Populated when a statement is processed, cleared when classified.

    This table exists so the review queue can be queried from the
    database without loading JSON files from R2 storage.
    It must always stay in sync with the transaction data in R2.
    '''
    __tablename__ = 'unresolved_transactions'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # Ownership
    user_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )

    # Job context
    job_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )
    client_account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey('client_accounts.id', ondelete='SET NULL'),
        nullable=True,
        index=True,
    )
    client_account_name: Mapped[str] = mapped_column(
        String(255), nullable=True
    )
    # Cached here so queue works even if client account is renamed
    client_account_colour: Mapped[str] = mapped_column(
        String(7), nullable=True, default='#64748b'
    )

    # Transaction identity - matches the transaction_id in the JSON
    transaction_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )

    # Cached transaction fields for display
    # These allow the queue to render without loading JSON from R2
    trans_date: Mapped[str] = mapped_column(String(30), nullable=True)
    description_raw: Mapped[str] = mapped_column(Text, nullable=True)
    counterparty_name: Mapped[str] = mapped_column(String(255), nullable=True)
    counterparty_bank: Mapped[str] = mapped_column(String(100), nullable=True)
    direction: Mapped[str] = mapped_column(String(10), nullable=True)
    debit: Mapped[float] = mapped_column(Float, default=0.0)
    credit: Mapped[float] = mapped_column(Float, default=0.0)
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    # amount = max(debit, credit) - for sorting by size

    transaction_type: Mapped[str] = mapped_column(String(100), nullable=True)
    current_category: Mapped[str] = mapped_column(String(100), nullable=True)
    classification_note: Mapped[str] = mapped_column(Text, nullable=True)
    confidence: Mapped[str] = mapped_column(String(20), nullable=True)

    # Priority flags
    is_large_amount: Mapped[bool] = mapped_column(
        Boolean, default=False
    )
    # True when amount >= 50,000

    # Resolution state
    is_resolved: Mapped[bool] = mapped_column(
        Boolean, default=False, index=True
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_by_method: Mapped[str] = mapped_column(
        String(50), nullable=True
    )
    # 'manual' | 'bulk' | 'reference_transfer' | 'undo'

    # When this record was created (= when statement was processed)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint('job_id', 'transaction_id', name='uq_unresolved_job_transaction'),
        # Primary query: user + unresolved + amount for sorting
        Index('ix_unresolved_user_active', 'user_id', 'is_resolved', 'amount'),
        # Per-client filter
        Index('ix_unresolved_client', 'user_id', 'client_account_id', 'is_resolved'),
        # Per-job operations (bulk resolve)
        Index('ix_unresolved_job', 'job_id', 'is_resolved'),
    )
