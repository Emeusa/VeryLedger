import logging


logger = logging.getLogger(__name__)


CATEGORIES = {

    # INCOME
    'income_business_revenue': {
        'display': 'Business Revenue',
        'group': 'Income',
        'subgroup': 'Business',
        'in_pnl': True,
        'pnl_side': 'income'
    },
    'income_salary': {
        'display': 'Salary / Regular Income',
        'group': 'Income',
        'subgroup': 'Employment',
        'in_pnl': True,
        'pnl_side': 'income'
    },
    'income_interest': {
        'display': 'Interest Earned',
        'group': 'Income',
        'subgroup': 'Financial',
        'in_pnl': True,
        'pnl_side': 'income'
    },
    'income_transfer_in': {
        'display': 'Transfer Received',
        'group': 'Income',
        'subgroup': 'Transfers',
        'in_pnl': True,
        'pnl_side': 'income',
        'note': 'Only used for reviewed or known business transfer receipts'
    },
    'income_gambling_return': {
        'display': 'Gambling Returns',
        'group': 'Income',
        'subgroup': 'Gambling',
        'in_pnl': False,
        'pnl_side': 'income',
        'note': 'Used only for net gambling calculation - not shown in operating receipts'
    },
    'income_loan_received': {
        'display': 'Loan Received',
        'group': 'Liability',
        'subgroup': 'Borrowing',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Liability inflow - not operating income'
    },
    'income_savings_withdrawal': {
        'display': 'Savings Withdrawal',
        'group': 'Internal Movement',
        'subgroup': 'Savings',
        'in_pnl': False,
        'pnl_side': None
    },
    'income_reversal': {
        'display': 'Transaction Reversal',
        'group': 'Adjustments',
        'subgroup': 'Reversals',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Reversal of a previous transaction - netted separately'
    },
    'income_community_collection': {
        'display': 'Community Collection (Held)',
        'group': 'Liability',
        'subgroup': 'Community Funds',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Funds held on behalf of group - not personal income'
    },
    'financing_owner_contribution': {
        'display': 'Owner Contribution',
        'group': 'Financing',
        'subgroup': 'Owner Equity',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Owner funding - financing movement, not operating income'
    },

    # EXPENSES
    'expense_telecoms_airtime': {
        'display': 'Airtime',
        'group': 'Expenses',
        'subgroup': 'Telecoms',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_telecoms_data': {
        'display': 'Mobile Data',
        'group': 'Expenses',
        'subgroup': 'Telecoms',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_utilities_electricity': {
        'display': 'Electricity',
        'group': 'Expenses',
        'subgroup': 'Utilities',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_utilities_cable': {
        'display': 'Cable TV',
        'group': 'Expenses',
        'subgroup': 'Utilities',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_bank_charges': {
        'display': 'Bank Charges',
        'group': 'Expenses',
        'subgroup': 'Financial Costs',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_bank_fees': {
        'display': 'Bank Fees',
        'group': 'Expenses',
        'subgroup': 'Bank Fees',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_tax_stamp_duty': {
        'display': 'Stamp Duty',
        'group': 'Expenses',
        'subgroup': 'Taxes and Levies',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_tax_emtl': {
        'display': 'Electronic Money Transfer Levy',
        'group': 'Expenses',
        'subgroup': 'Taxes and Levies',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_tax_vat': {
        'display': 'VAT on Bank Charges',
        'group': 'Expenses',
        'subgroup': 'Taxes and Levies',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_tax_wht': {
        'display': 'Withholding Tax on Interest',
        'group': 'Expenses',
        'subgroup': 'Taxes and Levies',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_card_fees': {
        'display': 'Card Fees',
        'group': 'Expenses',
        'subgroup': 'Card Fees',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_sms_fees': {
        'display': 'SMS Alert Fees',
        'group': 'Expenses',
        'subgroup': 'Bank Fees',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_transfer_out': {
        'display': 'Transfer Sent',
        'group': 'Expenses',
        'subgroup': 'Transfers',
        'in_pnl': True,
        'pnl_side': 'expense',
        'note': 'Only used for reviewed or known business transfer payments'
    },
    'expense_shopping': {
        'display': 'Shopping / E-commerce',
        'group': 'Expenses',
        'subgroup': 'Shopping',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_fuel': {
        'display': 'Fuel',
        'group': 'Expenses',
        'subgroup': 'Transport',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_accommodation': {
        'display': 'Accommodation',
        'group': 'Expenses',
        'subgroup': 'Travel',
        'in_pnl': True,
        'pnl_side': 'expense'
    },
    'expense_gambling_stake': {
        'display': 'Gambling Stakes',
        'group': 'Expenses',
        'subgroup': 'Gambling',
        'in_pnl': False,
        'pnl_side': 'expense',
        'note': 'Used only for net gambling calculation - not shown in operating payments'
    },
    'expense_loan_repayment': {
        'display': 'Loan Repayment',
        'group': 'Liability',
        'subgroup': 'Debt Repayment',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Liability outflow - not an operating expense'
    },
    'financing_owner_drawing': {
        'display': 'Owner Drawing',
        'group': 'Financing',
        'subgroup': 'Owner Equity',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Owner withdrawal - financing movement, not operating expense'
    },
    'expense_savings_deposit': {
        'display': 'Savings Deposit',
        'group': 'Internal Movement',
        'subgroup': 'Savings',
        'in_pnl': False,
        'pnl_side': None
    },
    'expense_direct_debit': {
        'display': 'Direct Debit / Subscription',
        'group': 'Expenses',
        'subgroup': 'Subscriptions',
        'in_pnl': True,
        'pnl_side': 'expense'
    },

    # EXCLUDED FROM OPERATING ANALYSIS
    'excluded_self_transfer': {
        'display': 'Internal Transfer (Own Account)',
        'group': 'Excluded',
        'subgroup': 'Internal',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Movement between own accounts - excluded from operating analysis'
    },
    'excluded_cash_withdrawal': {
        'display': 'POS Cash Withdrawal',
        'group': 'Excluded',
        'subgroup': 'Cash',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Cash conversion - destination unknown'
    },

    # REVIEW / UNRESOLVED
    'review_transfer_in': {
        'display': 'Transfer Received - Review Required',
        'group': 'Unresolved',
        'subgroup': 'Transfers',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Generic inbound transfer needs evidence before operating classification'
    },
    'review_transfer_out': {
        'display': 'Transfer Sent - Review Required',
        'group': 'Unresolved',
        'subgroup': 'Transfers',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Generic outbound transfer needs evidence before operating classification'
    },
    'unresolved_needs_review': {
        'display': 'Needs Your Review',
        'group': 'Unresolved',
        'subgroup': 'Review Required',
        'in_pnl': False,
        'pnl_side': None,
        'note': 'Cannot be auto-classified - user must confirm'
    }
}

# Threshold above which unclassified transfers always require user confirmation
LARGE_TRANSFER_THRESHOLD = 20000.00

# Transaction types that must never appear in operating receipts/payments under any circumstance
ALWAYS_EXCLUDED = [
    'self_transfer',
    'pos_withdrawal',
    'loan_received',
    'loan_repayment',
    'savings_deposit',
    'savings_withdrawal',
    'interest_earned',
    'reversal',
    'community_collection'
]

TYPE_TO_CATEGORY = {

    # Income side
    'merchant_payment_received': 'income_business_revenue',
    'transfer_in':               'income_transfer_in',
    'interest':                  'income_interest',
    'interest_earned':           'income_interest',
    'betting_return':            'income_gambling_return',
    'loan_disbursement':         'income_loan_received',
    'loan_received':             'income_loan_received',
    'savings_withdrawal':        'income_savings_withdrawal',
    'transfer_reversal':         'income_reversal',
    'reversal':                  'income_reversal',

    # Expense side
    'airtime':                   'expense_telecoms_airtime',
    'mobile_data':               'expense_telecoms_data',
    'electricity':               'expense_utilities_electricity',
    'cable_tv':                  'expense_utilities_cable',
    'bank_charge':               'expense_bank_charges',
    'transfer_out':              'expense_transfer_out',
    'merchant_purchase':         'expense_shopping',
    'card_transaction':          'expense_shopping',
    'fuel':                      'expense_fuel',
    'betting_stake':             'expense_gambling_stake',
    'loan_repayment':            'expense_loan_repayment',
    'savings_deposit':           'expense_savings_deposit',
    'direct_debit':              'expense_direct_debit',

    # Excluded - never in operating receipts/payments
    'self_transfer':             'excluded_self_transfer',
    'pos_withdrawal':            'excluded_cash_withdrawal',

    # Unresolved - requires user input
    'unclassified':              'unresolved_needs_review',
}

# Special flags that override the normal type mapping.
# If a transaction has one of these flags, the category is overridden.
FLAG_OVERRIDES = {
    'possible_community_collection': 'income_community_collection',
}

BANK_CHARGE_TYPE_TO_CATEGORY = {
    'stamp_duty': 'expense_tax_stamp_duty',
    'electronic_money_transfer_levy': 'expense_tax_emtl',
    'vat': 'expense_tax_vat',
    'commission_vat': 'expense_tax_vat',
    'withholding_tax': 'expense_tax_wht',
    'card_maintenance_fee': 'expense_card_fees',
    'sms_alert_fee': 'expense_sms_fees',
    'debit_session_charge': 'expense_bank_fees',
}


def classify_transaction(transaction: dict) -> dict:
    '''
    Takes a fully parsed transaction dictionary (output of narration_parser)
    and assigns an accounting category.

    Returns the transaction with these fields added:
    - accounting_category:  key from CATEGORIES dict
    - category_display:     human readable name
    - category_group:       top level group
    - category_subgroup:    subgroup
    - in_pnl:               bool for backward compatibility
    - pnl_side:             'income', 'expense', or None
    - classification_note:  explanation string or None
    - requires_user_review: bool
    '''
    result = dict(transaction or {})

    try:
        transaction_type = result.get('transaction_type')
        flags = result.get('flags') or []
        if isinstance(flags, str):
            flags = [flags]
        flag_set = set(flags)
        try:
            materiality_threshold = float(result.get('materiality_threshold') or LARGE_TRANSFER_THRESHOLD)
        except (TypeError, ValueError):
            materiality_threshold = LARGE_TRANSFER_THRESHOLD
        strict_transfer_review = result.get('strict_transfer_review')
        if strict_transfer_review is None:
            strict_transfer_review = True

        def amount(field):
            try:
                return float(result.get(field) or 0.0)
            except (TypeError, ValueError):
                return 0.0

        def apply_category(
            accounting_category,
            requires_user_review=False,
            classification_note=None,
            classification_source='auto_rule',
            classification_confidence='medium',
            review_reason=None,
            review_status=None,
        ):
            category = CATEGORIES[accounting_category]
            result['accounting_category'] = accounting_category
            result['category_display'] = category['display']
            result['category_group'] = category['group']
            result['category_subgroup'] = category['subgroup']
            result['in_pnl'] = category['in_pnl']
            result['pnl_side'] = category['pnl_side']
            result['enters_operating_cash_flow'] = bool(category['in_pnl'])
            result['classification_note'] = (
                classification_note
                if classification_note is not None
                else category.get('note')
            )
            result['requires_user_review'] = bool(requires_user_review)
            result['classification_source'] = classification_source
            result['classification_confidence'] = classification_confidence
            result['review_reason'] = review_reason if requires_user_review else None
            result['review_status'] = review_status or (
                'pending' if requires_user_review else 'not_required'
            )
            result['reviewed_category'] = result.get('reviewed_category')
            result['reviewed_by'] = result.get('reviewed_by')
            result['reviewed_at'] = result.get('reviewed_at')
            result['review_note'] = result.get('review_note')
            existing_evidence = result.get('evidence_status')
            if result['review_status'] == 'reviewed':
                result['evidence_status'] = (
                    existing_evidence
                    if existing_evidence and existing_evidence != 'missing'
                    else 'reviewed'
                )
            else:
                result['evidence_status'] = existing_evidence or 'missing'
            result['supporting_document_refs'] = result.get('supporting_document_refs') or []
            audit_trail = list(result.get('audit_trail') or [])
            audit_trail.append({
                'at': None,
                'source': classification_source,
                'category': accounting_category,
                'confidence': classification_confidence,
                'requires_review': bool(requires_user_review),
                'reason': review_reason,
            })
            result['audit_trail'] = audit_trail
            result['source_confidence'] = result.get('source_confidence') or result.get('confidence')
            result.pop('materiality_threshold', None)
            result.pop('strict_transfer_review', None)
            result.pop('known_counterparty_type', None)
            return result

        if result.get('is_self_transfer') is True or transaction_type == 'self_transfer':
            return apply_category(
                'excluded_self_transfer',
                requires_user_review=False,
                classification_note='Internal transfer between own accounts - excluded from analysis',
                classification_source='rule:self_transfer',
                classification_confidence='high',
            )

        if result.get('is_reversal') is True or transaction_type in ('reversal', 'transfer_reversal'):
            return apply_category(
                'income_reversal',
                requires_user_review=False,
                classification_note='Reversal of a previous transaction - excluded from operating receipts/payments',
                classification_source='rule:reversal',
                classification_confidence='high',
            )

        if transaction_type == 'pos_withdrawal':
            return apply_category(
                'excluded_cash_withdrawal',
                requires_user_review=False,
                classification_note='POS cash withdrawal - cash destination unknown, excluded from operating analysis',
                classification_source='rule:pos_withdrawal',
                classification_confidence='high',
            )

        reviewed_category = result.get('reviewed_category')
        if reviewed_category in CATEGORIES:
            return apply_category(
                reviewed_category,
                requires_user_review=False,
                classification_note=result.get('review_note') or 'User-reviewed classification applied',
                classification_source='user_review',
                classification_confidence='reviewed',
                review_status='reviewed',
            )

        for flag in flags:
            if flag in FLAG_OVERRIDES:
                return apply_category(
                    FLAG_OVERRIDES[flag],
                    requires_user_review=True,
                    classification_note='Flagged as possible community collection - please confirm if you are holding these funds on behalf of others',
                    classification_source=f'flag:{flag}',
                    classification_confidence='medium',
                    review_reason='possible_community_collection',
                )

        if transaction_type == 'bank_charge':
            charge_type = result.get('charge_type')
            category_key = BANK_CHARGE_TYPE_TO_CATEGORY.get(charge_type, 'expense_bank_charges')
            confidence = 'high' if charge_type in BANK_CHARGE_TYPE_TO_CATEGORY else 'medium'
            return apply_category(
                category_key,
                requires_user_review=False,
                classification_note=CATEGORIES[category_key].get('note'),
                classification_source=f'charge_type:{charge_type or "unknown"}',
                classification_confidence=confidence,
            )

        if transaction_type == 'savings_transfer':
            credit = amount('credit')
            debit = amount('debit')
            if credit > 0:
                return apply_category(
                    'income_savings_withdrawal',
                    requires_user_review=False,
                    classification_note=CATEGORIES['income_savings_withdrawal'].get('note'),
                    classification_source='rule:savings_transfer_credit',
                    classification_confidence='high',
                )
            if debit > 0:
                return apply_category(
                    'expense_savings_deposit',
                    requires_user_review=False,
                    classification_note=CATEGORIES['expense_savings_deposit'].get('note'),
                    classification_source='rule:savings_transfer_debit',
                    classification_confidence='high',
                )
            return apply_category(
                'unresolved_needs_review',
                requires_user_review=True,
                classification_note='Savings transfer has no credit or debit amount - please review',
                classification_source='rule:savings_transfer',
                classification_confidence='low',
                review_reason='missing_savings_amount',
            )

        if transaction_type == 'transfer_in':
            credit = amount('credit')
            known_type = result.get('known_counterparty_type')
            if (
                known_type == 'customer'
                or result.get('is_known_customer') is True
                or 'registry_known_customer' in flag_set
            ):
                return apply_category(
                    'income_transfer_in',
                    requires_user_review=False,
                    classification_note='Known customer transfer receipt',
                    classification_source='registry:known_customer',
                    classification_confidence='high',
                )
            if known_type == 'lender' or 'registry_known_lender' in flag_set:
                return apply_category(
                    'income_loan_received',
                    requires_user_review=False,
                    classification_note='Known lender transfer received',
                    classification_source='registry:known_lender',
                    classification_confidence='high',
                )
            if known_type == 'savings_wallet' or 'registry_known_savings_wallet' in flag_set:
                return apply_category(
                    'income_savings_withdrawal',
                    requires_user_review=False,
                    classification_note='Known savings wallet withdrawal',
                    classification_source='registry:known_savings_wallet',
                    classification_confidence='high',
                )
            if not strict_transfer_review:
                return apply_category(
                    'income_transfer_in',
                    requires_user_review=False,
                    classification_note='Generic inbound transfer classified by non-strict accounting policy',
                    classification_source='policy:non_strict_transfer_review',
                    classification_confidence='medium',
                )
            if credit >= materiality_threshold:
                note = f'Large inbound transfer of ₦{credit:,.2f} - please confirm: business receipt, loan, owner contribution, or personal transfer'
                reason = 'large_generic_transfer_in'
            else:
                note = 'Generic inbound transfer needs supporting evidence before it enters operating receipts'
                reason = 'generic_transfer_in_without_business_evidence'
            return apply_category(
                'review_transfer_in',
                requires_user_review=True,
                classification_note=note,
                classification_source='policy:strict_transfer_review',
                classification_confidence='low',
                review_reason=reason,
            )

        if transaction_type == 'transfer_out':
            debit = amount('debit')
            known_type = result.get('known_counterparty_type')
            if (
                known_type == 'vendor'
                or result.get('is_known_vendor') is True
                or 'registry_known_vendor' in flag_set
            ):
                return apply_category(
                    'expense_transfer_out',
                    requires_user_review=False,
                    classification_note='Known vendor transfer payment',
                    classification_source='registry:known_vendor',
                    classification_confidence='high',
                )
            if known_type == 'lender' or 'registry_known_lender' in flag_set:
                return apply_category(
                    'expense_loan_repayment',
                    requires_user_review=False,
                    classification_note='Known lender repayment',
                    classification_source='registry:known_lender',
                    classification_confidence='high',
                )
            if known_type == 'savings_wallet' or 'registry_known_savings_wallet' in flag_set:
                return apply_category(
                    'expense_savings_deposit',
                    requires_user_review=False,
                    classification_note='Known savings wallet deposit',
                    classification_source='registry:known_savings_wallet',
                    classification_confidence='high',
                )
            if not strict_transfer_review:
                return apply_category(
                    'expense_transfer_out',
                    requires_user_review=False,
                    classification_note='Generic outbound transfer classified by non-strict accounting policy',
                    classification_source='policy:non_strict_transfer_review',
                    classification_confidence='medium',
                )
            if debit >= materiality_threshold:
                note = f'Large outbound transfer of ₦{debit:,.2f} - please confirm: business expense, loan repayment, owner drawing, or internal transfer'
                reason = 'large_generic_transfer_out'
            else:
                note = 'Generic outbound transfer needs supporting evidence before it enters operating payments'
                reason = 'generic_transfer_out_without_business_evidence'
            return apply_category(
                'review_transfer_out',
                requires_user_review=True,
                classification_note=note,
                classification_source='policy:strict_transfer_review',
                classification_confidence='low',
                review_reason=reason,
            )

        accounting_category = TYPE_TO_CATEGORY.get(transaction_type)
        if accounting_category is None:
            return apply_category(
                'unresolved_needs_review',
                requires_user_review=True,
                classification_note=f'Unknown transaction type: {transaction_type}',
                classification_source='fallback:unknown_type',
                classification_confidence='low',
                review_reason='unknown_transaction_type',
            )

        if accounting_category == 'unresolved_needs_review':
            transaction_amount = max(amount('credit'), amount('debit'))
            if transaction_amount >= materiality_threshold:
                classification_note = f'Large unclassified transaction of ₦{transaction_amount:,.2f} - please categorize manually'
                review_reason = 'large_unclassified_transaction'
            else:
                classification_note = 'Transaction could not be auto-classified - please review'
                review_reason = 'unclassified_transaction'
            return apply_category(
                accounting_category,
                requires_user_review=True,
                classification_note=classification_note,
                classification_source='fallback:unclassified',
                classification_confidence='low',
                review_reason=review_reason,
            )

        if transaction_type == 'card_transaction':
            return apply_category(
                accounting_category,
                requires_user_review=True,
                classification_note='Card transaction merchant unclear - please confirm category',
                classification_source='rule:card_transaction',
                classification_confidence='low',
                review_reason='card_merchant_unclear',
            )

        return apply_category(
            accounting_category,
            requires_user_review=False,
            classification_note=CATEGORIES[accounting_category].get('note'),
            classification_source=f'type:{transaction_type}',
            classification_confidence='high',
        )

    except Exception as exc:
        logger.exception(
            "Classification failed for transaction_id=%s transaction_type=%s parser_rule=%s",
            result.get('transaction_id'),
            result.get('transaction_type'),
            result.get('parser_rule'),
        )
        category = CATEGORIES['unresolved_needs_review']
        result['accounting_category'] = 'unresolved_needs_review'
        result['category_display'] = category['display']
        result['category_group'] = category['group']
        result['category_subgroup'] = category['subgroup']
        result['in_pnl'] = category['in_pnl']
        result['pnl_side'] = category['pnl_side']
        result['enters_operating_cash_flow'] = False
        result['classification_note'] = str(exc)
        result['requires_user_review'] = True
        result['classification_source'] = 'error'
        result['classification_confidence'] = 'low'
        result['review_reason'] = 'classification_error'
        result['review_status'] = 'pending'
        result['reviewed_category'] = result.get('reviewed_category')
        result['reviewed_by'] = result.get('reviewed_by')
        result['reviewed_at'] = result.get('reviewed_at')
        result['review_note'] = result.get('review_note')
        result['evidence_status'] = result.get('evidence_status') or 'missing'
        result['supporting_document_refs'] = result.get('supporting_document_refs') or []
        result['audit_trail'] = list(result.get('audit_trail') or []) + [{
            'at': None,
            'source': 'error',
            'category': 'unresolved_needs_review',
            'confidence': 'low',
            'requires_review': True,
            'reason': 'classification_error',
        }]
        result['source_confidence'] = result.get('source_confidence') or result.get('confidence')
        result.pop('materiality_threshold', None)
        result.pop('strict_transfer_review', None)
        result.pop('known_counterparty_type', None)
        return result
