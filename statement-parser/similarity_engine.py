from typing import List, Dict, Optional, Tuple
from collections import defaultdict

# Minimum number of similar transactions to trigger a bulk prompt
BULK_PROMPT_MINIMUM = 3

# Transaction types where counterparty matching makes sense
MATCHABLE_TYPES = {
    'transfer_in',
    'transfer_out',
    'pos_withdrawal',
    'merchant_payment_received',
    'merchant_purchase',
    'betting_stake',
    'betting_return',
    'loan_received',
    'loan_repayment',
    'direct_debit',
}

# Transaction types that should NEVER be bulk-classified
# because they are system-generated and always deterministic
NON_BULK_TYPES = {
    'bank_charge',
    'airtime',
    'mobile_data',
    'electricity',
    'cable_tv',
    'interest_earned',
    'reversal',
    'self_transfer',
}


def build_similarity_key(transaction: Dict) -> Optional[str]:
    '''
    Builds a key that identifies a group of similar transactions.

    Two transactions are similar if and only if they share:
    - The same counterparty_name (case-insensitive, stripped)
    - The same direction (credit or debit)
    - The same transaction_type

    Returns None if the transaction cannot be grouped
    (no counterparty, or non-matchable type).
    '''
    counterparty = transaction.get('counterparty_name')
    direction = transaction.get('direction')
    transaction_type = transaction.get('transaction_type')

    # Cannot group without a counterparty
    if not counterparty or counterparty.strip() == '':
        return None

    # Cannot group unknown direction
    if direction not in ('credit', 'debit'):
        return None

    # Cannot group non-matchable or excluded types
    if transaction_type in NON_BULK_TYPES:
        return None

    if transaction_type not in MATCHABLE_TYPES and transaction_type is not None:
        # Unknown types can still be grouped if they have a counterparty
        pass

    # Build key: direction|counterparty_normalized|transaction_type
    counterparty_normalized = counterparty.strip().upper()
    return f'{direction}|{counterparty_normalized}|{transaction_type or "unknown"}'


def find_similar_transactions(
    transactions: List[Dict],
    trigger_transaction_id: str
) -> Dict:
    '''
    Given a transaction ID (the one the user just classified),
    finds all OTHER transactions in the list that are similar.

    Returns a result dict. If fewer than BULK_PROMPT_MINIMUM
    similar transactions exist, returns should_prompt=False.
    '''

    # Find the trigger transaction
    trigger = next(
        (t for t in transactions if t.get('transaction_id') == trigger_transaction_id),
        None
    )

    if not trigger:
        return {'should_prompt': False, 'reason': 'trigger_not_found'}

    similarity_key = build_similarity_key(trigger)

    if not similarity_key:
        return {
            'should_prompt': False,
            'reason': 'not_groupable',
            'detail': 'Transaction type or counterparty cannot be grouped'
        }

    # Find all transactions with the same similarity key
    # excluding the trigger transaction itself
    similar = [
        t for t in transactions
        if t.get('transaction_id') != trigger_transaction_id
        and build_similarity_key(t) == similarity_key
    ]

    if len(similar) < BULK_PROMPT_MINIMUM:
        return {
            'should_prompt': False,
            'reason': 'below_threshold',
            'similar_count': len(similar),
            'threshold': BULK_PROMPT_MINIMUM
        }

    # Categorize similar transactions by their current classification state
    unclassified = [t for t in similar if not t.get('accounting_category')
                    or t.get('accounting_category') == 'unresolved_needs_review']
    already_user_classified = [t for t in similar if t.get('user_classified') is True]
    auto_classified_high = [t for t in similar
                             if t.get('confidence') == 'high'
                             and not t.get('user_classified')]
    auto_classified_other = [t for t in similar
                              if t not in unclassified
                              and t not in already_user_classified
                              and t not in auto_classified_high]

    return {
        'should_prompt': True,
        'trigger_transaction_id': trigger_transaction_id,
        'trigger': {
            'transaction_id': trigger.get('transaction_id'),
            'date': (trigger.get('trans_date') or '')[:10],
            'description': trigger.get('description_raw', '')[:100],
            'counterparty': trigger.get('counterparty_name'),
            'direction': trigger.get('direction'),
            'transaction_type': trigger.get('transaction_type'),
            'debit': trigger.get('debit', 0),
            'credit': trigger.get('credit', 0),
        },
        'similarity_key': similarity_key,
        'counterparty_name': trigger.get('counterparty_name'),
        'direction': trigger.get('direction'),
        'transaction_type': trigger.get('transaction_type'),
        'similar_transactions': [
            {
                'transaction_id': t.get('transaction_id'),
                'date': (t.get('trans_date') or '')[:10],
                'description': t.get('description_raw', '')[:100],
                'debit': t.get('debit', 0),
                'credit': t.get('credit', 0),
                'current_category': t.get('accounting_category'),
                'current_category_display': t.get('category_display'),
                'user_classified': t.get('user_classified', False),
                'confidence': t.get('confidence', 'medium'),
                'classification_state': (
                    'user_classified' if t.get('user_classified')
                    else 'high_confidence' if t.get('confidence') == 'high'
                    else 'unclassified' if not t.get('accounting_category')
                    or t.get('accounting_category') == 'unresolved_needs_review'
                    else 'auto_classified'
                ),
                'selected_for_bulk': True,  # default all selected
            }
            for t in similar
        ],
        'counts': {
            'total_similar': len(similar),
            'unclassified': len(unclassified),
            'already_user_classified': len(already_user_classified),
            'auto_classified_high': len(auto_classified_high),
            'auto_classified_other': len(auto_classified_other),
        },
        'prompt_message': _build_prompt_message(
            trigger, similar, len(already_user_classified)
        ),
    }


def _build_prompt_message(trigger: Dict, similar: List[Dict], user_classified_count: int) -> str:
    counterparty = trigger.get('counterparty_name', 'this counterparty')
    direction_word = 'from' if trigger.get('direction') == 'credit' else 'to'
    count = len(similar)

    msg = f'Found {count} other transaction{"s" if count > 1 else ""} {direction_word} {counterparty}.'

    if user_classified_count > 0:
        msg += f' {user_classified_count} {"have" if user_classified_count > 1 else "has"} already been classified by you.'

    return msg


def apply_bulk_classification(
    transactions: List[Dict],
    transaction_ids: List[str],
    accounting_category: str,
    category_display: str,
    category_group: str,
    pnl_side: Optional[str],
    in_pnl: bool
) -> Tuple[List[Dict], Dict]:
    '''
    Applies a classification to a specific list of transaction IDs.
    Records the previous state for undo purposes.

    Returns: (updated_transactions, undo_snapshot)
    undo_snapshot: {transaction_id: {previous classification fields}}
    '''
    target_ids = set(transaction_ids)
    undo_snapshot = {}
    updated = []

    for t in transactions:
        txn_id = t.get('transaction_id')
        if txn_id in target_ids:
            # Save previous state for undo
            undo_snapshot[txn_id] = {
                'accounting_category': t.get('accounting_category'),
                'category_display': t.get('category_display'),
                'category_group': t.get('category_group'),
                'pnl_side': t.get('pnl_side'),
                'in_pnl': t.get('in_pnl'),
                'requires_user_review': t.get('requires_user_review'),
                'user_classified': t.get('user_classified', False),
                'classification_note': t.get('classification_note'),
            }
            # Apply new classification
            t = {
                **t,
                'accounting_category': accounting_category,
                'category_display': category_display,
                'category_group': category_group,
                'pnl_side': pnl_side,
                'in_pnl': in_pnl,
                'requires_user_review': False,
                'user_classified': True,
                'bulk_classified': True,
                'classification_note': f'Bulk classified by user as {category_display}',
            }
        updated.append(t)

    return updated, undo_snapshot


def apply_undo(transactions: List[Dict], undo_snapshot: Dict) -> List[Dict]:
    '''
    Reverses a bulk classification using the saved undo snapshot.
    Only restores transactions that are in the snapshot.
    '''
    snapshot_ids = set(undo_snapshot.keys())
    restored = []

    for t in transactions:
        txn_id = t.get('transaction_id')
        if txn_id in snapshot_ids:
            previous = undo_snapshot[txn_id]
            t = {**t, **previous}
        restored.append(t)

    return restored


def get_bulk_classification_preview(
    transactions: List[Dict],
    transaction_ids: List[str],
    new_category: str,
    new_category_display: str
) -> List[Dict]:
    '''
    Returns a preview of what will change without applying anything.
    Used to show the user exactly what the bulk operation will do.
    '''
    target_ids = set(transaction_ids)
    preview = []

    for t in transactions:
        if t.get('transaction_id') in target_ids:
            preview.append({
                'transaction_id': t.get('transaction_id'),
                'date': (t.get('trans_date') or '')[:10],
                'description': t.get('description_raw', '')[:100],
                'debit': t.get('debit', 0),
                'credit': t.get('credit', 0),
                'from_category': t.get('category_display') or 'Unclassified',
                'to_category': new_category_display,
                'was_user_classified': t.get('user_classified', False),
                'was_high_confidence': t.get('confidence') == 'high',
            })

    return sorted(preview, key=lambda x: x['date'])
