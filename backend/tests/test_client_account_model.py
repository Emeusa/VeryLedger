from app.models.statement import (
    CLIENT_ACCOUNT_COLOURS,
    CLIENT_BUSINESS_TYPES,
    Base,
    ClientAccount,
    StatementJob,
)


def test_client_account_model_metadata():
    assert "client_accounts" in Base.metadata.tables

    client_table = ClientAccount.__table__
    job_table = StatementJob.__table__

    assert client_table.name == "client_accounts"
    assert "client_account_id" in job_table.columns
    assert job_table.columns["client_account_id"].nullable is True

    foreign_keys = list(job_table.columns["client_account_id"].foreign_keys)
    assert len(foreign_keys) == 1
    assert foreign_keys[0].target_fullname == "client_accounts.id"
    assert foreign_keys[0].ondelete == "SET NULL"

    index_names = {index.name for index in client_table.indexes}
    assert "ix_client_accounts_user" in index_names


def test_client_account_presets_are_expected_values_only():
    assert CLIENT_ACCOUNT_COLOURS == [
        '#3b82f6',
        '#10b981',
        '#f59e0b',
        '#ef4444',
        '#8b5cf6',
        '#06b6d4',
        '#f97316',
        '#84cc16',
        '#ec4899',
        '#14b8a6',
        '#6366f1',
        '#78716c',
    ]
    assert CLIENT_BUSINESS_TYPES == [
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
