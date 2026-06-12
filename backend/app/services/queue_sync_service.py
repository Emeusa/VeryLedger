import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.statement import ClientAccount, UnresolvedTransaction

logger = structlog.get_logger()

LARGE_AMOUNT_THRESHOLD = 50_000.0


def _coerce_uuid(value):
    if value is None or isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def _safe_float(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _clean_transaction_ids(transaction_ids: Sequence[str]) -> list[str]:
    return [
        transaction_id
        for transaction_id in (str(item or '').strip() for item in transaction_ids)
        if transaction_id
    ]


def _build_queue_records(
    *,
    user_id: str,
    job_id: str,
    transactions: Sequence[Dict],
    client_account_id,
    client_name: Optional[str],
    client_colour: str,
) -> list[UnresolvedTransaction]:
    records: list[UnresolvedTransaction] = []
    for transaction in transactions:
        if not transaction.get('requires_user_review'):
            continue

        transaction_id = str(transaction.get('transaction_id') or '').strip()
        if not transaction_id:
            continue

        debit = _safe_float(transaction.get('debit'))
        credit = _safe_float(transaction.get('credit'))
        amount = max(debit, credit)

        records.append(
            UnresolvedTransaction(
                user_id=user_id,
                job_id=str(job_id),
                client_account_id=client_account_id,
                client_account_name=client_name,
                client_account_colour=client_colour,
                transaction_id=transaction_id,
                trans_date=(transaction.get('trans_date') or '')[:10],
                description_raw=(transaction.get('description_raw') or '')[:500],
                counterparty_name=transaction.get('counterparty_name'),
                counterparty_bank=transaction.get('counterparty_bank'),
                direction=transaction.get('direction', 'unknown'),
                debit=debit,
                credit=credit,
                amount=amount,
                transaction_type=transaction.get('transaction_type'),
                current_category=transaction.get('accounting_category'),
                classification_note=transaction.get('classification_note'),
                confidence=transaction.get('confidence', 'medium'),
                is_large_amount=amount >= LARGE_AMOUNT_THRESHOLD,
                is_resolved=False,
            )
        )
    return records


async def _load_client_cache_async(client_account_id, db: AsyncSession):
    client_uuid = _coerce_uuid(client_account_id)
    client_name = None
    client_colour = '#64748b'

    if client_uuid:
        result = await db.execute(
            select(ClientAccount).where(ClientAccount.id == client_uuid)
        )
        client_account = result.scalar_one_or_none()
        if client_account:
            client_name = client_account.name
            client_colour = client_account.colour

    return client_uuid, client_name, client_colour


def _load_client_cache_sync(client_account_id, db_session):
    client_uuid = _coerce_uuid(client_account_id)
    client_name = None
    client_colour = '#64748b'

    if client_uuid:
        client_account = (
            db_session.query(ClientAccount)
            .filter(ClientAccount.id == client_uuid)
            .first()
        )
        if client_account:
            client_name = client_account.name
            client_colour = client_account.colour

    return client_uuid, client_name, client_colour


async def populate_from_report(
    user_id: str,
    job_id: str,
    transactions: List[Dict],
    client_account_id: Optional[str],
    db: AsyncSession,
) -> int:
    '''
    Rebuilds active review queue rows for one processed statement.

    The queue is an operational inbox for transactions that still need human
    review, not a full transaction history. It mirrors report JSON rows where
    requires_user_review is True.
    '''
    client_uuid, client_name, client_colour = await _load_client_cache_async(
        client_account_id,
        db,
    )

    await db.execute(
        delete(UnresolvedTransaction).where(
            UnresolvedTransaction.user_id == user_id,
            UnresolvedTransaction.job_id == str(job_id),
        )
    )

    records = _build_queue_records(
        user_id=user_id,
        job_id=job_id,
        transactions=transactions,
        client_account_id=client_uuid,
        client_name=client_name,
        client_colour=client_colour,
    )
    if records:
        db.add_all(records)

    logger.info('queue_populated', job_id=job_id, count=len(records), user_id=user_id)
    return len(records)


def populate_from_report_sync(
    user_id: str,
    job_id: str,
    transactions: Sequence[Dict],
    client_account_id,
    db_session,
) -> int:
    '''
    Sync-session variant for Celery tasks and local backfills.

    The caller is responsible for committing the session.
    '''
    client_uuid, client_name, client_colour = _load_client_cache_sync(
        client_account_id,
        db_session,
    )

    db_session.execute(
        delete(UnresolvedTransaction).where(
            UnresolvedTransaction.user_id == user_id,
            UnresolvedTransaction.job_id == str(job_id),
        )
    )

    records = _build_queue_records(
        user_id=user_id,
        job_id=job_id,
        transactions=transactions,
        client_account_id=client_uuid,
        client_name=client_name,
        client_colour=client_colour,
    )
    if records:
        db_session.add_all(records)

    logger.info('queue_populated', job_id=job_id, count=len(records), user_id=user_id)
    return len(records)


async def mark_resolved(
    transaction_ids: List[str],
    method: str,
    db: AsyncSession,
    *,
    user_id: str | None = None,
    job_id: str | None = None,
) -> int:
    '''
    Marks queue rows resolved after classification or reference transfer.
    '''
    cleaned_ids = _clean_transaction_ids(transaction_ids)
    if not cleaned_ids:
        return 0

    conditions = [
        UnresolvedTransaction.transaction_id.in_(cleaned_ids),
        UnresolvedTransaction.is_resolved == False,
    ]
    if user_id:
        conditions.append(UnresolvedTransaction.user_id == user_id)
    if job_id:
        conditions.append(UnresolvedTransaction.job_id == str(job_id))

    now = datetime.now(timezone.utc)
    result = await db.execute(
        update(UnresolvedTransaction)
        .where(*conditions)
        .values(
            is_resolved=True,
            resolved_at=now,
            resolved_by_method=method,
        )
    )
    count = result.rowcount

    logger.info('queue_items_resolved', count=count, method=method, user_id=user_id, job_id=job_id)
    return count


def mark_resolved_sync(
    transaction_ids: List[str],
    method: str,
    db_session,
    *,
    user_id: str | None = None,
    job_id: str | None = None,
) -> int:
    '''
    Sync-session variant for Celery classification work.

    The caller is responsible for committing the session.
    '''
    cleaned_ids = _clean_transaction_ids(transaction_ids)
    if not cleaned_ids:
        return 0

    conditions = [
        UnresolvedTransaction.transaction_id.in_(cleaned_ids),
        UnresolvedTransaction.is_resolved == False,
    ]
    if user_id:
        conditions.append(UnresolvedTransaction.user_id == user_id)
    if job_id:
        conditions.append(UnresolvedTransaction.job_id == str(job_id))

    now = datetime.now(timezone.utc)
    result = db_session.execute(
        update(UnresolvedTransaction)
        .where(*conditions)
        .values(
            is_resolved=True,
            resolved_at=now,
            resolved_by_method=method,
        )
    )
    count = result.rowcount

    logger.info('queue_items_resolved', count=count, method=method, user_id=user_id, job_id=job_id)
    return count


async def mark_unresolved(
    transaction_ids: List[str],
    db: AsyncSession,
    *,
    user_id: str | None = None,
    job_id: str | None = None,
) -> int:
    '''
    Restores transactions to unresolved state. Intended for undo flows.
    '''
    cleaned_ids = _clean_transaction_ids(transaction_ids)
    if not cleaned_ids:
        return 0

    conditions = [UnresolvedTransaction.transaction_id.in_(cleaned_ids)]
    if user_id:
        conditions.append(UnresolvedTransaction.user_id == user_id)
    if job_id:
        conditions.append(UnresolvedTransaction.job_id == str(job_id))

    result = await db.execute(
        update(UnresolvedTransaction)
        .where(*conditions)
        .values(
            is_resolved=False,
            resolved_at=None,
            resolved_by_method=None,
        )
    )
    return result.rowcount


def mark_unresolved_sync(
    transaction_ids: List[str],
    db_session,
    *,
    user_id: str | None = None,
    job_id: str | None = None,
) -> int:
    '''
    Sync-session variant for undo flows.

    The caller is responsible for committing the session.
    '''
    cleaned_ids = _clean_transaction_ids(transaction_ids)
    if not cleaned_ids:
        return 0

    conditions = [UnresolvedTransaction.transaction_id.in_(cleaned_ids)]
    if user_id:
        conditions.append(UnresolvedTransaction.user_id == user_id)
    if job_id:
        conditions.append(UnresolvedTransaction.job_id == str(job_id))

    result = db_session.execute(
        update(UnresolvedTransaction)
        .where(*conditions)
        .values(
            is_resolved=False,
            resolved_at=None,
            resolved_by_method=None,
        )
    )
    return result.rowcount


async def get_queue_count(user_id: str, db: AsyncSession) -> int:
    '''
    Returns the total active review queue count for a user.
    '''
    from sqlalchemy import func

    result = await db.execute(
        select(func.count(UnresolvedTransaction.id)).where(
            UnresolvedTransaction.user_id == user_id,
            UnresolvedTransaction.is_resolved == False,
        )
    )
    return result.scalar() or 0


async def update_client_account_cache(
    client_account_id: str,
    new_name: str,
    new_colour: str,
    db: AsyncSession,
) -> None:
    '''
    When a client account is renamed or recoloured, update cached queue display
    values so the review queue immediately reflects the latest client metadata.
    '''
    client_uuid = _coerce_uuid(client_account_id)
    if not client_uuid:
        return

    await db.execute(
        update(UnresolvedTransaction)
        .where(UnresolvedTransaction.client_account_id == client_uuid)
        .values(
            client_account_name=new_name,
            client_account_colour=new_colour,
        )
    )
