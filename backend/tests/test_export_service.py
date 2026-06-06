import csv
import io
from xml.etree import ElementTree

import pytest
from openpyxl import load_workbook

from app.services.export_service import (
    generate_bai2,
    generate_camt053,
    generate_camt054,
    generate_csv3,
    generate_csv4,
    generate_export,
    generate_ofx,
    generate_qbo,
    generate_qif,
    generate_xlsx,
)


def sample_report():
    return {
        'metadata': {
            'account_name': 'Test Client',
            'account_number': '1234567890',
            'platform': 'opay',
            'period_start': '2026-02-01',
            'period_end': '2026-02-28',
            'opening_balance': 100000,
            'closing_balance': 125000,
        },
        'cash_flow_statement': {
            'operating': {
                'total_income': 75000,
                'total_expenses': 50000,
                'net_operating': 25000,
                'income_breakdown': {
                    'Sales': {'count': 1, 'total': 75000},
                },
                'expense_breakdown': {
                    'Suppliers': {'count': 1, 'total': 25000},
                    'Rent': {'count': 1, 'total': 25000},
                },
            },
            'gambling': {'net_position': 0},
            'excluded': {'cash_withdrawals': 10000},
        },
        'transactions': [
            {
                'transaction_id': 'txn-zero',
                'trans_date': '2026-02-01',
                'description_raw': 'Opening balance',
                'debit': 0,
                'credit': 0,
                'is_opening_balance_row': True,
            },
            {
                'transaction_id': 'txn-2',
                'trans_date': '2026-02-03T08:30:00',
                'value_date': '2026-02-03',
                'description_raw': 'Supplier payment',
                'counterparty_name': 'Supplier Ltd',
                'counterparty_bank': 'Access',
                'direction': 'debit',
                'debit': 25000,
                'credit': 0,
                'balance_after': 75000,
                'category_display': 'Supplier payments',
                'transaction_type': 'transfer',
                'reference': 'REF-DEBIT',
                'confidence': 'high',
            },
            {
                'transaction_id': 'txn-1',
                'trans_date': '2026-02-02',
                'value_date': '2026-02-02',
                'description_raw': 'Customer sale',
                'counterparty_name': 'Customer One',
                'counterparty_bank': 'GTBank',
                'direction': 'credit',
                'debit': 0,
                'credit': 75000,
                'balance_after': 100000,
                'category_display': 'Sales',
                'transaction_type': 'transfer',
                'reference': 'REF-CREDIT',
                'confidence': 'medium',
            },
        ],
    }


def csv_rows(data: bytes):
    text = data.decode('utf-8-sig')
    return list(csv.reader(io.StringIO(text)))


def test_csv3_has_signed_amounts_and_filters_system_rows():
    rows = csv_rows(generate_csv3(sample_report()))

    assert rows[0] == ['Date', 'Description', 'Amount']
    assert rows[1] == ['2026-02-02', 'Customer sale', '75000.00']
    assert rows[2] == ['2026-02-03', 'Supplier payment', '-25000.00']
    assert len(rows) == 3


def test_csv4_has_debit_credit_columns():
    rows = csv_rows(generate_csv4(sample_report()))

    assert rows[0] == ['Date', 'Description', 'Debit', 'Credit']
    assert rows[1] == ['2026-02-02', 'Customer sale', '0.00', '75000.00']
    assert rows[2] == ['2026-02-03', 'Supplier payment', '25000.00', '0.00']


def test_xlsx_returns_valid_workbook_with_expected_sheets():
    workbook = load_workbook(io.BytesIO(generate_xlsx(sample_report())))

    assert workbook.sheetnames == ['Summary', 'Transactions', 'Categories']
    assert workbook['Summary']['A1'].value == 'FINANCIAL STATEMENT ANALYSIS'
    assert workbook['Transactions']['A1'].value == 'Date'
    assert workbook['Transactions']['C2'].value == 'Customer sale'
    assert workbook['Categories']['A1'].value == 'INCOME BREAKDOWN'


def test_financial_interchange_outputs_contain_expected_markers():
    ofx = generate_ofx(sample_report()).decode('ascii')
    qbo = generate_qbo(sample_report()).decode('ascii')
    qif = generate_qif(sample_report()).decode('utf-8')

    assert 'OFXHEADER:100' in ofx
    assert '<TRNAMT>75000.00' in ofx
    assert '<TRNAMT>-25000.00' in qbo
    assert qif.startswith('!Type:Bank')
    assert 'T75000.00' in qif
    assert 'T-25000.00' in qif


def test_camt_exports_are_parseable_xml():
    camt053 = generate_camt053(sample_report())
    camt054 = generate_camt054(sample_report())

    root053 = ElementTree.fromstring(camt053)
    root054 = ElementTree.fromstring(camt054)

    assert root053.tag.endswith('Document')
    assert root054.tag.endswith('Document')
    assert b'BkToCstmrStmt' in camt053
    assert b'BkToCstmrDbtCdtNtfctn' in camt054


def test_bai2_contains_header_transaction_and_trailer_records():
    output = generate_bai2(sample_report()).decode('ascii')

    assert output.startswith('01,BSTATANALYSIS,TESTCLIENT,')
    assert '\r\n16,699,7500000,S,260202,,REF-CREDIT,Customer sale/' in output
    assert '\r\n16,399,2500000,S,260203,,REF-DEBIT,Supplier payment/' in output
    assert '\r\n99,12500000,1,5/\r\n' in output


def test_generate_export_dispatches_valid_keys_and_rejects_unknown():
    assert generate_export(sample_report(), 'csv3').startswith(b'\xef\xbb\xbf')

    with pytest.raises(ValueError, match='Unknown export format'):
        generate_export(sample_report(), 'pdf')
