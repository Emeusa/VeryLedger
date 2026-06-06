import pytest
from fastapi import HTTPException

from app.models.statement import FeatureFlag, FeatureFlagScope
from app.services.feature_flag_service import (
    Features,
    get_user_features,
    is_feature_enabled,
    require_feature,
)


class FakeScalarResult:
    def __init__(self, flags):
        self.flags = flags

    def all(self):
        return self.flags


class FakeResult:
    def __init__(self, flags):
        self.flags = flags

    def scalars(self):
        return FakeScalarResult(self.flags)


class FakeDb:
    def __init__(self, flags):
        self.flags = flags

    async def execute(self, query):
        return FakeResult(self.flags)


def flag(scope, enabled, **kwargs):
    return FeatureFlag(
        feature_name=Features.CLIENT_ACCOUNTS,
        scope=scope,
        is_enabled=enabled,
        **kwargs,
    )


@pytest.mark.asyncio
async def test_feature_defaults_off_when_no_flag_exists():
    enabled = await is_feature_enabled(
        Features.CLIENT_ACCOUNTS,
        "user-1",
        "free",
        FakeDb([]),
    )

    assert enabled is False


@pytest.mark.asyncio
async def test_business_plan_defaults_off_without_flag():
    enabled = await is_feature_enabled(
        Features.CLIENT_ACCOUNTS,
        "user-1",
        "business",
        FakeDb([]),
    )

    assert enabled is False


@pytest.mark.asyncio
async def test_practice_plan_enables_client_accounts_without_flag():
    enabled = await is_feature_enabled(
        Features.CLIENT_ACCOUNTS,
        "user-1",
        "practice",
        FakeDb([]),
    )

    assert enabled is True


@pytest.mark.asyncio
async def test_database_flag_enables_feature_for_lower_plan():
    enabled = await is_feature_enabled(
        Features.CLIENT_ACCOUNTS,
        "user-1",
        "business",
        FakeDb([flag(FeatureFlagScope.USER, True, user_id="user-1")]),
    )

    assert enabled is True


@pytest.mark.asyncio
async def test_invalid_plan_falls_back_to_database_flags():
    enabled = await is_feature_enabled(
        Features.CLIENT_ACCOUNTS,
        "user-1",
        "accountant",
        FakeDb([flag(FeatureFlagScope.GLOBAL, True)]),
    )

    assert enabled is True


@pytest.mark.asyncio
async def test_global_flag_enables_feature():
    enabled = await is_feature_enabled(
        Features.CLIENT_ACCOUNTS,
        "user-1",
        "free",
        FakeDb([flag(FeatureFlagScope.GLOBAL, True)]),
    )

    assert enabled is True


@pytest.mark.asyncio
async def test_plan_flag_overrides_global_flag():
    enabled = await is_feature_enabled(
        Features.CLIENT_ACCOUNTS,
        "user-1",
        "free",
        FakeDb([
            flag(FeatureFlagScope.GLOBAL, False),
            flag(FeatureFlagScope.PLAN, True, plan_name="free"),
        ]),
    )

    assert enabled is True


@pytest.mark.asyncio
async def test_user_flag_overrides_plan_and_global_flags():
    enabled = await is_feature_enabled(
        Features.CLIENT_ACCOUNTS,
        "user-1",
        "free",
        FakeDb([
            flag(FeatureFlagScope.GLOBAL, True),
            flag(FeatureFlagScope.PLAN, True, plan_name="free"),
            flag(FeatureFlagScope.USER, False, user_id="user-1"),
        ]),
    )

    assert enabled is False


@pytest.mark.asyncio
async def test_require_feature_raises_for_disabled_feature():
    with pytest.raises(HTTPException) as exc_info:
        await require_feature(
            Features.CLIENT_ACCOUNTS,
            "user-1",
            "free",
            FakeDb([]),
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["code"] == "FEATURE_NOT_AVAILABLE"
    assert exc_info.value.detail["feature"] == Features.CLIENT_ACCOUNTS


@pytest.mark.asyncio
async def test_get_user_features_includes_client_accounts():
    features = await get_user_features(
        "user-1",
        "free",
        FakeDb([flag(FeatureFlagScope.GLOBAL, True)]),
    )

    assert features == {Features.CLIENT_ACCOUNTS: True}
