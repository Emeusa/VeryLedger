from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.routers.reference_transfer import _require_reference_transfer_plan


def current_user(plan):
    return {
        "sub": "user-1",
        "profile": SimpleNamespace(plan=plan),
    }


@pytest.mark.parametrize("plan", ["free", "business"])
def test_reference_transfer_rejects_non_practice_plans(plan):
    with pytest.raises(HTTPException) as exc_info:
        _require_reference_transfer_plan(current_user(plan))

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["code"] == "FEATURE_NOT_ON_PLAN"
    assert exc_info.value.detail["feature"] == "reference_transfer"
    assert exc_info.value.detail["upgrade_url"] == "/pricing"


def test_reference_transfer_allows_practice_plan():
    _require_reference_transfer_plan(current_user("practice"))


@pytest.mark.parametrize("plan", [None, "accountant"])
def test_reference_transfer_treats_missing_or_invalid_plan_as_free(plan):
    with pytest.raises(HTTPException) as exc_info:
        _require_reference_transfer_plan(current_user(plan))

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["code"] == "FEATURE_NOT_ON_PLAN"
