import hashlib
import hmac

import pytest

from app.services import paystack_service


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


class FakeAsyncClient:
    def __init__(self, response_payload):
        self.response_payload = response_payload
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, url, headers=None, json=None):
        self.requests.append(('post', url, headers, json))
        return FakeResponse(self.response_payload)

    async def get(self, url, headers=None):
        self.requests.append(('get', url, headers, None))
        return FakeResponse(self.response_payload)


def patch_async_client(monkeypatch, payload):
    client = FakeAsyncClient(payload)
    monkeypatch.setattr(
        paystack_service.httpx,
        'AsyncClient',
        lambda: client,
    )
    return client


def test_verify_webhook_signature_accepts_valid_signature(monkeypatch):
    payload = b'{"event":"charge.success"}'
    monkeypatch.setattr(paystack_service.settings, 'paystack_secret_key', 'test-secret')
    signature = hmac.new(
        b'test-secret',
        payload,
        hashlib.sha512,
    ).hexdigest()

    assert paystack_service.verify_webhook_signature(payload, signature) is True


def test_verify_webhook_signature_rejects_invalid_signature(monkeypatch):
    monkeypatch.setattr(paystack_service.settings, 'paystack_secret_key', 'test-secret')

    assert paystack_service.verify_webhook_signature(b'payload', 'bad-signature') is False


@pytest.mark.asyncio
async def test_initialize_transaction_returns_paystack_data(monkeypatch):
    monkeypatch.setattr(paystack_service.settings, 'paystack_secret_key', 'sk_test')
    client = patch_async_client(
        monkeypatch,
        {
            'status': True,
            'data': {
                'authorization_url': 'https://checkout.paystack.com/test',
                'reference': 'ref-1',
            },
        },
    )

    data = await paystack_service.initialize_transaction(
        email='user@example.com',
        amount_kobo=800000,
        plan_code='PLN_test',
        callback_url='http://localhost:3000/billing/callback',
        metadata={'plan': 'business'},
    )

    assert data['reference'] == 'ref-1'
    method, url, headers, json_payload = client.requests[0]
    assert method == 'post'
    assert url == f'{paystack_service.PAYSTACK_BASE}/transaction/initialize'
    assert headers['Authorization'] == 'Bearer sk_test'
    assert json_payload == {
        'email': 'user@example.com',
        'amount': 800000,
        'plan': 'PLN_test',
        'callback_url': 'http://localhost:3000/billing/callback',
        'metadata': {'plan': 'business'},
    }


@pytest.mark.asyncio
async def test_initialize_transaction_raises_on_paystack_failure(monkeypatch):
    patch_async_client(
        monkeypatch,
        {
            'status': False,
            'message': 'Invalid plan',
        },
    )

    with pytest.raises(ValueError, match='Paystack error: Invalid plan'):
        await paystack_service.initialize_transaction(
            email='user@example.com',
            amount_kobo=800000,
            plan_code='bad',
            callback_url='http://localhost:3000/callback',
            metadata={},
        )


@pytest.mark.asyncio
async def test_verify_transaction_returns_data_on_success(monkeypatch):
    client = patch_async_client(
        monkeypatch,
        {
            'status': True,
            'data': {'reference': 'ref-1', 'status': 'success'},
        },
    )

    data = await paystack_service.verify_transaction('ref-1')

    assert data == {'reference': 'ref-1', 'status': 'success'}
    assert client.requests[0][1] == f'{paystack_service.PAYSTACK_BASE}/transaction/verify/ref-1'


@pytest.mark.asyncio
async def test_verify_transaction_raises_on_failed_verification(monkeypatch):
    patch_async_client(
        monkeypatch,
        {
            'status': False,
            'message': 'Transaction not found',
        },
    )

    with pytest.raises(ValueError, match='Verification failed: Transaction not found'):
        await paystack_service.verify_transaction('missing-ref')


@pytest.mark.asyncio
async def test_cancel_subscription_returns_paystack_status(monkeypatch):
    client = patch_async_client(monkeypatch, {'status': True})

    cancelled = await paystack_service.cancel_subscription('SUB_test')

    assert cancelled is True
    method, url, _, json_payload = client.requests[0]
    assert method == 'post'
    assert url == f'{paystack_service.PAYSTACK_BASE}/subscription/disable'
    assert json_payload == {
        'code': 'SUB_test',
        'token': '',
    }


@pytest.mark.asyncio
async def test_get_subscription_returns_data_or_empty_dict(monkeypatch):
    client = patch_async_client(monkeypatch, {'status': True, 'data': {'code': 'SUB_test'}})

    data = await paystack_service.get_subscription('SUB_test')

    assert data == {'code': 'SUB_test'}
    assert client.requests[0][1] == f'{paystack_service.PAYSTACK_BASE}/subscription/SUB_test'

    patch_async_client(monkeypatch, {'status': True})
    assert await paystack_service.get_subscription('SUB_missing') == {}
