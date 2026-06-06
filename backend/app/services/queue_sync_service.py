from typing import Dict, List, Optional
from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from app.models.statement import ClientAccount, UnresolvedTransaction

logger = structlog.get_logger()

LARGE_AMOUNT_THRESHOLD = 50_000.0


async def populate_from_report(
    user_id: str,
    job_id: str,
    transactions: List[Dict],
    client_account_id: Optional[str],
    db: AsyncSession,
) -> int:
    '''
    Called after a statement is processed.
    Writes UnresolvedTransaction records for every transaction
    where requires_user_review is True.

    Also clears any existing records for this job first
    (in case of re-processing).

    Returns the count of unresolved transactions written.
    '''
    # Clear existing records for this job
    await db.execute(
        delete(UnresolvedTransaction).where(
            UnresolvedTransaction.job_id == job_id
        )
    )

    # Get client account info for caching
    client_name = None
    client_colour = '#64748b'
    if client_account_id:
        ca_result = await db.execute(
            select(ClientAccount).where(
                ClientAccount.id == client_account_id
            )
        )
        ca = ca_result.scalar_one_or_none()
        if ca:
            client_name = ca.name
            client_colour = ca.colour

    # Write new records
    records = []
    for t in transactions:
        if not t.get('requires_user_review'):
            continue

        debit = float(t.get('debit', 0) or 0)
        credit = float(t.get('credit', 0) or 0)
        amount = max(debit, credit)

        record = UnresolvedTransaction(
            user_id=user_id,
            job_id=job_id,
            client_account_id=client_account_id,
            client_account_name=client_name,
            client_account_colour=client_colour,
            transaction_id=t.get('transaction_id', ''),
            trans_date=(t.get('trans_date') or '')[:10],
            description_raw=t.get('description_raw', '')[:500],
            counterparty_name=t.get('counterparty_name'),
            counterparty_bank=t.get('counterparty_bank'),
            direction=t.get('direction', 'unknown'),
            debit=debit,
            credit=credit,
            amount=amount,
            transaction_type=t.get('transaction_type'),
            current_category=t.get('accounting_category'),
            classification_note=t.get('classification_note'),
            confidence=t.get('confidence', 'medium'),
            is_large_amount=amount >= LARGE_AMOUNT_THRESHOLD,
            is_resolved=False,
        )
        records.append(record)

    if records:
        db.add_all(records)

    logger.info(
        'queue_populated',
        job_id=job_id,
        count=len(records),
        user_id=user_id,
    )
    return len(records)


async def mark_resolved(
    transaction_ids: List[str],
    method: str,
    db: AsyncSession,
) -> int:
    '''
    Marks specific transactions as resolved in the queue.
    Called whenever any classification is applied.

    method: 'manual' | 'bulk' | 'reference_transfer'

    Returns count of records updated.
    '''
    if not transaction_ids:
        return 0

    now = datetime.now(timezone.utc)
    result = await db.execute(
        update(UnresolvedTransaction)
        .where(
            UnresolvedTransaction.transaction_id.in_(transaction_ids),
            UnresolvedTransaction.is_resolved == False,
        )
        .values(
            is_resolved=True,
            resolved_at=now,
            resolved_by_method=method,
        )
    )
    count = result.rowcount

    logger.info('queue_items_resolved', count=count, method=method)
    return count


def mark_resolved_sync(
    transaction_ids: List[str],
    method: str,
    db_session,
) -> int:
    '''
    Sync-session variant for Celery tasks.

    The caller is responsible for committing the session.
    '''
    if not transaction_ids:
        return 0

    now = datetime.now(timezone.utc)
    result = db_session.execute(
        update(UnresolvedTransaction)
        .where(
            UnresolvedTransaction.transaction_id.in_(transaction_ids),
            UnresolvedTransaction.is_resolved == False,
        )
        .values(
            is_resolved=True,
            resolved_at=now,
            resolved_by_method=method,
        )
    )
    count = result.rowcount

    logger.info('queue_items_resolved', count=count, method=method)
    return count


async def mark_unresolved(
    transaction_ids: List[str],
    db: AsyncSession,
) -> int:
    '''
    Restores transactions to unresolved state.
    Called when a classification is undone.
    '''
    if not transaction_ids:
        return 0

    result = await db.execute(
        update(UnresolvedTransaction)
        .where(
            UnresolvedTransaction.transaction_id.in_(transaction_ids)
        )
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
) -> int:
    '''
    Sync-session variant for undo flows.

    The caller is responsible for committing the session.
    '''
    if not transaction_ids:
        return 0

    result = db_session.execute(
        update(UnresolvedTransaction)
        .where(
            UnresolvedTransaction.transaction_id.in_(transaction_ids)
        )
        .values(
            is_resolved=False,
            resolved_at=None,
            resolved_by_method=None,
        )
    )
    return result.rowcount


async def get_queue_count(user_id: str, db: AsyncSession) -> int:
    '''
    Returns the total unresolved count for a user.
    Used for the sidebar badge.
    Fast - single indexed query.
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
    When a client account is renamed or recoloured, update
    the cached values in UnresolvedTransaction rows.
    This keeps queue display consistent.
    '''
    await db.execute(
        update(UnresolvedTransaction)
        .where(
            UnresolvedTransaction.client_account_id == client_account_id
        )
        .values(
            client_account_name=new_name,
            client_account_colour=new_colour,
        )
    )
