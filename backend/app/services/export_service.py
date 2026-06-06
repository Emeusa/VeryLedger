import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Dict, List
from xml.etree.ElementTree import Element, ElementTree, SubElement, indent

import structlog

logger = structlog.get_logger()

LARGE_AMOUNT_THRESHOLD_NAIRA = 50_000


def _safe_date(date_str: str, fmt: str = '%Y-%m-%d') -> str:
    '''Parse a date string and reformat it. Returns original on failure.'''
    if not date_str:
        return ''
    try:
        dt = datetime.fromisoformat(date_str.replace('T', ' ')[:19])
        return dt.strftime(fmt)
    except Exception:
        return date_str[:10] if date_str else ''


def _amount_signed(transaction: Dict) -> float:
    '''Returns a signed amount: negative for debits, positive for credits.'''
    if transaction.get('direction') == 'credit':
        return float(transaction.get('credit', 0) or 0)
    return -float(transaction.get('debit', 0) or 0)


def _filter_real_transactions(transactions: List[Dict]) -> List[Dict]:
    '''
    Excludes opening balance rows and zero-amount system entries.
    Sorts by date ascending.
    '''
    filtered = [
        t for t in transactions
        if not t.get('is_opening_balance_row')
        and (t.get('debit', 0) or t.get('credit', 0))
    ]
    return sorted(filtered, key=lambda x: x.get('trans_date') or '')


def _build_filename(metadata: Dict, format_key: str, extension: str) -> str:
    account = metadata.get('account_number', 'account')
    start = (metadata.get('period_start') or '')[:7].replace('-', '')
    end = (metadata.get('period_end') or '')[:7].replace('-', '')
    return f'{account}_{start}_{end}_{format_key}.{extension}'


def generate_xlsx(report: Dict) -> bytes:
    '''
    Generates a professional Excel workbook with 3 sheets:
    Sheet 1: Summary - account info, period, financial totals
    Sheet 2: Transactions - complete transaction list styled as table
    Sheet 3: Categories - income and expense breakdown
    '''
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    metadata = report.get('metadata', {})
    transactions = _filter_real_transactions(report.get('transactions', []))
    cash_flow = report.get('cash_flow_statement', {})

    wb = Workbook()

    brand_blue = '2563EB'
    light_blue = 'DBEAFE'
    dark_grey = '1E293B'
    mid_grey = '64748B'
    light_grey = 'F8FAFC'
    white = 'FFFFFF'
    green = '16A34A'
    red = 'DC2626'

    def header_style(cell, bg=brand_blue, fg=white, bold=True, size=11):
        cell.font = Font(name='Calibri', bold=bold, color=fg, size=size)
        cell.fill = PatternFill('solid', fgColor=bg)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    def money_format(cell, value, positive_green=False):
        cell.value = value
        cell.number_format = 'NGN #,##0.00'
        if positive_green and value > 0:
            cell.font = Font(name='Calibri', color=green, size=10)
        elif value < 0:
            cell.font = Font(name='Calibri', color=red, size=10)

    ws1 = wb.active
    ws1.title = 'Summary'

    ws1.merge_cells('A1:D1')
    title_cell = ws1['A1']
    title_cell.value = 'FINANCIAL STATEMENT ANALYSIS'
    header_style(title_cell, bg=dark_grey, size=14)
    ws1.row_dimensions[1].height = 36

    details = [
        ('Account Name', metadata.get('account_name', '')),
        ('Account Number', metadata.get('account_number', '')),
        ('Platform', (metadata.get('platform') or '').upper()),
        ('Period', f"{metadata.get('period_start', '')} to {metadata.get('period_end', '')}"),
        ('Basis', 'Cash Basis'),
        ('Generated', datetime.now(timezone.utc).strftime('%d %B %Y')),
    ]
    for i, (label, value) in enumerate(details, start=2):
        ws1[f'A{i}'].value = label
        ws1[f'A{i}'].font = Font(name='Calibri', bold=True, color=mid_grey, size=10)
        ws1[f'B{i}'].value = value
        ws1[f'B{i}'].font = Font(name='Calibri', size=10)

    ws1['A9'].value = 'FINANCIAL SUMMARY'
    header_style(ws1['A9'], bg=brand_blue)
    ws1.merge_cells('A9:D9')

    operating = cash_flow.get('operating', {})
    gambling = cash_flow.get('gambling', {})
    excluded = cash_flow.get('excluded', {})

    summary_rows = [
        ('Opening Balance', metadata.get('opening_balance', 0)),
        ('Total Income (P&L)', operating.get('total_income', 0)),
        ('Total Expenses (P&L)', -abs(operating.get('total_expenses', 0))),
        ('Net Operating Position', operating.get('net_operating', 0)),
        ('Net Gambling Position', gambling.get('net_position', 0)),
        ('POS Cash Withdrawn', -abs(excluded.get('cash_withdrawals', 0))),
        ('Closing Balance', metadata.get('closing_balance', 0)),
    ]

    for i, (label, value) in enumerate(summary_rows, start=10):
        ws1[f'A{i}'].value = label
        ws1[f'A{i}'].font = Font(name='Calibri', bold=True, size=10)
        money_format(ws1[f'C{i}'], value, positive_green=True)

    ws1.column_dimensions['A'].width = 28
    ws1.column_dimensions['B'].width = 30
    ws1.column_dimensions['C'].width = 18

    disc_row = len(details) + len(summary_rows) + 6
    ws1[f'A{disc_row}'].value = (
        'This report is prepared on a cash basis only and does not constitute '
        'a complete financial statement.'
    )
    ws1[f'A{disc_row}'].font = Font(name='Calibri', color=mid_grey, italic=True, size=9)
    ws1.merge_cells(f'A{disc_row}:D{disc_row}')

    ws2 = wb.create_sheet('Transactions')
    headers = [
        'Date', 'Value Date', 'Description', 'Counterparty',
        'Counterparty Bank', 'Debit (NGN)', 'Credit (NGN)',
        'Balance After (NGN)', 'Direction', 'Category',
        'Transaction Type', 'Reference', 'Confidence',
    ]
    for col, header in enumerate(headers, 1):
        cell = ws2.cell(row=1, column=col, value=header)
        header_style(cell)

    ws2.row_dimensions[1].height = 28
    ws2.freeze_panes = 'A2'

    for row_idx, transaction in enumerate(transactions, start=2):
        bg = light_grey if row_idx % 2 == 0 else white
        values = [
            _safe_date(transaction.get('trans_date', '')),
            _safe_date(transaction.get('value_date', '')),
            transaction.get('description_raw', '')[:200],
            transaction.get('counterparty_name') or '',
            transaction.get('counterparty_bank') or '',
            float(transaction.get('debit', 0) or 0),
            float(transaction.get('credit', 0) or 0),
            float(transaction.get('balance_after', 0) or 0) if transaction.get('balance_after') else '',
            transaction.get('direction', ''),
            transaction.get('category_display') or '',
            transaction.get('transaction_type') or '',
            transaction.get('reference') or '',
            transaction.get('confidence') or '',
        ]

        for col, value in enumerate(values, 1):
            cell = ws2.cell(row=row_idx, column=col, value=value)
            cell.font = Font(name='Calibri', size=9)
            cell.fill = PatternFill('solid', fgColor=bg)
            if col in (6, 7, 8):
                cell.number_format = '#,##0.00'
                if col == 6 and value:
                    cell.font = Font(name='Calibri', size=9, color=red)
                elif col == 7 and value:
                    cell.font = Font(name='Calibri', size=9, color=green)

    col_widths = [12, 12, 45, 30, 20, 15, 15, 18, 10, 25, 20, 30, 10]
    for i, width in enumerate(col_widths, 1):
        ws2.column_dimensions[get_column_letter(i)].width = width

    ws3 = wb.create_sheet('Categories')
    ws3['A1'] = 'INCOME BREAKDOWN'
    header_style(ws3['A1'], bg=green)
    ws3.merge_cells('A1:C1')

    income_breakdown = operating.get('income_breakdown', {})
    for i, (subgroup, data) in enumerate(income_breakdown.items(), start=2):
        ws3[f'A{i}'].value = subgroup
        ws3[f'A{i}'].font = Font(name='Calibri', size=10)
        ws3[f'B{i}'].value = data.get('count', 0)
        money_format(ws3[f'C{i}'], data.get('total', 0))

    expense_start = len(income_breakdown) + 4
    ws3[f'A{expense_start}'] = 'EXPENSE BREAKDOWN'
    header_style(ws3[f'A{expense_start}'], bg=red)
    ws3.merge_cells(f'A{expense_start}:C{expense_start}')

    expense_breakdown = operating.get('expense_breakdown', {})
    for i, (subgroup, data) in enumerate(expense_breakdown.items(), start=expense_start + 1):
        ws3[f'A{i}'].value = subgroup
        ws3[f'A{i}'].font = Font(name='Calibri', size=10)
        ws3[f'B{i}'].value = data.get('count', 0)
        money_format(ws3[f'C{i}'], -abs(data.get('total', 0)))

    ws3.column_dimensions['A'].width = 35
    ws3.column_dimensions['B'].width = 12
    ws3.column_dimensions['C'].width = 18

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def generate_csv3(report: Dict) -> bytes:
    '''
    3-column CSV: Date, Description, Amount.
    Amount is negative for debits, positive for credits.
    '''
    transactions = _filter_real_transactions(report.get('transactions', []))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Description', 'Amount'])

    for transaction in transactions:
        writer.writerow([
            _safe_date(transaction.get('trans_date', '')),
            transaction.get('description_raw', ''),
            f'{_amount_signed(transaction):.2f}',
        ])

    return ('\ufeff' + output.getvalue()).encode('utf-8')


def generate_csv4(report: Dict) -> bytes:
    '''4-column CSV: Date, Description, Debit, Credit.'''
    transactions = _filter_real_transactions(report.get('transactions', []))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Description', 'Debit', 'Credit'])

    for transaction in transactions:
        writer.writerow([
            _safe_date(transaction.get('trans_date', '')),
            transaction.get('description_raw', ''),
            f'{float(transaction.get("debit", 0) or 0):.2f}',
            f'{float(transaction.get("credit", 0) or 0):.2f}',
        ])

    return ('\ufeff' + output.getvalue()).encode('utf-8')


def generate_quickbooks_csv(report: Dict) -> bytes:
    '''QuickBooks CSV import format.'''
    transactions = _filter_real_transactions(report.get('transactions', []))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Description', 'Amount'])

    for transaction in transactions:
        writer.writerow([
            _safe_date(transaction.get('trans_date', ''), fmt='%m/%d/%Y'),
            (transaction.get('description_raw') or '')[:100],
            f'{_amount_signed(transaction):.2f}',
        ])

    return ('\ufeff' + output.getvalue()).encode('utf-8')


def generate_sage_csv(report: Dict) -> bytes:
    '''Sage 50/200/One CSV import format.'''
    transactions = _filter_real_transactions(report.get('transactions', []))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Date', 'Reference', 'Description',
        'Net Amount', 'Tax Code', 'Tax Amount', 'Type', 'Account Code',
    ])

    for transaction in transactions:
        amount = max(
            float(transaction.get('debit', 0) or 0),
            float(transaction.get('credit', 0) or 0),
        )
        sage_type = 'BR' if transaction.get('direction') == 'credit' else 'BP'
        writer.writerow([
            _safe_date(transaction.get('trans_date', ''), fmt='%d/%m/%Y'),
            (transaction.get('reference') or '')[:30],
            (transaction.get('description_raw') or '')[:60],
            f'{amount:.2f}',
            'T9',
            '0.00',
            sage_type,
            '',
        ])

    return ('\ufeff' + output.getvalue()).encode('utf-8')


def generate_zoho_csv(report: Dict) -> bytes:
    '''Zoho Books bank statement import format.'''
    transactions = _filter_real_transactions(report.get('transactions', []))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Description', 'Debit Amount', 'Credit Amount', 'Currency Code'])

    for transaction in transactions:
        debit = float(transaction.get('debit', 0) or 0)
        credit = float(transaction.get('credit', 0) or 0)
        writer.writerow([
            _safe_date(transaction.get('trans_date', ''), fmt='%d %b %Y'),
            (transaction.get('description_raw') or '')[:100],
            f'{debit:.2f}' if debit > 0 else '',
            f'{credit:.2f}' if credit > 0 else '',
            'NGN',
        ])

    return ('\ufeff' + output.getvalue()).encode('utf-8')


def _build_ofx_content(report: Dict) -> str:
    '''
    Builds OFX SGML content string.
    Shared by both OFX and QBO generators.
    '''
    metadata = report.get('metadata', {})
    transactions = _filter_real_transactions(report.get('transactions', []))

    account_number = metadata.get('account_number', 'UNKNOWN')
    currency = 'NGN'
    period_start = _safe_date(metadata.get('period_start', ''), '%Y%m%d%H%M%S')
    period_end = _safe_date(metadata.get('period_end', ''), '%Y%m%d%H%M%S')
    now_str = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
    closing_balance = float(metadata.get('closing_balance', 0) or 0)

    entries = []
    for transaction in transactions:
        txn_type = 'CREDIT' if transaction.get('direction') == 'credit' else 'DEBIT'
        amount = _amount_signed(transaction)
        dt_posted = _safe_date(transaction.get('trans_date', ''), '%Y%m%d120000')
        fitid = transaction.get('reference') or transaction.get('transaction_id') or str(uuid.uuid4())[:16]
        name = (transaction.get('counterparty_name') or '')[:32]
        memo = (transaction.get('description_raw') or '')[:100]

        entries.append(f'''<STMTTRN>
<TRNTYPE>{txn_type}
<DTPOSTED>{dt_posted}
<TRNAMT>{amount:.2f}
<FITID>{fitid}
<NAME>{name}
<MEMO>{memo}
</STMTTRN>''')

    txn_block = '\n'.join(entries)

    return f'''OFXHEADER:100
DATA:OFXSGML
VERSION:102
SECURITY:NONE
ENCODING:USASCII
CHARSET:1252
COMPRESSION:NONE
OLDFILEUID:NONE
NEWFILEUID:NONE

<OFX>
<SIGNONMSGSRSV1>
<SONRS>
<STATUS>
<CODE>0
<SEVERITY>INFO
</STATUS>
<DTSERVER>{now_str}
<LANGUAGE>ENG
</SONRS>
</SIGNONMSGSRSV1>
<BANKMSGSRSV1>
<STMTTRNRS>
<TRNUID>1001
<STATUS><CODE>0<SEVERITY>INFO</STATUS>
<STMTRS>
<CURDEF>{currency}
<BANKACCTFROM>
<BANKID>0000000000
<ACCTID>{account_number}
<ACCTTYPE>SAVINGS
</BANKACCTFROM>
<BANKTRANLIST>
<DTSTART>{period_start}
<DTEND>{period_end}
{txn_block}
</BANKTRANLIST>
<LEDGERBAL>
<BALAMT>{closing_balance:.2f}
<DTASOF>{period_end}
</LEDGERBAL>
</STMTRS>
</STMTTRNRS>
</BANKMSGSRSV1>
</OFX>'''


def generate_ofx(report: Dict) -> bytes:
    return _build_ofx_content(report).encode('ascii', errors='replace')


def generate_qbo(report: Dict) -> bytes:
    '''QBO is OFX content with .qbo extension.'''
    return _build_ofx_content(report).encode('ascii', errors='replace')


def generate_qif(report: Dict) -> bytes:
    '''QIF (Quicken Interchange Format).'''
    transactions = _filter_real_transactions(report.get('transactions', []))
    lines = ['!Type:Bank']

    for transaction in transactions:
        date_str = _safe_date(transaction.get('trans_date', ''), fmt='%m/%d/%Y')
        amount = _amount_signed(transaction)
        payee = (transaction.get('counterparty_name') or transaction.get('description_raw') or '')[:40]
        memo = (transaction.get('description_raw') or '')[:100]
        ref = (transaction.get('reference') or '')[:20]

        lines.append(f'D{date_str}')
        lines.append(f'T{amount:.2f}')
        lines.append(f'P{payee}')
        if memo and memo != payee:
            lines.append(f'M{memo}')
        if ref:
            lines.append(f'N{ref}')
        lines.append('^')

    return ('\n'.join(lines) + '\n').encode('utf-8')


def generate_camt053(report: Dict) -> bytes:
    '''CAMT.053 ISO 20022 Bank-to-Customer Statement.'''
    metadata = report.get('metadata', {})
    transactions = _filter_real_transactions(report.get('transactions', []))

    namespace = 'urn:iso:std:iso:20022:tech:xsd:camt.053.001.08'
    root = Element('Document', xmlns=namespace)
    stmt_msg = SubElement(root, 'BkToCstmrStmt')

    grp_hdr = SubElement(stmt_msg, 'GrpHdr')
    SubElement(grp_hdr, 'MsgId').text = str(uuid.uuid4())[:35]
    SubElement(grp_hdr, 'CreDtTm').text = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')

    stmt = SubElement(stmt_msg, 'Stmt')
    SubElement(stmt, 'Id').text = metadata.get('account_number', 'STMT001')[:35]
    SubElement(stmt, 'ElctrncSeqNb').text = '1'
    SubElement(stmt, 'CreDtTm').text = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')

    fr_to_dt = SubElement(stmt, 'FrToDt')
    SubElement(fr_to_dt, 'FrDtTm').text = f"{metadata.get('period_start', '')}T00:00:00"
    SubElement(fr_to_dt, 'ToDtTm').text = f"{metadata.get('period_end', '')}T23:59:59"

    acct = SubElement(stmt, 'Acct')
    acct_id = SubElement(acct, 'Id')
    othr = SubElement(acct_id, 'Othr')
    SubElement(othr, 'Id').text = metadata.get('account_number', '')
    SubElement(acct, 'Ccy').text = 'NGN'
    owner = SubElement(acct, 'Ownr')
    SubElement(owner, 'Nm').text = metadata.get('account_name', '')[:140]

    for code, amount_key, date_key in (
        ('OPBD', 'opening_balance', 'period_start'),
        ('CLBD', 'closing_balance', 'period_end'),
    ):
        balance = SubElement(stmt, 'Bal')
        balance_type = SubElement(balance, 'Tp')
        code_or_prop = SubElement(balance_type, 'CdOrPrtry')
        SubElement(code_or_prop, 'Cd').text = code
        SubElement(balance, 'Amt', Ccy='NGN').text = f"{float(metadata.get(amount_key, 0) or 0):.2f}"
        SubElement(balance, 'CdtDbtInd').text = 'CRDT'
        date_node = SubElement(balance, 'Dt')
        SubElement(date_node, 'Dt').text = _safe_date(metadata.get(date_key, ''))

    for transaction in transactions:
        entry = SubElement(stmt, 'Ntry')
        amount = max(float(transaction.get('debit', 0) or 0), float(transaction.get('credit', 0) or 0))
        SubElement(entry, 'Amt', Ccy='NGN').text = f'{amount:.2f}'
        SubElement(entry, 'CdtDbtInd').text = 'CRDT' if transaction.get('direction') == 'credit' else 'DBIT'
        SubElement(entry, 'Sts').text = 'BOOK'

        book_date = SubElement(entry, 'BookgDt')
        SubElement(book_date, 'Dt').text = _safe_date(transaction.get('trans_date', ''))
        value_date = SubElement(entry, 'ValDt')
        SubElement(value_date, 'Dt').text = _safe_date(
            transaction.get('value_date') or transaction.get('trans_date', '')
        )
        SubElement(entry, 'AcctSvcrRef').text = (transaction.get('reference') or str(uuid.uuid4())[:35])[:35]
        SubElement(entry, 'BkTxCd')

        details = SubElement(entry, 'NtryDtls')
        tx_details = SubElement(details, 'TxDtls')
        remittance = SubElement(tx_details, 'RmtInf')
        SubElement(remittance, 'Ustrd').text = (transaction.get('description_raw') or '')[:140]

        if transaction.get('counterparty_name'):
            parties = SubElement(tx_details, 'RltdPties')
            party_key = 'Dbtr' if transaction.get('direction') == 'credit' else 'Cdtr'
            party = SubElement(parties, party_key)
            SubElement(party, 'Nm').text = transaction.get('counterparty_name', '')[:140]

    return _xml_bytes(root)


def generate_camt054(report: Dict) -> bytes:
    '''CAMT.054 ISO 20022 Bank-to-Customer Debit Credit Notification.'''
    metadata = report.get('metadata', {})
    transactions = _filter_real_transactions(report.get('transactions', []))

    namespace = 'urn:iso:std:iso:20022:tech:xsd:camt.054.001.08'
    root = Element('Document', xmlns=namespace)
    notif_msg = SubElement(root, 'BkToCstmrDbtCdtNtfctn')

    grp_hdr = SubElement(notif_msg, 'GrpHdr')
    SubElement(grp_hdr, 'MsgId').text = str(uuid.uuid4())[:35]
    SubElement(grp_hdr, 'CreDtTm').text = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')

    notification = SubElement(notif_msg, 'Ntfctn')
    SubElement(notification, 'Id').text = metadata.get('account_number', 'NOTIF001')[:35]
    SubElement(notification, 'CreDtTm').text = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')

    account = SubElement(notification, 'Acct')
    account_id = SubElement(account, 'Id')
    other = SubElement(account_id, 'Othr')
    SubElement(other, 'Id').text = metadata.get('account_number', '')
    SubElement(account, 'Ccy').text = 'NGN'

    for transaction in transactions:
        entry = SubElement(notification, 'Ntry')
        amount = max(float(transaction.get('debit', 0) or 0), float(transaction.get('credit', 0) or 0))
        SubElement(entry, 'Amt', Ccy='NGN').text = f'{amount:.2f}'
        SubElement(entry, 'CdtDbtInd').text = 'CRDT' if transaction.get('direction') == 'credit' else 'DBIT'
        SubElement(entry, 'Sts').text = 'BOOK'
        book_date = SubElement(entry, 'BookgDt')
        SubElement(book_date, 'Dt').text = _safe_date(transaction.get('trans_date', ''))
        details = SubElement(entry, 'NtryDtls')
        tx_details = SubElement(details, 'TxDtls')
        remittance = SubElement(tx_details, 'RmtInf')
        SubElement(remittance, 'Ustrd').text = (transaction.get('description_raw') or '')[:140]

    return _xml_bytes(root)


def _xml_bytes(root: Element) -> bytes:
    tree = ElementTree(root)
    indent(tree.getroot(), space='  ')
    buf = io.BytesIO()
    tree.write(buf, encoding='utf-8', xml_declaration=True)
    return buf.getvalue()


def generate_bai2(report: Dict) -> bytes:
    '''BAI2 Bank Administration Institute cash management format.'''
    metadata = report.get('metadata', {})
    transactions = _filter_real_transactions(report.get('transactions', []))

    account_number = metadata.get('account_number', 'UNKNOWN')
    sender_id = 'BSTATANALYSIS'
    receiver_id = metadata.get('account_name', 'CLIENT').upper().replace(' ', '')[:16]
    now = datetime.now(timezone.utc)
    date_str = now.strftime('%y%m%d')
    time_str = now.strftime('%H%M')
    currency = 'NGN'
    as_of_date = _safe_date(metadata.get('period_end', ''), '%y%m%d')
    opening_balance = int(float(metadata.get('opening_balance', 0) or 0) * 100)
    closing_balance = int(float(metadata.get('closing_balance', 0) or 0) * 100)

    lines = [
        f'01,{sender_id},{receiver_id},{date_str},{time_str},1,80,,2/',
        f'02,{receiver_id},{sender_id},1,{as_of_date},1200,{currency},2/',
        f'03,{account_number},{currency},015,{opening_balance},S,,2/',
    ]

    txn_count = 0
    txn_total = 0
    for transaction in transactions:
        amount_cents = int(max(
            float(transaction.get('debit', 0) or 0),
            float(transaction.get('credit', 0) or 0),
        ) * 100)
        type_code = '699' if transaction.get('direction') == 'credit' else '399'
        txn_date = _safe_date(transaction.get('trans_date', ''), '%y%m%d')
        ref = (transaction.get('reference') or '')[:16]
        desc = (transaction.get('description_raw') or '')[:80]
        desc_clean = desc.replace(',', ' ').replace('/', ' ')

        lines.append(f'16,{type_code},{amount_cents},S,{txn_date},,{ref},{desc_clean}/')
        txn_count += 1
        txn_total += amount_cents

    lines.append(f'49,{closing_balance},{txn_count + 1}/')
    lines.append(f'98,{closing_balance},1,{txn_count + 2}/')
    lines.append(f'99,{closing_balance},1,{txn_count + 3}/')

    logger.debug('bai2_generated', transaction_count=txn_count, transaction_total=txn_total)
    return ('\r\n'.join(lines) + '\r\n').encode('ascii', errors='replace')


GENERATORS = {
    'xlsx': generate_xlsx,
    'csv3': generate_csv3,
    'csv4': generate_csv4,
    'quickbooks': generate_quickbooks_csv,
    'sage': generate_sage_csv,
    'zoho': generate_zoho_csv,
    'ofx': generate_ofx,
    'qif': generate_qif,
    'qbo': generate_qbo,
    'camt053': generate_camt053,
    'camt054': generate_camt054,
    'bai2': generate_bai2,
}


def generate_export(report: Dict, format_key: str) -> bytes:
    '''
    Main dispatcher. Call this with any format_key.
    Raises ValueError for unknown format keys.
    PDF is handled separately via the existing report generator.
    '''
    if format_key not in GENERATORS:
        raise ValueError(f'Unknown export format: {format_key}')
    return GENERATORS[format_key](report)
