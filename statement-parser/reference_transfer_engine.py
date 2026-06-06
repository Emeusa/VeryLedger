from typing import List, Dict, Optional, Tuple
from datetime import datetime, date
from collections import defaultdict
import re

# How old a reference can be before we flag it as stale
STALENESS_MONTHS = 12

# Minimum coverage rate to offer this feature to the user
MINIMUM_COVERAGE_PCT = 20.0

# Only transfer classifications from these sources
# Never transfer unresolved or low-confidence classifications
TRANSFERABLE_SOURCES = {
    'user_classified',       # user manually confirmed
    'bulk_classified',       # user bulk-confirmed
    'pre_classified',        # was itself transferred from a reference
}

# Never overwrite these — parser handles them deterministically
NON_OVERWRITABLE_CATEGORIES = {
    'expense_telecoms_airtime',
    'expense_telecoms_data',
    'expense_utilities_electricity',
    'expense_utilities_cable',
    'expense_bank_charges',
    'income_interest',
    'income_gambling_return',
    'expense_gambling_stake',
}

USER_TRANSFERABLE_NON_OVERWRITABLE_CATEGORIES = {
    'income_gambling_return',
    'expense_gambling_stake',
}

REVIEW_CATEGORIES = {
    'unresolved_needs_review',
    'review_transfer_in',
    'review_transfer_out',
}


def extract_classification_mappings(reference_transactions: List[Dict]) -> Dict:
    '''
    Extracts all usable classification mappings from a reference statement.

    A mapping is usable when:
    - The transaction has a counterparty_name
    - The classification is user-confirmed OR high-confidence non-system
    - The category is not in NON_OVERWRITABLE_CATEGORIES
    - The direction is known (credit or debit)

    Returns a dict keyed by similarity_key → classification data.
    The similarity key is direction|COUNTERPARTY_UPPER|transaction_type
    (same format as similarity_engine.py)
    '''
    mappings = {}

    for t in reference_transactions:
        counterparty = t.get('counterparty_name')
        direction = t.get('direction')
        transaction_type = t.get('transaction_type')
        category = t.get('accounting_category')
        user_classified = t.get('user_classified', False)
        bulk_classified = t.get('bulk_classified', False)
        pre_classified = t.get('pre_classified_from_reference', False)
        confidence = t.get('confidence', 'medium')
        user_confirmed = user_classified or bulk_classified or pre_classified

        # Must have known direction
        if direction not in ('credit', 'debit'):
            continue

        # Must have a final report category, not another review category.
        if not category or category in REVIEW_CATEGORIES:
            continue

        # Must already be resolved in the reference statement.
        if t.get('requires_user_review'):
            continue

        # Most deterministic categories are not transferable. Gambling is only
        # transferable after explicit user/reference confirmation.
        if category in NON_OVERWRITABLE_CATEGORIES:
            if category not in USER_TRANSFERABLE_NON_OVERWRITABLE_CATEGORIES or not user_confirmed:
                continue

        # Determine if this classification is transferable
        is_transferable = (
            user_confirmed
            or confidence == 'high'
        )
        if not is_transferable:
            continue

        category_display = t.get('category_display') or category
        category_subgroup = t.get('category_subgroup') or category_display

        mapping = {
            'counterparty_name': str(counterparty or '').strip(),
            'direction': direction,
            'transaction_type': transaction_type,
            'accounting_category': category,
            'category_display': category_display,
            'category_group': t.get('category_group', ''),
            'category_subgroup': category_subgroup,
            'pnl_side': t.get('pnl_side'),
            'in_pnl': t.get('in_pnl', False),
            'source_confidence': confidence,
            'was_user_classified': user_classified or bulk_classified,
            'was_pre_classified': pre_classified,
            'is_user_confirmed_mapping': user_confirmed,
        }

        similarity_key = _build_similarity_key(t)
        if similarity_key:
            _store_mapping(mappings, similarity_key, mapping, 'counterparty')

        # Exact fingerprints are intentionally restricted to user-confirmed,
        # bulk-confirmed, or previously transferred reference rows.
        exact_key = _build_exact_fingerprint(t)
        if user_confirmed and exact_key:
            _store_mapping(mappings, exact_key, mapping, 'exact')

    return mappings


def _classification_score(t: Dict) -> int:
    '''Higher score = more trustworthy classification.'''
    if t.get('user_classified') or t.get('bulk_classified') or t.get('was_user_classified'):
        return 3
    if t.get('pre_classified_from_reference') or t.get('was_pre_classified'):
        return 2
    if t.get('confidence') == 'high':
        return 2
    if t.get('source_confidence') == 'high':
        return 2
    if t.get('confidence') == 'medium':
        return 1
    if t.get('source_confidence') == 'medium':
        return 1
    return 0


def _store_mapping(mappings: Dict, key: str, mapping: Dict, match_type: str) -> None:
    candidate = {
        **mapping,
        'mapping_key': key,
        'match_type': match_type,
    }
    existing = mappings.get(key)

    if existing and _classification_score(candidate) <= _classification_score(existing):
        return

    mappings[key] = candidate


def _normalize_text(value: object) -> str:
    return re.sub(r'[^a-z0-9]+', ' ', str(value or '').lower()).strip()


def _amount_for_fingerprint(transaction: Dict) -> Optional[str]:
    direction = transaction.get('direction')
    amount = transaction.get('credit') if direction == 'credit' else transaction.get('debit')
    try:
        return f'{float(amount or 0):.2f}'
    except (TypeError, ValueError):
        return None


def _build_similarity_key(transaction: Dict) -> Optional[str]:
    counterparty = transaction.get('counterparty_name')
    direction = transaction.get('direction')
    if not counterparty or not str(counterparty).strip():
        return None
    if direction not in ('credit', 'debit'):
        return None

    transaction_type = transaction.get('transaction_type')
    return f'{direction}|{str(counterparty).strip().upper()}|{transaction_type or "unknown"}'


def _build_exact_fingerprint(transaction: Dict) -> Optional[str]:
    direction = transaction.get('direction')
    if direction not in ('credit', 'debit'):
        return None

    date_value = str(transaction.get('trans_date') or '')[:10]
    description = _normalize_text(transaction.get('description_raw'))
    amount = _amount_for_fingerprint(transaction)
    if not date_value or not description or amount is None:
        return None

    transaction_type = transaction.get('transaction_type') or 'unknown'
    return f'exact|{date_value}|{direction}|{amount}|{transaction_type}|{description}'


def _is_final_mapping(mapping: Optional[Dict]) -> bool:
    if not mapping:
        return False
    category = mapping.get('accounting_category')
    if not category or category in REVIEW_CATEGORIES:
        return False
    if category in NON_OVERWRITABLE_CATEGORIES:
        return (
            category in USER_TRANSFERABLE_NON_OVERWRITABLE_CATEGORIES
            and bool(mapping.get('is_user_confirmed_mapping'))
        )
    return True


def find_reference_mapping(transaction: Dict, mappings: Dict) -> Optional[Dict]:
    similarity_key = _build_similarity_key(transaction)
    if similarity_key:
        mapping = mappings.get(similarity_key)
        if _is_final_mapping(mapping):
            return mapping

    exact_key = _build_exact_fingerprint(transaction)
    if exact_key:
        mapping = mappings.get(exact_key)
        if _is_final_mapping(mapping):
            return mapping

    return None


def compute_coverage_preview(
    new_transactions: List[Dict],
    mappings: Dict
) -> Dict:
    '''
    Computes what WOULD happen if the mappings were applied to the
    new statement. Returns a detailed preview without changing anything.

    Used to show the user the coverage stats and what will be classified
    BEFORE they give permission.
    '''
    total = len(new_transactions)
    will_classify = []
    will_skip_deterministic = []
    will_skip_already_classified = []
    will_skip_no_match = []
    will_skip_high_confidence = []

    # Group by counterparty for the preview summary
    counterparty_preview = defaultdict(lambda: {
        'count': 0,
        'category_display': '',
        'direction': '',
        'sample_description': '',
    })

    for t in new_transactions:
        direction = t.get('direction')
        current_category = t.get('accounting_category')
        current_confidence = t.get('confidence', 'medium')

        # Already user-classified — never overwrite
        if t.get('user_classified') or t.get('bulk_classified'):
            will_skip_already_classified.append(t.get('transaction_id'))
            continue

        # High-confidence system classification — never overwrite
        if (current_confidence == 'high'
                and current_category in NON_OVERWRITABLE_CATEGORIES):
            will_skip_deterministic.append(t.get('transaction_id'))
            continue

        # No counterparty — cannot match
        mapping = find_reference_mapping(t, mappings)

        if not _is_final_mapping(mapping):
            if (current_confidence == 'high'
                    and current_category != 'unresolved_needs_review'):
                will_skip_high_confidence.append(t.get('transaction_id'))
                continue
            will_skip_no_match.append(t.get('transaction_id'))
            continue

        # This transaction will be classified
        will_classify.append({
            'transaction_id': t.get('transaction_id'),
            'date': (t.get('trans_date') or '')[:10],
            'description': t.get('description_raw', '')[:100],
            'debit': t.get('debit', 0),
            'credit': t.get('credit', 0),
            'current_category': current_category,
            'new_category': mapping['accounting_category'],
            'new_category_display': mapping['category_display'],
            'counterparty': (
                t.get('counterparty_name')
                or mapping.get('counterparty_name')
                or 'Exact transaction match'
            ),
            'direction': direction,
            'mapping_was_user_classified': mapping['was_user_classified'],
        })

        counterparty_label = (
            t.get('counterparty_name')
            or mapping.get('counterparty_name')
            or 'Exact transaction match'
        )
        cp_key = f'{direction}|{str(counterparty_label).strip().upper()}'
        counterparty_preview[cp_key]['count'] += 1
        counterparty_preview[cp_key]['category_display'] = mapping['category_display']
        counterparty_preview[cp_key]['direction'] = direction
        counterparty_preview[cp_key]['counterparty_name'] = counterparty_label
        if not counterparty_preview[cp_key]['sample_description']:
            counterparty_preview[cp_key]['sample_description'] = (
                t.get('description_raw', '')[:80]
            )

    coverage_pct = round(len(will_classify) / total * 100, 1) if total > 0 else 0
    meets_threshold = coverage_pct >= MINIMUM_COVERAGE_PCT

    return {
        'total_transactions': total,
        'will_classify_count': len(will_classify),
        'will_skip_already_classified': len(will_skip_already_classified),
        'will_skip_deterministic': len(will_skip_deterministic),
        'will_skip_high_confidence': len(will_skip_high_confidence),
        'will_skip_no_match': len(will_skip_no_match),
        'coverage_pct': coverage_pct,
        'meets_threshold': meets_threshold,
        'transactions_to_classify': will_classify,
        'counterparty_summary': sorted(
            counterparty_preview.values(),
            key=lambda x: -x['count']
        ),
    }


def apply_reference_classifications(
    new_transactions: List[Dict],
    mappings: Dict,
    selected_transaction_ids: List[str],
    reference_job_id: str,
    reference_period_start: str,
    reference_period_end: str,
) -> Tuple[List[Dict], Dict]:
    '''
    Applies the approved reference classifications to only the
    selected transaction IDs. Records before-state for audit.

    Returns: (updated_transactions, audit_record)
    '''
    target_ids = set(selected_transaction_ids)
    audit = {}
    updated = []

    for t in new_transactions:
        txn_id = t.get('transaction_id')

        if txn_id not in target_ids:
            updated.append(t)
            continue

        if t.get('user_classified') or t.get('bulk_classified'):
            updated.append(t)
            continue

        if t.get('accounting_category') in NON_OVERWRITABLE_CATEGORIES:
            updated.append(t)
            continue

        mapping = find_reference_mapping(t, mappings)

        if not _is_final_mapping(mapping):
            updated.append(t)
            continue

        # Record before state
        audit[txn_id] = {
            'previous_category': t.get('accounting_category'),
            'previous_display': t.get('category_display'),
            'new_category': mapping['accounting_category'],
            'new_display': mapping['category_display'],
        }

        # Apply the reference classification
        t = {
            **t,
            'accounting_category': mapping['accounting_category'],
            'category_display': mapping['category_display'],
            'category_group': mapping['category_group'],
            'category_subgroup': mapping['category_subgroup'],
            'pnl_side': mapping['pnl_side'],
            'in_pnl': mapping['in_pnl'],
            'requires_user_review': False,
            'confidence': 'medium',
            'user_classified': False,
            'bulk_classified': False,
            'pre_classified_from_reference': True,
            'review_status': 'pre_classified',
            'evidence_status': 'pre_classified',
            'classification_source': 'reference_transfer',
            'classification_confidence': 'pre_classified',
            'reference_job_id': reference_job_id,
            'reference_period': f'{reference_period_start} to {reference_period_end}',
            'classification_note': (
                f'Pre-classified from statement '
                f'{reference_period_start} to {reference_period_end}'
            ),
        }

        updated.append(t)

    return updated, audit


def check_staleness(reference_period_end: str) -> Dict:
    '''
    Checks if the reference statement is older than STALENESS_MONTHS.
    Returns staleness info to show to the user.
    '''
    try:
        end_date = datetime.fromisoformat(reference_period_end).date()
    except Exception:
        try:
            end_date = date.fromisoformat(reference_period_end)
        except Exception:
            return {'is_stale': False, 'months_old': 0}

    today = date.today()
    months_old = (
        (today.year - end_date.year) * 12
        + (today.month - end_date.month)
    )

    return {
        'is_stale': months_old >= STALENESS_MONTHS,
        'months_old': months_old,
        'staleness_message': (
            f'This reference statement is {months_old} months old. '
            f'Spending patterns may have changed.'
        ) if months_old >= STALENESS_MONTHS else None,
    }
