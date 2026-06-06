from app.models.statement import (
    Base,
    PlanName,
    Subscription,
    SubscriptionStatus,
    StatementJob,
    UsageRecord,
    UserProfile,
)


def test_subscription_model_tables_exist():
    assert "subscriptions" in Base.metadata.tables
    assert "usage_records" in Base.metadata.tables
    assert "subscription_addons" in Base.metadata.tables


def test_subscription_enum_values_are_lowercase():
    assert [item.value for item in PlanName] == [
        "free",
        "business",
        "practice",
    ]
    assert [item.value for item in SubscriptionStatus] == [
        "trialing",
        "active",
        "past_due",
        "cancelled",
        "expired",
    ]

    assert Subscription.__table__.columns["plan"].type.enums == [
        "free",
        "business",
        "practice",
    ]
    assert Subscription.__table__.columns["status"].type.enums == [
        "trialing",
        "active",
        "past_due",
        "cancelled",
        "expired",
    ]


def test_subscription_user_id_is_unique_and_indexed():
    user_id_column = Subscription.__table__.columns["user_id"]

    assert user_id_column.unique is True
    assert user_id_column.index is True


def test_usage_record_has_user_period_index():
    index_names = {index.name for index in UsageRecord.__table__.indexes}

    assert "ix_usage_user_period" in index_names


def test_user_profile_has_practice_branding_and_addon_columns():
    profile_columns = UserProfile.__table__.columns

    assert "firm_name" in profile_columns
    assert "firm_logo_key" in profile_columns
    assert "extra_clients_purchased" in profile_columns
    assert profile_columns["extra_clients_purchased"].default.arg == 0


def test_statement_job_has_page_count_column():
    page_count_column = StatementJob.__table__.columns["page_count"]

    assert page_count_column.nullable is True
    assert page_count_column.default.arg == 1
