import json
from datetime import datetime, timedelta, timezone
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import (
    get_current_user_with_plan,
    get_db,
    is_permanent_practice_test_account,
)
from app.models.statement import (
    PlanName,
    Subscription,
    SubscriptionStatus,
    UsageRecord,
    UserProfile,
)
from app.services.paystack_service import (
    PAYSTACK_PLAN_CODES,
    cancel_subscription,
    initialize_transaction,
    verify_transaction,
    verify_webhook_signature,
)
from app.services.plan_limits import PLAN_LIMITS, get_all_plans_display
from app.services.queue_sync_service import get_queue_count


router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])
logger = structlog.get_logger()


class InitiateSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: str


class CancelSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(default=None, max_length=500)


@router.get("/plans")
async def get_plans():
    """Returns all plan definitions for the pricing page."""
    return {"plans": get_all_plans_display()}


@router.get("/me")
async def get_my_subscription(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Returns the current user subscription status and usage."""
    user_id = current_user["sub"]
    profile = current_user["profile"]

    sub_result = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    subscription = sub_result.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    usage_result = await db.execute(
        select(UsageRecord).where(
            UsageRecord.user_id == user_id,
            UsageRecord.period_start <= now,
            UsageRecord.period_end >= now,
        ).order_by(UsageRecord.period_start.desc()).limit(1)
    )
    usage = usage_result.scalar_one_or_none()

    plan = PlanName(profile.plan or PlanName.FREE.value)
    limits = PLAN_LIMITS[plan]
    review_queue_count = (
        await get_queue_count(user_id, db)
        if limits.review_queue else 0
    )

    return {
        "plan": plan.value,
        "plan_display": limits.display_name,
        "status": subscription.status.value if subscription else "active",
        "is_on_trial": subscription.is_on_trial if subscription else False,
        "trial_ends_at": (
            subscription.trial_ends_at.isoformat()
            if subscription and subscription.trial_ends_at else None
        ),
        "current_period_end": (
            subscription.current_period_end.isoformat()
            if subscription and subscription.current_period_end else None
        ),
        "cancelled_at": (
            subscription.cancelled_at.isoformat()
            if subscription and subscription.cancelled_at else None
        ),
        "usage": {
            "uploads_used": usage.uploads_used if usage else 0,
            "uploads_limit": limits.uploads_per_month,
            "pages_used": usage.pages_used if usage else 0,
            "pages_limit": limits.pages_per_month,
            "period_resets_at": usage.period_end.isoformat() if usage else None,
            "upload_pct": round(
                (usage.uploads_used / limits.uploads_per_month * 100)
                if usage and limits.uploads_per_month > 0 else 0,
                1,
            ),
            "page_pct": round(
                (usage.pages_used / limits.pages_per_month * 100)
                if usage and limits.pages_per_month > 0 else 0,
                1,
            ),
        },
        "features": {
            "bulk_classification": limits.bulk_classification,
            "category_reports": limits.category_reports,
            "reference_transfer": limits.reference_transfer,
            "client_accounts": limits.client_accounts,
            "branded_reports": limits.branded_reports,
            "review_queue": limits.review_queue,
            "classification_edit": limits.classification_edit,
        },
        "review_queue_count": review_queue_count,
        "extra_clients_purchased": profile.extra_clients_purchased or 0,
    }


@router.post("/initiate")
async def initiate_subscription(
    body: InitiateSubscriptionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Initiates a new subscription and returns a Paystack authorization URL."""
    user_id = current_user["sub"]
    profile = current_user["profile"]

    if body.plan not in ("business", "practice"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PLAN", "message": "Invalid plan selected"},
        )

    if profile.plan == body.plan:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ALREADY_ON_PLAN",
                "message": f"You are already on the {body.plan} plan",
            },
        )

    sub_result = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    existing_sub = sub_result.scalar_one_or_none()
    is_trial_eligible = not (existing_sub and existing_sub.has_used_trial)

    plan_code = PAYSTACK_PLAN_CODES.get(body.plan)
    if not plan_code:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "PLAN_NOT_CONFIGURED"},
        )

    plan_limits = PLAN_LIMITS[PlanName(body.plan)]

    try:
        data = await initialize_transaction(
            email=current_user.get("email", ""),
            amount_kobo=plan_limits.price_kobo,
            plan_code=plan_code,
            callback_url=f"{settings.frontend_url}/settings/subscription/callback",
            metadata={
                "user_id": user_id,
                "plan": body.plan,
                "is_trial": is_trial_eligible,
                "trial_days": plan_limits.trial_days if is_trial_eligible else 0,
            },
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "PAYMENT_INIT_FAILED", "message": str(exc)},
        ) from exc

    return {
        "authorization_url": data["authorization_url"],
        "reference": data["reference"],
        "is_trial": is_trial_eligible,
        "trial_days": plan_limits.trial_days if is_trial_eligible else 0,
    }


@router.get("/callback")
async def subscription_callback(
    reference: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Verifies a completed Paystack transaction and activates the plan."""
    user_id = current_user["sub"]

    try:
        transaction = await verify_transaction(reference)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VERIFICATION_FAILED"},
        ) from exc

    if transaction.get("status") != "success":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "PAYMENT_NOT_SUCCESSFUL"},
        )

    metadata = transaction.get("metadata", {})
    plan = metadata.get("plan")
    is_trial = metadata.get("is_trial", False)
    trial_days = metadata.get("trial_days", 0)

    if not plan:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MISSING_PLAN"},
        )

    await _activate_subscription(
        user_id=user_id,
        plan=PlanName(plan),
        is_trial=is_trial,
        trial_days=trial_days,
        paystack_data=transaction,
        db=db,
    )

    return {
        "success": True,
        "plan": plan,
        "message": f"Welcome to the {PLAN_LIMITS[PlanName(plan)].display_name} plan!",
    }


@router.post("/cancel")
async def cancel_my_subscription(
    body: CancelSubscriptionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Cancels the current subscription while preserving access until period end."""
    user_id = current_user["sub"]

    sub_result = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    subscription = sub_result.scalar_one_or_none()

    if not subscription or subscription.status == SubscriptionStatus.CANCELLED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NO_ACTIVE_SUBSCRIPTION"},
        )

    if subscription.paystack_subscription_code:
        await cancel_subscription(subscription.paystack_subscription_code)

    subscription.status = SubscriptionStatus.CANCELLED
    subscription.cancelled_at = datetime.now(timezone.utc)
    subscription.cancellation_reason = body.reason

    await db.commit()

    logger.info("subscription_cancelled", user_id=user_id)

    return {
        "success": True,
        "access_until": (
            subscription.current_period_end.isoformat()
            if subscription.current_period_end else None
        ),
        "message": (
            "Your subscription has been cancelled. "
            "You will continue to have access until the end of your current billing period."
        ),
    }


@router.post("/webhook")
async def paystack_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    """Receives verified webhook events from Paystack."""
    payload = await request.body()
    signature = request.headers.get("x-paystack-signature", "")

    if not verify_webhook_signature(payload, signature):
        logger.warning("webhook_invalid_signature")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid signature",
        )

    event = json.loads(payload)
    event_type = event.get("event")
    data = event.get("data", {})

    logger.info("webhook_received", event_type=event_type)

    if event_type == "subscription.create":
        await _handle_subscription_create(data, db)
    elif event_type == "invoice.payment_failed":
        await _handle_payment_failed(data, db)
    elif event_type == "invoice.update":
        await _handle_payment_success(data, db)
    elif event_type == "subscription.disable":
        await _handle_subscription_disable(data, db)
    elif event_type == "subscription.expiring_cards":
        logger.info("card_expiring", data=data)

    return {"status": True}


async def _activate_subscription(
    user_id: str,
    plan: PlanName,
    is_trial: bool,
    trial_days: int,
    paystack_data: dict,
    db: AsyncSession,
):
    now = datetime.now(timezone.utc)

    profile_result = await db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    )
    profile = profile_result.scalar_one_or_none()
    if profile:
        profile.plan = plan.value

    sub_result = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    subscription = sub_result.scalar_one_or_none()

    period_start = now
    period_end = now + timedelta(days=30)
    trial_ends = now + timedelta(days=trial_days) if is_trial else None
    status_value = SubscriptionStatus.TRIALING if is_trial else SubscriptionStatus.ACTIVE

    if subscription:
        subscription.plan = plan
        subscription.status = status_value
        subscription.is_on_trial = is_trial
        subscription.trial_ends_at = trial_ends
        subscription.current_period_start = period_start
        subscription.current_period_end = period_end
        subscription.payment_failed_at = None
        subscription.payment_retry_count = 0
        if is_trial and not subscription.has_used_trial:
            subscription.has_used_trial = True
    else:
        subscription = Subscription(
            user_id=user_id,
            plan=plan,
            status=status_value,
            is_on_trial=is_trial,
            trial_ends_at=trial_ends,
            has_used_trial=is_trial,
            current_period_start=period_start,
            current_period_end=period_end,
            paystack_customer_code=paystack_data.get("customer", {}).get("customer_code"),
        )
        db.add(subscription)

    usage = UsageRecord(
        user_id=user_id,
        period_start=period_start,
        period_end=period_end,
        plan_at_period_start=plan,
        uploads_used=0,
        pages_used=0,
    )
    db.add(usage)
    await db.commit()


async def _handle_subscription_create(data: dict, db: AsyncSession):
    subscription_code = data.get("subscription_code")
    customer_code = data.get("customer", {}).get("customer_code")

    sub_result = await db.execute(
        select(Subscription).where(
            Subscription.paystack_customer_code == customer_code
        )
    )
    subscription = sub_result.scalar_one_or_none()
    if subscription:
        subscription.paystack_subscription_code = subscription_code
        subscription.status = SubscriptionStatus.ACTIVE
        await db.commit()


async def _handle_payment_failed(data: dict, db: AsyncSession):
    subscription_code = data.get("subscription", {}).get("subscription_code")
    if not subscription_code:
        return

    sub_result = await db.execute(
        select(Subscription).where(
            Subscription.paystack_subscription_code == subscription_code
        )
    )
    subscription = sub_result.scalar_one_or_none()
    if not subscription:
        return

    now = datetime.now(timezone.utc)
    subscription.payment_retry_count = (subscription.payment_retry_count or 0) + 1

    if not subscription.payment_failed_at:
        subscription.payment_failed_at = now

    days_since_failure = (now - subscription.payment_failed_at).days

    if days_since_failure >= 7:
        subscription.status = SubscriptionStatus.EXPIRED
        subscription.plan = PlanName.FREE

        profile_result = await db.execute(
            select(UserProfile).where(UserProfile.user_id == subscription.user_id)
        )
        profile = profile_result.scalar_one_or_none()
        if profile:
            if is_permanent_practice_test_account(user_id=profile.user_id):
                profile.plan = PlanName.PRACTICE.value
            else:
                profile.plan = PlanName.FREE.value
        logger.warning(
            "subscription_expired_payment_failure",
            user_id=subscription.user_id,
        )
    else:
        subscription.status = SubscriptionStatus.PAST_DUE

    await db.commit()


async def _handle_payment_success(data: dict, db: AsyncSession):
    subscription_code = data.get("subscription", {}).get("subscription_code")
    if not subscription_code:
        return

    sub_result = await db.execute(
        select(Subscription).where(
            Subscription.paystack_subscription_code == subscription_code
        )
    )
    subscription = sub_result.scalar_one_or_none()
    if subscription:
        subscription.status = SubscriptionStatus.ACTIVE
        subscription.payment_failed_at = None
        subscription.payment_retry_count = 0

        now = datetime.now(timezone.utc)
        subscription.current_period_start = now
        subscription.current_period_end = now + timedelta(days=30)

        new_usage = UsageRecord(
            user_id=subscription.user_id,
            period_start=now,
            period_end=now + timedelta(days=30),
            plan_at_period_start=subscription.plan,
            uploads_used=0,
            pages_used=0,
        )
        db.add(new_usage)
        await db.commit()


async def _handle_subscription_disable(data: dict, db: AsyncSession):
    subscription_code = data.get("subscription_code")
    if not subscription_code:
        return

    sub_result = await db.execute(
        select(Subscription).where(
            Subscription.paystack_subscription_code == subscription_code
        )
    )
    subscription = sub_result.scalar_one_or_none()
    if subscription:
        subscription.status = SubscriptionStatus.CANCELLED
        await db.commit()
