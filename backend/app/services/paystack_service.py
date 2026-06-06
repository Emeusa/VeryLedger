import hashlib
import hmac

import httpx
import structlog

from app.config import settings


logger = structlog.get_logger()

PAYSTACK_BASE = 'https://api.paystack.co'

PAYSTACK_PLAN_CODES = {
    'business': settings.paystack_business_plan_code,
    'practice': settings.paystack_practice_plan_code,
}


def verify_webhook_signature(payload: bytes, signature: str) -> bool:
    '''
    Verifies that a webhook request genuinely came from Paystack.
    Must be called before processing any webhook event.
    '''
    expected = hmac.new(
        settings.paystack_secret_key.encode(),
        payload,
        hashlib.sha512,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


async def initialize_transaction(
    email: str,
    amount_kobo: int,
    plan_code: str,
    callback_url: str,
    metadata: dict,
) -> dict:
    '''
    Initializes a Paystack transaction for a subscription.
    Returns authorization_url for redirect.
    '''
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f'{PAYSTACK_BASE}/transaction/initialize',
            headers={
                'Authorization': f'Bearer {settings.paystack_secret_key}',
                'Content-Type': 'application/json',
            },
            json={
                'email': email,
                'amount': amount_kobo,
                'plan': plan_code,
                'callback_url': callback_url,
                'metadata': metadata,
            },
        )
        data = response.json()
        if not data.get('status'):
            logger.error('paystack_init_failed', error=data.get('message'))
            raise ValueError(f'Paystack error: {data.get("message")}')
        return data['data']


async def verify_transaction(reference: str) -> dict:
    '''Verifies a completed Paystack transaction by reference.'''
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f'{PAYSTACK_BASE}/transaction/verify/{reference}',
            headers={'Authorization': f'Bearer {settings.paystack_secret_key}'},
        )
        data = response.json()
        if not data.get('status'):
            raise ValueError(f'Verification failed: {data.get("message")}')
        return data['data']


async def cancel_subscription(subscription_code: str) -> bool:
    '''Cancels a Paystack subscription.'''
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f'{PAYSTACK_BASE}/subscription/disable',
            headers={
                'Authorization': f'Bearer {settings.paystack_secret_key}',
                'Content-Type': 'application/json',
            },
            json={
                'code': subscription_code,
                'token': '',
            },
        )
        data = response.json()
        return data.get('status', False)


async def get_subscription(subscription_code: str) -> dict:
    '''Fetches subscription details from Paystack.'''
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f'{PAYSTACK_BASE}/subscription/{subscription_code}',
            headers={'Authorization': f'Bearer {settings.paystack_secret_key}'},
        )
        return response.json().get('data', {})
