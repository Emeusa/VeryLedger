import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.models.statement import (
    PlanName,
    Subscription,
    SubscriptionStatus,
    UsageRecord,
    UserProfile,
)
from app.routers import subscriptions


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar(self):
        return self.value


class FakeDb:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.added = []
        self.commits = 0
        self.executed_queries = []

    async def execute(self, query):
        self.executed_queries.append(query)
        return FakeResult(self.results.pop(0) if self.results else None)

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.commits += 1


class FakeRequest:
    def __init__(self, payload, signature='sig'):
        self._payload = payload
        self.headers = {'x-paystack-signature': signature}

    async def body(self):
        return self._payload


def current_user(plan='free', user_id='user-1', email='user@example.com'):
    return {
        'sub': user_id,
        'email': email,
        'profile': UserProfile(
            user_id=user_id,
            plan=plan,
            extra_clients_purchased=2,
        ),
    }


def usage_record(uploads_used=2, pages_used=40):
    now = datetime.now(timezone.utc)
    return UsageRecord(
        user_id='user-1',
        period_start=now - timedelta(days=2),
        period_end=now + timedelta(days=28),
        plan_at_period_start=PlanName.PRACTICE,
        uploads_used=uploads_used,
        pages_used=pages_used,
    )


@pytest.mark.asyncio
async def test_get_plans_returns_public_plan_metadata():
    response = await subscriptions.get_plans()

    assert [plan['plan'] for plan in response['plans']] == [
        'free',
        'business',
        'practice',
    ]


@pytest.mark.asyncio
async def test_get_my_subscription_returns_subscription_usage_and_features():
    now = datetime.now(timezone.utc)
    subscription = Subscription(
        user_id='user-1',
        plan=PlanName.PRACTICE,
        status=SubscriptionStatus.TRIALING,
        is_on_trial=True,
        trial_ends_at=now + timedelta(days=7),
        current_period_end=now + timedelta(days=30),
    )
    usage = usage_record(uploads_used=25, pages_used=250)

    response = await subscriptions.get_my_subscription(
        db=FakeDb([subscription, usage, 12]),
        current_user=current_user(plan='practice'),
    )

    assert response['plan'] == 'practice'
    assert response['plan_display'] == 'Practice'
    assert response['status'] == 'trialing'
    assert response['is_on_trial'] is True
    assert response['usage']['uploads_used'] == 25
    assert response['usage']['uploads_limit'] == 50
    assert response['usage']['upload_pct'] == 50.0
    assert response['usage']['page_pct'] == 50.0
    assert response['features']['client_accounts'] is True
    assert response['features']['reference_transfer'] is True
    assert response['extra_clients_purchased'] == 2
    assert response['review_queue_count'] == 12


@pytest.mark.asyncio
async def test_initiate_subscription_rejects_invalid_plan():
    with pytest.raises(HTTPException) as exc_info:
        await subscriptions.initiate_subscription(
            subscriptions.InitiateSubscriptionRequest(plan='free'),
            db=FakeDb(),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail['code'] == 'INVALID_PLAN'


@pytest.mark.asyncio
async def test_initiate_subscription_rejects_same_plan():
    with pytest.raises(HTTPException) as exc_info:
        await subscriptions.initiate_subscription(
            subscriptions.InitiateSubscriptionRequest(plan='business'),
            db=FakeDb(),
            current_user=current_user(plan='business'),
        )

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail['code'] == 'ALREADY_ON_PLAN'


@pytest.mark.asyncio
async def test_initiate_subscription_rejects_missing_paystack_plan_code(monkeypatch):
    monkeypatch.setattr(subscriptions, 'PAYSTACK_PLAN_CODES', {
        'business': '',
        'practice': '',
    })

    with pytest.raises(HTTPException) as exc_info:
        await subscriptions.initiate_subscription(
            subscriptions.InitiateSubscriptionRequest(plan='business'),
            db=FakeDb([None]),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail['code'] == 'PLAN_NOT_CONFIGURED'


@pytest.mark.asyncio
async def test_initiate_subscription_returns_paystack_checkout_data(monkeypatch):
    monkeypatch.setattr(subscriptions, 'PAYSTACK_PLAN_CODES', {
        'business': 'PLN_business',
        'practice': 'PLN_practice',
    })
    calls = []

    async def fake_initialize_transaction(**kwargs):
        calls.append(kwargs)
        return {
            'authorization_url': 'https://checkout.paystack.com/test',
            'reference': 'ref-1',
        }

    monkeypatch.setattr(
        subscriptions,
        'initialize_transaction',
        fake_initialize_transaction,
    )

    response = await subscriptions.initiate_subscription(
        subscriptions.InitiateSubscriptionRequest(plan='business'),
        db=FakeDb([None]),
        current_user=current_user(),
    )

    assert response == {
        'authorization_url': 'https://checkout.paystack.com/test',
        'reference': 'ref-1',
        'is_trial': True,
        'trial_days': 14,
    }
    assert calls[0]['amount_kobo'] == 800000
    assert calls[0]['plan_code'] == 'PLN_business'
    assert calls[0]['metadata']['plan'] == 'business'


@pytest.mark.asyncio
async def test_subscription_callback_rejects_failed_verification(monkeypatch):
    async def fake_verify_transaction(reference):
        raise ValueError('bad ref')

    monkeypatch.setattr(subscriptions, 'verify_transaction', fake_verify_transaction)

    with pytest.raises(HTTPException) as exc_info:
        await subscriptions.subscription_callback(
            reference='bad',
            db=FakeDb(),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail['code'] == 'VERIFICATION_FAILED'


@pytest.mark.asyncio
async def test_subscription_callback_rejects_unsuccessful_payment(monkeypatch):
    async def fake_verify_transaction(reference):
        return {'status': 'abandoned', 'metadata': {'plan': 'business'}}

    monkeypatch.setattr(subscriptions, 'verify_transaction', fake_verify_transaction)

    with pytest.raises(HTTPException) as exc_info:
        await subscriptions.subscription_callback(
            reference='ref-1',
            db=FakeDb(),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail['code'] == 'PAYMENT_NOT_SUCCESSFUL'


@pytest.mark.asyncio
async def test_subscription_callback_activates_valid_plan(monkeypatch):
    async def fake_verify_transaction(reference):
        return {
            'status': 'success',
            'metadata': {'plan': 'practice', 'is_trial': True, 'trial_days': 14},
            'customer': {'customer_code': 'CUS_test'},
        }

    monkeypatch.setattr(subscriptions, 'verify_transaction', fake_verify_transaction)
    profile = UserProfile(user_id='user-1', plan='free')
    db = FakeDb([profile, None])

    response = await subscriptions.subscription_callback(
        reference='ref-1',
        db=db,
        current_user=current_user(),
    )

    assert response['success'] is True
    assert response['plan'] == 'practice'
    assert profile.plan == 'practice'
    assert db.commits == 1

    added_subscription = next(item for item in db.added if isinstance(item, Subscription))
    added_usage = next(item for item in db.added if isinstance(item, UsageRecord))
    assert added_subscription.plan == PlanName.PRACTICE
    assert added_subscription.status == SubscriptionStatus.TRIALING
    assert added_subscription.has_used_trial is True
    assert added_subscription.paystack_customer_code == 'CUS_test'
    assert added_usage.plan_at_period_start == PlanName.PRACTICE


@pytest.mark.asyncio
async def test_cancel_subscription_rejects_missing_or_cancelled_subscription():
    with pytest.raises(HTTPException) as exc_info:
        await subscriptions.cancel_my_subscription(
            subscriptions.CancelSubscriptionRequest(reason='done'),
            db=FakeDb([None]),
            current_user=current_user(),
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail['code'] == 'NO_ACTIVE_SUBSCRIPTION'


@pytest.mark.asyncio
async def test_cancel_subscription_marks_subscription_cancelled(monkeypatch):
    cancel_calls = []

    async def fake_cancel_subscription(code):
        cancel_calls.append(code)
        return True

    monkeypatch.setattr(subscriptions, 'cancel_subscription', fake_cancel_subscription)
    now = datetime.now(timezone.utc)
    subscription = Subscription(
        user_id='user-1',
        plan=PlanName.BUSINESS,
        status=SubscriptionStatus.ACTIVE,
        paystack_subscription_code='SUB_test',
        current_period_end=now + timedelta(days=10),
    )
    db = FakeDb([subscription])

    response = await subscriptions.cancel_my_subscription(
        subscriptions.CancelSubscriptionRequest(reason='not needed'),
        db=db,
        current_user=current_user(),
    )

    assert response['success'] is True
    assert response['access_until'] == subscription.current_period_end.isoformat()
    assert subscription.status == SubscriptionStatus.CANCELLED
    assert subscription.cancellation_reason == 'not needed'
    assert cancel_calls == ['SUB_test']
    assert db.commits == 1


@pytest.mark.asyncio
async def test_webhook_rejects_invalid_signature(monkeypatch):
    monkeypatch.setattr(subscriptions, 'verify_webhook_signature', lambda payload, signature: False)

    with pytest.raises(HTTPException) as exc_info:
        await subscriptions.paystack_webhook(
            FakeRequest(b'{}', signature='bad'),
            db=FakeDb(),
        )

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_webhook_processes_subscription_create(monkeypatch):
    monkeypatch.setattr(subscriptions, 'verify_webhook_signature', lambda payload, signature: True)
    subscription = Subscription(
        user_id='user-1',
        plan=PlanName.BUSINESS,
        status=SubscriptionStatus.TRIALING,
        paystack_customer_code='CUS_test',
    )
    payload = json.dumps({
        'event': 'subscription.create',
        'data': {
            'subscription_code': 'SUB_test',
            'customer': {'customer_code': 'CUS_test'},
        },
    }).encode()
    db = FakeDb([subscription])

    response = await subscriptions.paystack_webhook(FakeRequest(payload), db=db)

    assert response == {'status': True}
    assert subscription.paystack_subscription_code == 'SUB_test'
    assert subscription.status == SubscriptionStatus.ACTIVE
    assert db.commits == 1


@pytest.mark.asyncio
async def test_payment_failed_sets_past_due_before_expiry():
    subscription = Subscription(
        user_id='user-1',
        plan=PlanName.BUSINESS,
        status=SubscriptionStatus.ACTIVE,
        paystack_subscription_code='SUB_test',
        payment_retry_count=0,
    )
    db = FakeDb([subscription])

    await subscriptions._handle_payment_failed(
        {'subscription': {'subscription_code': 'SUB_test'}},
        db,
    )

    assert subscription.status == SubscriptionStatus.PAST_DUE
    assert subscription.payment_retry_count == 1
    assert subscription.payment_failed_at is not None
    assert db.commits == 1


@pytest.mark.asyncio
async def test_payment_failed_expires_after_seven_days_and_downgrades_profile():
    profile = UserProfile(user_id='user-1', plan='business')
    subscription = Subscription(
        user_id='user-1',
        plan=PlanName.BUSINESS,
        status=SubscriptionStatus.PAST_DUE,
        paystack_subscription_code='SUB_test',
        payment_retry_count=2,
        payment_failed_at=datetime.now(timezone.utc) - timedelta(days=8),
    )
    db = FakeDb([subscription, profile])

    await subscriptions._handle_payment_failed(
        {'subscription': {'subscription_code': 'SUB_test'}},
        db,
    )

    assert subscription.status == SubscriptionStatus.EXPIRED
    assert subscription.plan == PlanName.FREE
    assert profile.plan == 'free'
    assert db.commits == 1


@pytest.mark.asyncio
async def test_payment_failed_expiry_keeps_permanent_test_account_practice(monkeypatch):
    test_user_id = 'ef8889be-f7d2-41d1-8190-d9436d9cc121'
    profile = UserProfile(user_id=test_user_id, plan='practice')
    subscription = Subscription(
        user_id=test_user_id,
        plan=PlanName.PRACTICE,
        status=SubscriptionStatus.PAST_DUE,
        paystack_subscription_code='SUB_test',
        payment_retry_count=2,
        payment_failed_at=datetime.now(timezone.utc) - timedelta(days=8),
    )
    monkeypatch.setattr(
        subscriptions.settings,
        'practice_test_account_user_ids',
        [test_user_id],
    )
    db = FakeDb([subscription, profile])

    await subscriptions._handle_payment_failed(
        {'subscription': {'subscription_code': 'SUB_test'}},
        db,
    )

    assert subscription.status == SubscriptionStatus.EXPIRED
    assert subscription.plan == PlanName.FREE
    assert profile.plan == 'practice'
    assert db.commits == 1


@pytest.mark.asyncio
async def test_payment_success_resets_failure_state_and_creates_usage_record():
    subscription = Subscription(
        user_id='user-1',
        plan=PlanName.PRACTICE,
        status=SubscriptionStatus.PAST_DUE,
        paystack_subscription_code='SUB_test',
        payment_failed_at=datetime.now(timezone.utc),
        payment_retry_count=3,
    )
    db = FakeDb([subscription])

    await subscriptions._handle_payment_success(
        {'subscription': {'subscription_code': 'SUB_test'}},
        db,
    )

    assert subscription.status == SubscriptionStatus.ACTIVE
    assert subscription.payment_failed_at is None
    assert subscription.payment_retry_count == 0
    assert len(db.added) == 1
    assert isinstance(db.added[0], UsageRecord)
    assert db.commits == 1


@pytest.mark.asyncio
async def test_subscription_disable_marks_cancelled():
    subscription = Subscription(
        user_id='user-1',
        plan=PlanName.PRACTICE,
        status=SubscriptionStatus.ACTIVE,
        paystack_subscription_code='SUB_test',
    )
    db = FakeDb([subscription])

    await subscriptions._handle_subscription_disable(
        {'subscription_code': 'SUB_test'},
        db,
    )

    assert subscription.status == SubscriptionStatus.CANCELLED
    assert db.commits == 1
