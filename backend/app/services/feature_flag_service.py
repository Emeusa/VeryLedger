from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from app.models.statement import FeatureFlag, FeatureFlagScope, PlanName
from app.services.plan_limits import PLAN_LIMITS

logger = structlog.get_logger()


# ─── Feature name constants ───────────────────────────────────
# Add new feature names here as the product grows.
# Never use raw strings in code — always use these constants.

class Features:
    CLIENT_ACCOUNTS = 'client_accounts'
    # Future features go here:
    # MULTI_CURRENCY   = 'multi_currency'
    # AI_INSIGHTS      = 'ai_insights'
    # WHITE_LABEL      = 'white_label'


PLAN_FEATURE_MAP = {
    Features.CLIENT_ACCOUNTS: 'client_accounts',
    # Add new features here as they are built.
}


async def is_feature_enabled(
    feature_name: str,
    user_id: str,
    user_plan: str,
    db: AsyncSession,
) -> bool:
    '''
    Evaluates whether a feature is enabled for a specific user.

    Layer 1: plan limits.
    Layer 2: database feature flags for overrides and early access.

    Plan-enabled features return True immediately. Otherwise, database flag
    priority remains USER > PLAN > GLOBAL > default False.
    '''
    plan_field = PLAN_FEATURE_MAP.get(feature_name)
    if plan_field:
        try:
            plan_limits = PLAN_LIMITS[PlanName(user_plan)]
            if getattr(plan_limits, plan_field, False):
                return True
        except (KeyError, ValueError):
            pass

    result = await db.execute(
        select(FeatureFlag).where(
            and_(
                FeatureFlag.feature_name == feature_name,
                or_(
                    and_(
                        FeatureFlag.scope == FeatureFlagScope.USER,
                        FeatureFlag.user_id == user_id,
                    ),
                    and_(
                        FeatureFlag.scope == FeatureFlagScope.PLAN,
                        FeatureFlag.plan_name == user_plan,
                    ),
                    FeatureFlag.scope == FeatureFlagScope.GLOBAL,
                )
            )
        )
    )
    flags = result.scalars().all()

    if not flags:
        return False  # default: off

    # Find the highest-priority matching flag
    # Priority: USER > PLAN > GLOBAL
    for scope in (FeatureFlagScope.USER, FeatureFlagScope.PLAN, FeatureFlagScope.GLOBAL):
        for flag in flags:
            if flag.scope == scope:
                return flag.is_enabled

    return False


async def require_feature(
    feature_name: str,
    user_id: str,
    user_plan: str,
    db: AsyncSession,
) -> None:
    '''
    Raises HTTPException 403 if feature is not enabled.
    Use as a dependency or inline guard inside endpoints.
    '''
    from fastapi import HTTPException, status

    enabled = await is_feature_enabled(feature_name, user_id, user_plan, db)
    if not enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                'code': 'FEATURE_NOT_AVAILABLE',
                'message': (
                    'This feature is not available on your current plan. '
                    'Upgrade to the Accountant plan to access Client Accounts.'
                ),
                'feature': feature_name,
                'upgrade_url': '/pricing',
            }
        )


async def get_user_features(
    user_id: str,
    user_plan: str,
    db: AsyncSession,
) -> dict:
    '''
    Returns a dict of all features and their enabled status for a user.
    Used by the frontend to know which UI elements to show.
    Call this once per session and cache on the client.
    '''
    all_features = [
        Features.CLIENT_ACCOUNTS,
        # add new features here as they are built
    ]

    feature_status = {}
    for feature in all_features:
        feature_status[feature] = await is_feature_enabled(
            feature, user_id, user_plan, db
        )

    return feature_status
