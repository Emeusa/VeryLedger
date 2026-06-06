import io
import json
import math
import os
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Dict, List, Optional

os.environ.setdefault(
    'MPLCONFIGDIR',
    os.path.join(os.environ.get('TEMP', os.getcwd()), 'bstat-matplotlib'),
)

try:
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np

    CHARTS_AVAILABLE = True
except Exception:
    matplotlib = None
    plt = None
    np = None
    CHARTS_AVAILABLE = False

# ReportLab imports
from reportlab.graphics import renderPDF
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# Font registration
# DejaVu Sans contains the Naira symbol (U+20A6).
# Falls back to Helvetica only if the bundled fonts are missing or unreadable.

_FONT_DIR = os.path.join(os.path.dirname(__file__), 'assets', 'fonts')
_NAIRA_CODEPOINT = ord('₦')


def _font_has_codepoint(path: str, codepoint: int) -> bool:
    try:
        probe = TTFont(f'Probe-{uuid.uuid4().hex}', path)
        return codepoint in probe.face.charToGlyph
    except Exception:
        return False


def _register_fonts():
    font_paths = {
        'Report': os.path.join(_FONT_DIR, 'DejaVuSans.ttf'),
        'Report-Bold': os.path.join(_FONT_DIR, 'DejaVuSans-Bold.ttf'),
        'Report-Italic': os.path.join(_FONT_DIR, 'DejaVuSans-Oblique.ttf'),
    }

    missing = [path for path in font_paths.values() if not os.path.exists(path)]
    if missing:
        return 'Helvetica', False, f'Missing report font files: {missing}'

    missing_naira = [
        os.path.basename(path)
        for path in font_paths.values()
        if not _font_has_codepoint(path, _NAIRA_CODEPOINT)
    ]
    if missing_naira:
        return 'Helvetica', False, (
            f'Report font files missing Naira glyph U+20A6: {missing_naira}'
        )

    try:
        for font_name, font_path in font_paths.items():
            pdfmetrics.registerFont(TTFont(font_name, font_path))
        return 'Report', True, ''
    except Exception as exc:
        # Emergency fallback: report generation still works, but verification
        # should surface this because Naira output will use NGN.
        return 'Helvetica', False, f'Could not register report fonts: {exc}'


FONT_BASE, FONT_HAS_NAIRA, FONT_REGISTRATION_ERROR = _register_fonts()
FONT_BOLD = 'Report-Bold' if FONT_HAS_NAIRA else 'Helvetica-Bold'
FONT_ITALIC = 'Report-Italic' if FONT_HAS_NAIRA else 'Helvetica-Oblique'

# Colour palette
# All colours are ReportLab Color objects.

C_BRAND_DARK = colors.HexColor('#1E3A5F')
C_BRAND_MID = colors.HexColor('#2563EB')
C_BRAND_LIGHT = colors.HexColor('#DBEAFE')

C_INCOME_BG = colors.HexColor('#F0FDF4')
C_INCOME_FG = colors.HexColor('#15803D')
C_INCOME_BAR = colors.HexColor('#22C55E')

C_EXPENSE_BG = colors.HexColor('#FFF1F2')
C_EXPENSE_FG = colors.HexColor('#B91C1C')
C_EXPENSE_BAR = colors.HexColor('#EF4444')

C_GAMBLING_BG = colors.HexColor('#FFF7ED')
C_GAMBLING_FG = colors.HexColor('#C2410C')

C_NEUTRAL_900 = colors.HexColor('#0F172A')
C_NEUTRAL_700 = colors.HexColor('#334155')
C_NEUTRAL_500 = colors.HexColor('#64748B')
C_NEUTRAL_300 = colors.HexColor('#CBD5E1')
C_NEUTRAL_100 = colors.HexColor('#F1F5F9')
C_WHITE = colors.white

C_UNRESOLVED = colors.HexColor('#FEF3C7')
C_UNRESOLVED_B = colors.HexColor('#D97706')
C_LARGE_AMOUNT = colors.HexColor('#FEE2E2')

C_PASS = colors.HexColor('#16A34A')
C_FAIL = colors.HexColor('#DC2626')
C_WARNING = colors.HexColor('#D97706')

# Page dimensions

PAGE_W, PAGE_H = A4
MARGIN_L = 18 * mm
MARGIN_R = 18 * mm
MARGIN_T = 22 * mm
MARGIN_B = 18 * mm
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R

# Typography


def style(name, **kwargs) -> ParagraphStyle:
    defaults = dict(
        fontName=FONT_BASE,
        fontSize=9,
        textColor=C_NEUTRAL_900,
        leading=13,
        spaceAfter=2,
    )
    defaults.update(kwargs)
    return ParagraphStyle(name, **defaults)


S_TITLE = style('title', fontName=FONT_BOLD, fontSize=20, textColor=C_WHITE, leading=26, alignment=TA_LEFT)
S_SUBTITLE = style('subtitle', fontName=FONT_BASE, fontSize=10, textColor=C_BRAND_LIGHT, leading=14)
S_SECTION_HDR = style('sec_hdr', fontName=FONT_BOLD, fontSize=11, textColor=C_WHITE, leading=15, alignment=TA_LEFT)
S_BODY = style('body', fontName=FONT_BASE, fontSize=8.5, textColor=C_NEUTRAL_700, leading=12)
S_BODY_BOLD = style('body_b', fontName=FONT_BOLD, fontSize=8.5, textColor=C_NEUTRAL_900, leading=12)
S_AMOUNT_POS = style('amt_pos', fontName=FONT_BOLD, fontSize=9, textColor=C_INCOME_FG, alignment=TA_RIGHT)
S_AMOUNT_NEG = style('amt_neg', fontName=FONT_BOLD, fontSize=9, textColor=C_EXPENSE_FG, alignment=TA_RIGHT)
S_AMOUNT_NEUT = style('amt_neu', fontName=FONT_BOLD, fontSize=9, textColor=C_NEUTRAL_700, alignment=TA_RIGHT)
S_SMALL = style('small', fontName=FONT_BASE, fontSize=7.5, textColor=C_NEUTRAL_500, leading=11)
S_SMALL_BOLD = style('small_b', fontName=FONT_BOLD, fontSize=7.5, textColor=C_NEUTRAL_700, leading=11)
S_DISCLAIMER = style('disc', fontName=FONT_ITALIC, fontSize=7, textColor=C_NEUTRAL_500, leading=10, alignment=TA_CENTER)
S_TABLE_HDR = style('tbl_hdr', fontName=FONT_BOLD, fontSize=8, textColor=C_WHITE, alignment=TA_CENTER, leading=11)
S_TABLE_CELL = style('tbl_cell', fontName=FONT_BASE, fontSize=7.5, textColor=C_NEUTRAL_700, leading=11)
S_TABLE_CELL_R = style('tbl_r', fontName=FONT_BASE, fontSize=7.5, textColor=C_NEUTRAL_700, leading=11, alignment=TA_RIGHT)
S_TABLE_TOTAL = style('tbl_tot', fontName=FONT_BOLD, fontSize=8, textColor=C_NEUTRAL_900, leading=11)
S_TABLE_TOTAL_R = style('tbl_tot_r', fontName=FONT_BOLD, fontSize=8, textColor=C_NEUTRAL_900, leading=11, alignment=TA_RIGHT)


def naira(amount: float, show_sign: bool = False) -> str:
    '''Format amount as Naira. Uses NGN only if report fonts cannot load.'''
    symbol = '₦' if FONT_HAS_NAIRA else 'NGN '
    abs_val = abs(amount)
    formatted = f'{abs_val:,.2f}'
    if show_sign and amount < 0:
        return f'-{symbol}{formatted}'
    if show_sign and amount > 0:
        return f'+{symbol}{formatted}'
    return f'{symbol}{formatted}'


def section_header(title: str, subtitle: str = '') -> Table:
    '''Creates a styled section header with brand colour background.'''
    if subtitle:
        content = [[Paragraph(title, S_SECTION_HDR), Paragraph(subtitle, S_SUBTITLE)]]
        col_widths = [CONTENT_W * 0.55, CONTENT_W * 0.45]
    else:
        content = [[Paragraph(title, S_SECTION_HDR)]]
        col_widths = [CONTENT_W]

    t = Table(content, colWidths=col_widths)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), C_BRAND_DARK),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('ROUNDEDCORNERS', [4, 4, 4, 4]),
    ]))
    return t


def kpi_card(label: str, value: str, bg_color, text_color, width: float) -> Table:
    '''Creates a single KPI metric card.'''
    label_color = C_WHITE if bg_color == C_BRAND_DARK else text_color
    value_color = C_WHITE if bg_color == C_BRAND_DARK else text_color
    t = Table([
        [Paragraph(label, style('kpi_l', fontName=FONT_BASE, fontSize=7.5, textColor=label_color, leading=10))],
        [Paragraph(value, style('kpi_v', fontName=FONT_BOLD, fontSize=13, textColor=value_color, leading=16))],
    ], colWidths=[width])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), bg_color),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('BOX', (0, 0), (-1, -1), 0.5, C_NEUTRAL_300),
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [bg_color, bg_color]),
    ]))
    return t


def _make_page_template(firm_name: str = '', account_name: str = '', period: str = ''):
    '''
    Returns a function used by SimpleDocTemplate for page-level rendering.
    Draws the top header bar and bottom footer bar on every page.
    '''
    def on_page(canv: pdfcanvas.Canvas, doc):
        canv.saveState()
        w, h = A4

        # Top header bar
        canv.setFillColor(C_BRAND_DARK)
        canv.rect(0, h - 14 * mm, w, 14 * mm, fill=1, stroke=0)

        # Left: account name
        canv.setFont(FONT_BOLD, 8)
        canv.setFillColor(C_WHITE)
        canv.drawString(MARGIN_L, h - 9 * mm, account_name[:50])

        # Center: period
        canv.setFont(FONT_BASE, 7.5)
        canv.setFillColor(C_BRAND_LIGHT)
        center_text = f'Period: {period}'
        canv.drawCentredString(w / 2, h - 9 * mm, center_text)

        # Right: cash-basis warning
        canv.setFont(FONT_BOLD, 6)
        canv.setFillColor(C_WARNING)
        warning = 'CASH BASIS - NOT COMPLETE FINANCIAL STATEMENT'
        canv.drawRightString(w - MARGIN_R, h - 9 * mm, warning)

        # Thin accent line below header
        canv.setStrokeColor(C_BRAND_MID)
        canv.setLineWidth(1.5)
        canv.line(0, h - 14 * mm, w, h - 14 * mm)

        # Bottom footer bar
        canv.setFillColor(C_NEUTRAL_100)
        canv.rect(0, 0, w, 10 * mm, fill=1, stroke=0)

        canv.setStrokeColor(C_NEUTRAL_300)
        canv.setLineWidth(0.5)
        canv.line(0, 10 * mm, w, 10 * mm)

        # Page number
        canv.setFont(FONT_BASE, 7.5)
        canv.setFillColor(C_NEUTRAL_500)
        canv.drawCentredString(w / 2, 3.5 * mm, f'Page {doc.page}')

        # Left footer: firm name or product name
        left_footer = firm_name if firm_name else 'BStatAnalysis'
        canv.drawString(MARGIN_L, 3.5 * mm, left_footer)

        # Right footer: disclaimer
        canv.setFont(FONT_ITALIC, 6.5)
        canv.drawRightString(
            w - MARGIN_R,
            3.5 * mm,
            'This report does not constitute a complete financial statement.',
        )

        canv.restoreState()

    return on_page


def _build_cover_block(metadata: Dict, reconciliation: Dict) -> List:
    '''
    Creates the full-bleed cover header at the top of page 1.
    Includes account info, period, and reconciliation badge.
    '''
    elements = []
    recon_status = reconciliation.get('overall_status', 'UNKNOWN')
    recon_colour = C_PASS if recon_status == 'PASS' else C_FAIL
    recon_label = '✓ RECONCILED' if recon_status == 'PASS' else '✗ NOT RECONCILED'
    cover_label_style = style(
        'cover_label',
        fontName=FONT_BASE,
        fontSize=7.5,
        textColor=C_BRAND_LIGHT,
        leading=11,
    )
    cover_value_style = style(
        'cover_value',
        fontName=FONT_BOLD,
        fontSize=7.5,
        textColor=C_WHITE,
        leading=11,
    )

    # Top cover block with dark navy background.
    cover_data = [
        [
            Table([
                [Paragraph('FINANCIAL STATEMENT ANALYSIS', style(
                    'cv_title',
                    fontName=FONT_BOLD,
                    fontSize=16,
                    textColor=C_WHITE,
                    leading=20,
                ))],
                [Paragraph(
                    f'Cash Basis · {metadata.get("period_start", "")} to {metadata.get("period_end", "")}',
                    style(
                        'cv_sub',
                        fontName=FONT_BASE,
                        fontSize=9,
                        textColor=C_BRAND_LIGHT,
                        leading=12,
                    ),
                )],
                [Spacer(1, 4 * mm)],
                [Table([
                    [
                        Paragraph('Account', cover_label_style),
                        Paragraph(metadata.get('account_name', ''), cover_value_style),
                    ],
                    [
                        Paragraph('Number', cover_label_style),
                        Paragraph(metadata.get('account_number', ''), cover_value_style),
                    ],
                    [
                        Paragraph('Platform', cover_label_style),
                        Paragraph((metadata.get('platform') or '').upper(), cover_value_style),
                    ],
                ], colWidths=[22 * mm, 60 * mm],
                    style=TableStyle([
                        ('TEXTCOLOR', (0, 0), (-1, -1), C_BRAND_LIGHT),
                        ('TEXTCOLOR', (1, 0), (1, -1), C_WHITE),
                        ('TOPPADDING', (0, 0), (-1, -1), 1.5),
                        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
                        ('LEFTPADDING', (0, 0), (-1, -1), 0),
                    ]))],
            ], colWidths=[CONTENT_W * 0.65]),
            Table([
                [Paragraph('Opening Balance', cover_label_style)],
                [Paragraph(
                    naira(float(metadata.get('opening_balance', 0))),
                    style(
                        'ob',
                        fontName=FONT_BOLD,
                        fontSize=13,
                        textColor=C_WHITE,
                        leading=16,
                    ),
                )],
                [Spacer(1, 2 * mm)],
                [Paragraph('Closing Balance', cover_label_style)],
                [Paragraph(
                    naira(float(metadata.get('closing_balance', 0))),
                    style(
                        'cb',
                        fontName=FONT_BOLD,
                        fontSize=16,
                        textColor=C_WHITE,
                        leading=20,
                    ),
                )],
                [Spacer(1, 2 * mm)],
                [Table([[Paragraph(
                    recon_label,
                    style(
                        'rb',
                        fontName=FONT_BOLD,
                        fontSize=8,
                        textColor=C_WHITE,
                        alignment=TA_CENTER,
                    ),
                )]],
                    colWidths=[50 * mm],
                    style=TableStyle([
                        ('BACKGROUND', (0, 0), (-1, -1), recon_colour),
                        ('TOPPADDING', (0, 0), (-1, -1), 5),
                        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
                        ('ROUNDEDCORNERS', [4, 4, 4, 4]),
                    ]))],
            ], colWidths=[CONTENT_W * 0.35]),
        ],
    ]

    cover_table = Table(cover_data, colWidths=[CONTENT_W * 0.65, CONTENT_W * 0.35])
    cover_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), C_BRAND_DARK),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 14 * mm),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10 * mm),
        ('LEFTPADDING', (0, 0), (0, -1), 0),
        ('RIGHTPADDING', (-1, 0), (-1, -1), 0),
    ]))

    elements.append(cover_table)
    elements.append(Spacer(1, 5 * mm))
    return elements


def _build_kpi_row(cash_flow: Dict, metadata: Dict) -> List:
    '''
    Builds five KPI cards in a single row:
    Net Operating | Total Income | Total Expenses | Gambling Net | Unresolved
    '''
    operating = cash_flow.get('operating', {})
    gambling = cash_flow.get('gambling', {})
    unresolved = cash_flow.get('unresolved', {})

    net_op = float(operating.get('net_operating', 0))
    tot_income = float(operating.get('total_income', 0))
    tot_expense = float(operating.get('total_expenses', 0))
    gamb_net = float(gambling.get('net_position', 0))
    unres_count = int(unresolved.get('count', 0))
    unres_amt = (
        float(unresolved.get('total_credits', 0)) +
        float(unresolved.get('total_debits', 0))
    )

    card_w = (CONTENT_W - 4 * mm) / 5

    def card(label, value_str, bg, fg):
        return Table([
            [Paragraph(label, style(
                'kl',
                fontName=FONT_BASE,
                fontSize=7,
                textColor=fg,
                leading=9,
                opacity=0.75,
            ))],
            [Paragraph(value_str, style(
                'kv',
                fontName=FONT_BOLD,
                fontSize=11,
                textColor=fg,
                leading=14,
            ))],
        ], colWidths=[card_w - 2 * mm],
            style=TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), bg),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('LEFTPADDING', (0, 0), (-1, -1), 8),
                ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                ('BOX', (0, 0), (-1, -1), 0.5, C_NEUTRAL_300),
                ('ROWBACKGROUNDS', (0, 0), (-1, -1), [bg, bg]),
            ]))

    net_bg = C_INCOME_BG if net_op >= 0 else C_EXPENSE_BG
    net_fg = C_INCOME_FG if net_op >= 0 else C_EXPENSE_FG
    gamb_bg = C_GAMBLING_BG
    gamb_fg = C_GAMBLING_FG

    cards = [
        card('Net Operating Position', naira(net_op, show_sign=True), net_bg, net_fg),
        card('Total Receipts (P&L)', naira(tot_income), C_INCOME_BG, C_INCOME_FG),
        card('Total Payments (P&L)', naira(tot_expense), C_EXPENSE_BG, C_EXPENSE_FG),
        card('Gambling Net', naira(gamb_net, show_sign=True), gamb_bg, gamb_fg),
        card(
            f'Unresolved ({unres_count})',
            naira(unres_amt),
            colors.HexColor('#FFFBEB'),
            colors.HexColor('#92400E'),
        ),
    ]

    row_table = Table(
        [cards],
        colWidths=[card_w] * 5,
        spaceBefore=0,
    )
    row_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
    ]))

    return [row_table, Spacer(1, 5 * mm)]


def _chart_to_rl_image(fig, width_mm: float, height_mm: float) -> RLImage:
    '''Renders a matplotlib figure to a ReportLab Image object.'''
    if not CHARTS_AVAILABLE:
        return None

    buf = io.BytesIO()
    fig.savefig(
        buf,
        format='png',
        dpi=150,
        bbox_inches='tight',
        facecolor='white',
        edgecolor='none',
    )
    plt.close(fig)
    buf.seek(0)
    return RLImage(buf, width=width_mm * mm, height=height_mm * mm)


def _build_cashflow_chart(cash_flow: Dict, width_mm: float = 170, height_mm: float = 65) -> Optional[RLImage]:
    '''Monthly cash flow bar chart: income vs expenses per month.'''
    if not CHARTS_AVAILABLE:
        return None

    monthly = cash_flow.get('dashboard_summary', {}).get('monthly_breakdown', [])
    if not monthly:
        return None

    months = [m['month'] for m in monthly]
    income = [m.get('income', 0) for m in monthly]
    expenses = [abs(m.get('expenses', 0)) for m in monthly]

    if not months or max(income + expenses) == 0:
        return None

    x = np.arange(len(months))
    width = 0.38

    fig, ax = plt.subplots(figsize=(width_mm / 25.4, height_mm / 25.4))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('#F8FAFC')

    ax.bar(x - width / 2, income, width, label='Receipts', color='#22C55E', alpha=0.85, zorder=3)
    ax.bar(x + width / 2, expenses, width, label='Payments', color='#EF4444', alpha=0.85, zorder=3)

    ax.set_xticks(x)
    ax.set_xticklabels([m[-5:] for m in months], fontsize=7.5, color='#475569')
    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _: f'₦{v / 1000:.0f}K' if v >= 1000 else f'₦{v:.0f}')
    )
    ax.tick_params(axis='y', labelsize=7.5, colors='#475569')
    ax.spines[['top', 'right']].set_visible(False)
    ax.spines[['left', 'bottom']].set_color('#CBD5E1')
    ax.grid(axis='y', linestyle='--', linewidth=0.4, color='#E2E8F0', zorder=0)
    ax.legend(fontsize=7.5, frameon=False)
    ax.set_title('Monthly Cash Flow', fontsize=9, fontweight='bold', color='#1E293B', pad=8)

    fig.tight_layout(pad=0.5)
    return _chart_to_rl_image(fig, width_mm, height_mm)


def _build_expense_chart(cash_flow: Dict, width_mm: float = 82, height_mm: float = 75) -> Optional[RLImage]:
    '''Horizontal bar chart of expense categories sorted by amount.'''
    if not CHARTS_AVAILABLE:
        return None

    expense_breakdown = cash_flow.get('operating', {}).get('expense_breakdown', {})
    if not expense_breakdown:
        return None

    items = sorted(
        expense_breakdown.items(),
        key=lambda x: x[1].get('total', 0),
        reverse=True,
    )[:8]
    if not items:
        return None

    labels = [k[:22] for k, _ in items]
    values = [v.get('total', 0) for _, v in items]

    fig, ax = plt.subplots(figsize=(width_mm / 25.4, height_mm / 25.4))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('#F8FAFC')

    palette = [
        '#EF4444',
        '#F97316',
        '#EAB308',
        '#84CC16',
        '#06B6D4',
        '#6366F1',
        '#EC4899',
        '#78716C',
    ]

    ax.barh(labels[::-1], values[::-1], color=palette[:len(items)], alpha=0.85, height=0.6)

    ax.xaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _: f'₦{v / 1000:.0f}K' if v >= 1000 else f'₦{v:.0f}')
    )
    ax.tick_params(axis='both', labelsize=7, colors='#475569')
    ax.spines[['top', 'right', 'left']].set_visible(False)
    ax.spines['bottom'].set_color('#CBD5E1')
    ax.grid(axis='x', linestyle='--', linewidth=0.4, color='#E2E8F0', zorder=0)
    ax.set_title('Expense Breakdown', fontsize=8.5, fontweight='bold', color='#1E293B', pad=6)

    fig.tight_layout(pad=0.4)
    return _chart_to_rl_image(fig, width_mm, height_mm)


def _build_income_chart(cash_flow: Dict, width_mm: float = 82, height_mm: float = 75) -> Optional[RLImage]:
    '''Donut chart of income categories.'''
    if not CHARTS_AVAILABLE:
        return None

    income_breakdown = cash_flow.get('operating', {}).get('income_breakdown', {})
    if not income_breakdown:
        return None

    items = [
        (k, v.get('total', 0))
        for k, v in income_breakdown.items()
        if v.get('total', 0) > 0
    ]
    if not items:
        return None

    labels = [k[:18] for k, _ in items]
    values = [v for _, v in items]

    palette = [
        '#2563EB',
        '#22C55E',
        '#F59E0B',
        '#EF4444',
        '#8B5CF6',
        '#06B6D4',
        '#EC4899',
        '#14B8A6',
    ]

    fig, ax = plt.subplots(figsize=(width_mm / 25.4, height_mm / 25.4))
    fig.patch.set_facecolor('white')

    wedges, texts, autotexts = ax.pie(
        values,
        labels=None,
        autopct=lambda p: f'{p:.0f}%' if p > 6 else '',
        pctdistance=0.78,
        colors=palette[:len(items)],
        startangle=90,
        wedgeprops=dict(width=0.52, edgecolor='white', linewidth=1.2),
    )
    for at in autotexts:
        at.set_fontsize(6.5)
        at.set_color('white')
        at.set_fontweight('bold')

    ax.text(
        0,
        0,
        'Income',
        ha='center',
        va='center',
        fontsize=7.5,
        fontweight='bold',
        color='#1E293B',
    )

    legend_labels = [f'{label}  ₦{values[i] / 1000:.0f}K' for i, label in enumerate(labels)]
    ax.legend(
        wedges,
        legend_labels,
        loc='lower center',
        bbox_to_anchor=(0.5, -0.15),
        ncol=2,
        fontsize=6,
        frameon=False,
    )

    ax.set_title('Income Sources', fontsize=8.5, fontweight='bold', color='#1E293B', pad=4)
    fig.tight_layout(pad=0.3)
    return _chart_to_rl_image(fig, width_mm, height_mm)


def _build_gambling_chart(gambling: Dict, width_mm: float = 82, height_mm: float = 55) -> Optional[RLImage]:
    '''Stacked bar: total staked vs returned.'''
    if not CHARTS_AVAILABLE:
        return None

    staked = float(gambling.get('total_staked', 0))
    returned = float(gambling.get('total_returned', 0))

    if staked == 0:
        return None

    net_loss = staked - returned

    fig, ax = plt.subplots(figsize=(width_mm / 25.4, height_mm / 25.4))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('#FFF7ED')

    ax.bar(['Staked'], [staked], color='#F97316', alpha=0.85, width=0.5, label='Staked', zorder=3)
    ax.bar(['Returned'], [returned], color='#22C55E', alpha=0.85, width=0.5, label='Returned', zorder=3)

    ax.annotate(
        f'Net loss:\n₦{net_loss:,.0f}',
        xy=(0.5, max(staked, returned) * 0.7),
        ha='center',
        fontsize=7,
        color='#B91C1C',
        fontweight='bold',
    )

    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _: f'₦{v / 1000:.0f}K' if v >= 1000 else f'₦{v:.0f}')
    )
    ax.tick_params(labelsize=7.5, colors='#475569')
    ax.spines[['top', 'right']].set_visible(False)
    ax.grid(axis='y', linestyle='--', linewidth=0.4, color='#E2E8F0', zorder=0)
    ax.legend(fontsize=7, frameon=False)
    ax.set_title('Gambling Activity', fontsize=8.5, fontweight='bold', color='#1E293B', pad=6)

    fig.tight_layout(pad=0.4)
    return _chart_to_rl_image(fig, width_mm, height_mm)


def _styled_table(
    data: list,
    col_widths: list,
    header_bg=C_BRAND_DARK,
    zebra=True,
    has_total_row=False,
) -> Table:
    '''
    Builds a styled table with a branded header, zebra rows,
    optional total row, and subtle borders.
    '''
    t = Table(data, colWidths=col_widths, repeatRows=1)

    style_cmds = [
        ('BACKGROUND', (0, 0), (-1, 0), header_bg),
        ('TEXTCOLOR', (0, 0), (-1, 0), C_WHITE),
        ('FONTNAME', (0, 0), (-1, 0), FONT_BOLD),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('TOPPADDING', (0, 0), (-1, 0), 6),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 7),
        ('RIGHTPADDING', (0, 0), (-1, -1), 7),
        ('TOPPADDING', (0, 1), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 4),
        ('BOX', (0, 0), (-1, -1), 0.5, C_NEUTRAL_300),
        ('LINEBELOW', (0, 0), (-1, 0), 0.5, C_BRAND_MID),
        ('INNERGRID', (0, 1), (-1, -1), 0.25, C_NEUTRAL_300),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTNAME', (0, 1), (-1, -1), FONT_BASE),
        ('FONTSIZE', (0, 1), (-1, -1), 7.5),
        ('TEXTCOLOR', (0, 1), (-1, -1), C_NEUTRAL_700),
    ]

    if zebra:
        for i in range(1, len(data)):
            if i % 2 == 0:
                style_cmds.append(('BACKGROUND', (0, i), (-1, i), C_NEUTRAL_100))

    if has_total_row and len(data) > 1:
        last = len(data) - 1
        style_cmds += [
            ('BACKGROUND', (0, last), (-1, last), C_BRAND_LIGHT),
            ('FONTNAME', (0, last), (-1, last), FONT_BOLD),
            ('LINEABOVE', (0, last), (-1, last), 1.0, C_BRAND_MID),
            ('TEXTCOLOR', (0, last), (-1, last), C_BRAND_DARK),
        ]

    t.setStyle(TableStyle(style_cmds))
    return t


def _build_breakdown_tables(cash_flow: Dict) -> List:
    '''Income and expense breakdown side by side.'''
    elements = []
    operating = cash_flow.get('operating', {})

    income_data = [[
        Paragraph('Income Category', S_TABLE_HDR),
        Paragraph('Txns', S_TABLE_HDR),
        Paragraph('Amount', S_TABLE_HDR),
    ]]
    income_total = 0.0
    for subgroup, data in operating.get('income_breakdown', {}).items():
        amt = float(data.get('total', 0))
        income_total += amt
        income_data.append([
            Paragraph(subgroup, S_TABLE_CELL),
            Paragraph(str(data.get('count', 0)), S_TABLE_CELL),
            Paragraph(naira(amt), S_TABLE_CELL_R),
        ])
    income_data.append([
        Paragraph('Total', S_TABLE_TOTAL),
        Paragraph('', S_TABLE_TOTAL),
        Paragraph(naira(income_total), S_TABLE_TOTAL_R),
    ])

    expense_data = [[
        Paragraph('Expense Category', S_TABLE_HDR),
        Paragraph('Txns', S_TABLE_HDR),
        Paragraph('Amount', S_TABLE_HDR),
    ]]
    expense_total = 0.0
    for subgroup, data in operating.get('expense_breakdown', {}).items():
        amt = float(data.get('total', 0))
        expense_total += amt
        expense_data.append([
            Paragraph(subgroup, S_TABLE_CELL),
            Paragraph(str(data.get('count', 0)), S_TABLE_CELL),
            Paragraph(naira(amt), S_TABLE_CELL_R),
        ])
    expense_data.append([
        Paragraph('Total', S_TABLE_TOTAL),
        Paragraph('', S_TABLE_TOTAL),
        Paragraph(naira(expense_total), S_TABLE_TOTAL_R),
    ])

    half_w = (CONTENT_W - 5 * mm) / 2
    col_w = [half_w * 0.6, half_w * 0.15, half_w * 0.25]

    combined = Table(
        [[
            _styled_table(income_data, col_w, header_bg=C_INCOME_FG, has_total_row=True),
            _styled_table(expense_data, col_w, header_bg=C_EXPENSE_FG, has_total_row=True),
        ]],
        colWidths=[half_w, half_w],
        spaceBefore=2 * mm,
    )
    combined.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('COLPADDING', (0, 0), (0, -1), 3),
    ]))

    elements.append(combined)
    return elements


def _build_unresolved_table(unresolved: Dict) -> List:
    '''
    Renders all unresolved transactions without truncation.
    Large amounts get red background.
    '''
    elements = []
    txns = unresolved.get('transactions', [])

    if not txns:
        return elements

    total_credits = float(unresolved.get('total_credits', 0))
    total_debits = float(unresolved.get('total_debits', 0))
    count = len(txns)

    warning_text = (
        f'{count} transactions totalling {naira(total_credits + total_debits)} '
        f'require classification before this report can be used for financial decisions.'
    )
    warn_table = Table(
        [[Paragraph(
            warning_text,
            style(
                'warn',
                fontName=FONT_BOLD,
                fontSize=8,
                textColor=colors.HexColor('#92400E'),
                leading=11,
            ),
        )]],
        colWidths=[CONTENT_W],
    )
    warn_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#FEF3C7')),
        ('BOX', (0, 0), (-1, -1), 1.0, colors.HexColor('#D97706')),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
    ]))
    elements.append(warn_table)
    elements.append(Spacer(1, 3 * mm))

    large_threshold = 20_000
    col_w = [28 * mm, 90 * mm, 22 * mm, 22 * mm]

    data = [[
        Paragraph('Date', S_TABLE_HDR),
        Paragraph('Description', S_TABLE_HDR),
        Paragraph('Credit', S_TABLE_HDR),
        Paragraph('Debit', S_TABLE_HDR),
    ]]

    for txn in txns:
        credit = float(txn.get('credit', 0) or 0)
        debit = float(txn.get('debit', 0) or 0)
        date_str = (txn.get('date') or txn.get('trans_date') or '')[:10]
        desc = txn.get('description', '') or txn.get('description_raw', '') or ''

        data.append([
            Paragraph(date_str, style('ur_date', fontName=FONT_BASE, fontSize=7, leading=10)),
            Paragraph(
                desc[:120],
                style('ur_desc', fontName=FONT_BASE, fontSize=7, leading=10, textColor=C_NEUTRAL_700),
            ),
            Paragraph(
                naira(credit) if credit > 0 else '-',
                style('ur_credit', fontName=FONT_BASE, fontSize=7, leading=10, textColor=C_INCOME_FG, alignment=TA_RIGHT),
            ),
            Paragraph(
                naira(debit) if debit > 0 else '-',
                style('ur_debit', fontName=FONT_BASE, fontSize=7, leading=10, textColor=C_EXPENSE_FG, alignment=TA_RIGHT),
            ),
        ])

    t_table = _styled_table(data, col_w, has_total_row=False)

    override_cmds = []
    for i, txn in enumerate(txns, start=1):
        credit = float(txn.get('credit', 0) or 0)
        debit = float(txn.get('debit', 0) or 0)
        amount = max(credit, debit)
        if amount >= large_threshold:
            override_cmds.append(('BACKGROUND', (0, i), (-1, i), C_LARGE_AMOUNT))
        elif i % 2 == 1:
            override_cmds.append(('BACKGROUND', (0, i), (-1, i), C_UNRESOLVED))
    t_table.setStyle(TableStyle(override_cmds))

    elements.append(t_table)

    totals_data = [[
        Paragraph('', S_TABLE_TOTAL),
        Paragraph(f'Total ({count} transactions)', S_TABLE_TOTAL),
        Paragraph(naira(total_credits), S_TABLE_TOTAL_R),
        Paragraph(naira(total_debits), S_TABLE_TOTAL_R),
    ]]
    totals_table = Table(totals_data, colWidths=col_w)
    totals_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), C_BRAND_LIGHT),
        ('FONTNAME', (0, 0), (-1, -1), FONT_BOLD),
        ('LINEABOVE', (0, 0), (-1, 0), 1.0, C_BRAND_MID),
        ('BOX', (0, 0), (-1, -1), 0.5, C_NEUTRAL_300),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 7),
        ('RIGHTPADDING', (0, 0), (-1, -1), 7),
    ]))
    elements.append(totals_table)

    return elements


def build_cash_flow_statement(transactions: List[Dict], metadata: Dict, reconciliation: Dict) -> Dict:
    income_pnl = []
    expense_pnl = []
    gambling_stakes = []
    gambling_returns = []
    cash_withdrawals = []
    self_transfers = []
    loans_received = []
    loans_repaid = []
    community_funds = []
    reversals = []
    unresolved = []
    savings_in = []
    savings_out = []
    owner_contributions = []
    owner_drawings = []

    for transaction in transactions:
        accounting_category = transaction.get('accounting_category')

        if transaction.get('in_pnl') is True and transaction.get('pnl_side') == 'income':
            income_pnl.append(transaction)
        elif transaction.get('in_pnl') is True and transaction.get('pnl_side') == 'expense':
            expense_pnl.append(transaction)
        elif accounting_category == 'expense_gambling_stake':
            gambling_stakes.append(transaction)
        elif accounting_category == 'income_gambling_return':
            gambling_returns.append(transaction)
        elif accounting_category == 'excluded_cash_withdrawal':
            cash_withdrawals.append(transaction)
        elif accounting_category == 'excluded_self_transfer':
            self_transfers.append(transaction)
        elif accounting_category == 'income_loan_received':
            loans_received.append(transaction)
        elif accounting_category == 'expense_loan_repayment':
            loans_repaid.append(transaction)
        elif accounting_category == 'income_community_collection':
            community_funds.append(transaction)
        elif accounting_category == 'income_reversal':
            reversals.append(transaction)
        elif (
            accounting_category in ('unresolved_needs_review', 'review_transfer_in', 'review_transfer_out')
            and transaction.get('requires_user_review')
        ):
            unresolved.append(transaction)
        elif accounting_category == 'income_savings_withdrawal':
            savings_in.append(transaction)
        elif accounting_category == 'expense_savings_deposit':
            savings_out.append(transaction)
        elif accounting_category == 'financing_owner_contribution':
            owner_contributions.append(transaction)
        elif accounting_category == 'financing_owner_drawing':
            owner_drawings.append(transaction)

    income_by_subgroup = defaultdict(lambda: {'total': 0.0, 'count': 0})
    for transaction in income_pnl:
        subgroup = transaction.get('category_subgroup')
        income_by_subgroup[subgroup]['total'] += transaction.get('credit', 0.00)
        income_by_subgroup[subgroup]['count'] += 1

    expense_by_subgroup = defaultdict(lambda: {'total': 0.0, 'count': 0})
    for transaction in expense_pnl:
        subgroup = transaction.get('category_subgroup')
        expense_by_subgroup[subgroup]['total'] += transaction.get('debit', 0.00)
        expense_by_subgroup[subgroup]['count'] += 1

    income_by_subgroup = {
        subgroup: {'total': round(values['total'], 2), 'count': values['count']}
        for subgroup, values in income_by_subgroup.items()
    }
    expense_by_subgroup = {
        subgroup: {'total': round(values['total'], 2), 'count': values['count']}
        for subgroup, values in expense_by_subgroup.items()
    }

    total_staked = sum(t.get('debit', 0.00) for t in gambling_stakes)
    total_returned = sum(t.get('credit', 0.00) for t in gambling_returns)
    net_gambling = total_returned - total_staked

    total_loans_received = sum(t.get('credit', 0.00) for t in loans_received)
    total_loans_repaid = sum(t.get('debit', 0.00) for t in loans_repaid)
    total_community_funds = sum(t.get('credit', 0.00) for t in community_funds)
    total_savings_in = sum(t.get('credit', 0.00) for t in savings_in)
    total_savings_out = sum(t.get('debit', 0.00) for t in savings_out)
    total_owner_contributions = sum(t.get('credit', 0.00) for t in owner_contributions)
    total_owner_drawings = sum(t.get('debit', 0.00) for t in owner_drawings)
    cash_withdrawal_total = sum(t.get('debit', 0.00) for t in cash_withdrawals)

    unresolved_credits = sum(t.get('credit', 0.00) for t in unresolved)
    unresolved_debits = sum(t.get('debit', 0.00) for t in unresolved)

    total_income = sum(t.get('credit', 0.00) for t in income_pnl)
    total_expenses = sum(t.get('debit', 0.00) for t in expense_pnl)
    net_position = total_income - total_expenses
    tax_charge_breakdown = _build_tax_charge_breakdown(expense_pnl)

    return {
        'statement_type': 'Cash Flow Statement',
        'basis': 'Cash Basis',
        'basis_description': 'Cash-basis operating receipts and payments',
        'disclaimer': (
            'This analysis is based solely on cash transactions recorded '
            'in the provided bank statement and does not constitute a '
            'complete financial statement. Prepared on cash basis only.'
        ),
        'period': {
            'start': metadata.get('period_start'),
            'end': metadata.get('period_end'),
            'label': f"{metadata.get('period_start', 'N/A')} to {metadata.get('period_end', 'N/A')}"
        },
        'account': {
            'name': metadata.get('account_name'),
            'number': metadata.get('account_number'),
            'platform': metadata.get('platform'),
            'opening_balance': metadata.get('opening_balance', 0.00),
            'closing_balance': metadata.get('closing_balance', 0.00)
        },
        'operating': {
            'total_income': round(total_income, 2),
            'total_expenses': round(total_expenses, 2),
            'net_operating': round(net_position, 2),
            'operating_receipts': round(total_income, 2),
            'operating_payments': round(total_expenses, 2),
            'net_operating_cash_flow': round(net_position, 2),
            'receipts_label': 'Operating cash receipts',
            'payments_label': 'Operating cash payments',
            'income_breakdown': income_by_subgroup,
            'expense_breakdown': expense_by_subgroup,
        },
        'gambling': {
            'total_staked': round(total_staked, 2),
            'total_returned': round(total_returned, 2),
            'net_position': round(net_gambling, 2),
            'stake_count': len(gambling_stakes),
            'return_count': len(gambling_returns),
            'note': 'Net gambling loss' if net_gambling < 0 else 'Net gambling gain'
        },
        'liabilities': {
            'loans_received': round(total_loans_received, 2),
            'loans_repaid': round(total_loans_repaid, 2),
            'net_loan_position': round(total_loans_received - total_loans_repaid, 2),
            'loan_received_count': len(loans_received),
            'loan_repaid_count': len(loans_repaid),
            'community_funds_collected': round(total_community_funds, 2),
            'community_fund_count': len(community_funds)
        },
        'financing': {
            'loans_received': round(total_loans_received, 2),
            'loans_repaid': round(total_loans_repaid, 2),
            'net_financing_cash_flow': round(total_loans_received - total_loans_repaid, 2),
            'loan_received_count': len(loans_received),
            'loan_repaid_count': len(loans_repaid),
            'community_funds_collected': round(total_community_funds, 2),
            'community_fund_count': len(community_funds),
            'owner_contributions': round(total_owner_contributions, 2),
            'owner_drawings': round(total_owner_drawings, 2),
            'net_owner_financing': round(total_owner_contributions - total_owner_drawings, 2),
            'owner_contribution_count': len(owner_contributions),
            'owner_drawing_count': len(owner_drawings),
            'owner_transaction_count': len(owner_contributions) + len(owner_drawings),
            'note': 'Loan and custodial fund movements are financing/liability cash flows, not operating receipts or payments'
        },
        'investing': {
            'savings_deposited': round(total_savings_out, 2),
            'savings_withdrawn': round(total_savings_in, 2),
            'net_savings_movement': round(total_savings_in - total_savings_out, 2),
            'savings_deposit_count': len(savings_out),
            'savings_withdrawal_count': len(savings_in),
            'note': 'Savings and wallet movements are internal cash movements unless separately reviewed'
        },
        'excluded': {
            'cash_withdrawals': round(cash_withdrawal_total, 2),
            'cash_withdrawal_count': len(cash_withdrawals),
            'self_transfers': round(sum(t.get('credit', 0.00) + t.get('debit', 0.00) for t in self_transfers), 2),
            'self_transfer_count': len(self_transfers),
            'savings_deposited': round(total_savings_out, 2),
            'savings_deposit_count': len(savings_out),
            'savings_withdrawn': round(total_savings_in, 2),
            'savings_withdrawal_count': len(savings_in),
            'reversals_total': round(sum(t.get('credit', 0.00) + t.get('debit', 0.00) for t in reversals), 2),
            'reversal_count': len(reversals),
            'note': 'These items are excluded from operating receipts/payments analysis'
        },
        'cash_use_review': {
            'total_cash_withdrawn': round(cash_withdrawal_total, 2),
            'count': len(cash_withdrawals),
            'transactions': [
                {
                    'date': t.get('trans_date'),
                    'description': t.get('description_raw', '')[:100],
                    'debit': t.get('debit', 0.00),
                    'source_index': t.get('source_index'),
                    'note': 'Cash destination unknown - review use of withdrawn cash'
                }
                for t in cash_withdrawals
            ],
            'note': 'POS withdrawals are not expenses until cash use is supported and categorized'
        },
        'tax_charge_breakdown': tax_charge_breakdown,
        'unresolved': {
            'total_credits': round(unresolved_credits, 2),
            'total_debits': round(unresolved_debits, 2),
            'count': len(unresolved),
            'requires_review_count': sum(1 for t in unresolved if t.get('requires_user_review')),
            'transactions': [
                {
                    'date': t.get('trans_date', t.get('date', ''))[:19],
                    'description': t.get('description_raw', t.get('description', ''))[:200],
                    'credit': float(t.get('credit', 0) or 0),
                    'debit': float(t.get('debit', 0) or 0),
                    'note': t.get('classification_note', ''),
                    'transaction_id': t.get('transaction_id', ''),
                    'counterparty': t.get('counterparty_name', ''),
                    'confidence': t.get('confidence', ''),
                }
                for t in unresolved
            ],
            'warning': (
                f'₦{unresolved_credits + unresolved_debits:,.2f} in transactions '
                f'could not be confirmed for operating classification. Review these before using this '
                f'report for financial decisions.'
            ) if unresolved else None
        },
        'review_queue_summary': {
            'count': sum(1 for t in transactions if t.get('requires_user_review')),
            'pending': sum(1 for t in transactions if t.get('review_status') == 'pending'),
            'reviewed': sum(1 for t in transactions if t.get('review_status') == 'reviewed'),
            'material_threshold': 20000.00,
        },
        'reconciliation': {
            'status': reconciliation.get('overall_status'),
            'closing_balance_verified': reconciliation.get('closing_balance_reconciles'),
            'detail': reconciliation.get('status_detail')
        },
        'transaction_counts': {
            'total': len(transactions),
            'in_pnl': len(income_pnl) + len(expense_pnl),
            'excluded': len(cash_withdrawals) + len(self_transfers),
            'unresolved': len(unresolved),
            'gambling': len(gambling_stakes) + len(gambling_returns),
            'liabilities': len(loans_received) + len(loans_repaid) + len(community_funds),
            'savings': len(savings_in) + len(savings_out),
            'reversals': len(reversals),
            'owner_financing': len(owner_contributions) + len(owner_drawings)
        },
        'generated_at': datetime.utcnow().isoformat()
    }


def _build_tax_charge_breakdown(expense_transactions):
    charge_categories = {
        'expense_bank_charges',
        'expense_bank_fees',
        'expense_tax_stamp_duty',
        'expense_tax_emtl',
        'expense_tax_vat',
        'expense_tax_wht',
        'expense_card_fees',
        'expense_sms_fees',
    }
    by_category = defaultdict(lambda: {'total': 0.0, 'count': 0})
    combined_charge_estimates = []
    vat_rate = 0.075

    for transaction in expense_transactions:
        category = transaction.get('accounting_category')
        if category not in charge_categories:
            continue

        label = transaction.get('category_display') or category
        amount = float(transaction.get('debit', 0.00) or 0.00)
        by_category[label]['total'] += amount
        by_category[label]['count'] += 1

        description = str(transaction.get('description_raw') or '').upper()
        if 'VAT' in description and category != 'expense_tax_vat' and amount > 0:
            estimated_vat = amount * vat_rate / (1 + vat_rate)
            combined_charge_estimates.append({
                'date': transaction.get('trans_date'),
                'description': transaction.get('description_raw', '')[:100],
                'gross_amount': round(amount, 2),
                'estimated_base_charge': round(amount - estimated_vat, 2),
                'estimated_vat': round(estimated_vat, 2),
                'note': 'Estimated split because narration combines base charge and VAT'
            })

    return {
        'vat_rate': vat_rate,
        'by_category': {
            category: {'total': round(data['total'], 2), 'count': data['count']}
            for category, data in by_category.items()
        },
        'combined_charge_estimates': combined_charge_estimates,
        'note': 'Combined charge/VAT splits are estimates unless bank provides separate line items'
    }


def build_dashboard_summary(cash_flow_report: Dict, transactions: List[Dict]) -> Dict:
    expense_breakdown = cash_flow_report['operating']['expense_breakdown']
    top_expenses = sorted(
        expense_breakdown.items(),
        key=lambda x: x[1]['total'],
        reverse=True
    )[:5]

    monthly_data = defaultdict(lambda: {'income': 0.0, 'expenses': 0.0})
    for transaction in transactions:
        if transaction.get('in_pnl') is not True:
            continue

        trans_date = str(transaction.get('trans_date') or '')
        if len(trans_date) < 7:
            continue

        month = trans_date[:7]
        if transaction.get('pnl_side') == 'income':
            monthly_data[month]['income'] += transaction.get('credit', 0.00)
        elif transaction.get('pnl_side') == 'expense':
            monthly_data[month]['expenses'] += transaction.get('debit', 0.00)

    recurring_payees = defaultdict(lambda: {'count': 0, 'total': 0.0})
    recurring_payers = defaultdict(lambda: {'count': 0, 'total': 0.0})
    for transaction in transactions:
        name = transaction.get('counterparty_name')
        if not name:
            continue

        debit = transaction.get('debit', 0.00)
        credit = transaction.get('credit', 0.00)
        if debit > 0:
            recurring_payees[name]['count'] += 1
            recurring_payees[name]['total'] += debit
        if credit > 0:
            recurring_payers[name]['count'] += 1
            recurring_payers[name]['total'] += credit

    recurring_payees = {
        name: data
        for name, data in recurring_payees.items()
        if data['count'] >= 3
    }
    recurring_payers = {
        name: data
        for name, data in recurring_payers.items()
        if data['count'] >= 3
    }

    return {
        'period': cash_flow_report['period'],
        'account': cash_flow_report['account'],

        'headline': {
            'total_income': cash_flow_report['operating']['total_income'],
            'total_expenses': cash_flow_report['operating']['total_expenses'],
            'net_position': cash_flow_report['operating']['net_operating'],
            'operating_receipts': cash_flow_report['operating']['operating_receipts'],
            'operating_payments': cash_flow_report['operating']['operating_payments'],
            'net_operating_cash_flow': cash_flow_report['operating']['net_operating_cash_flow'],
            'net_positive': cash_flow_report['operating']['net_operating'] >= 0,
            'cash_withdrawn': cash_flow_report['excluded']['cash_withdrawals'],
            'unresolved_count': cash_flow_report['unresolved']['count'],
            'unresolved_amount': (
                cash_flow_report['unresolved']['total_credits'] +
                cash_flow_report['unresolved']['total_debits']
            ),
            'gambling_net': cash_flow_report['gambling']['net_position'],
            'gambling_is_loss': cash_flow_report['gambling']['net_position'] < 0,
        },

        'top_expenses': [
            {
                'category': subgroup,
                'total': round(data['total'], 2),
                'count': data['count'],
                'average': round(data['total'] / data['count'], 2) if data['count'] > 0 else 0
            }
            for subgroup, data in top_expenses
        ],

        'monthly_breakdown': [
            {
                'month': month,
                'income': round(data['income'], 2),
                'expenses': round(data['expenses'], 2),
                'net': round(data['income'] - data['expenses'], 2)
            }
            for month, data in sorted(monthly_data.items())
        ],

        'recurring_payees': [
            {
                'name': name,
                'count': data['count'],
                'total_sent': round(data['total'], 2),
                'average': round(data['total'] / data['count'], 2)
            }
            for name, data in sorted(
                recurring_payees.items(),
                key=lambda x: x[1]['count'],
                reverse=True
            )[:5]
        ],

        'recurring_payers': [
            {
                'name': name,
                'count': data['count'],
                'total_received': round(data['total'], 2),
                'average': round(data['total'] / data['count'], 2)
            }
            for name, data in sorted(
                recurring_payers.items(),
                key=lambda x: x[1]['count'],
                reverse=True
            )[:5]
        ],

        'reconciliation_status': cash_flow_report['reconciliation']['status'],
        'generated_at': datetime.utcnow().isoformat(),
        'basis': 'Cash Basis',
        'disclaimer': cash_flow_report['disclaimer']
    }


def build_pdf_report(
    cash_flow_report: Dict,
    output_path: str,
    firm_name: str = '',
    firm_logo_path: str = '',
    *,
    output_dir: str | None = None,
) -> str:
    '''
    Generates a professional PDF report.

    Sections:
    1. Cover block
    2. KPI scorecard
    3. Monthly cash flow chart
    4. Income and expense charts
    5. Income and expense breakdown tables
    6. Gambling activity
    7. Excluded items
    8. All unresolved transactions
    9. Signature block
    10. Statement of limitations
    '''
    safe_output_path = _safe_pdf_output_path(output_path, output_dir)
    Path(safe_output_path).parent.mkdir(parents=True, exist_ok=True)

    metadata = cash_flow_report.get('account', {})
    gambling = cash_flow_report.get('gambling', {})
    liabilities = cash_flow_report.get('liabilities', {})
    excluded = cash_flow_report.get('excluded', {})
    unresolved = cash_flow_report.get('unresolved', {})
    reconciliation = cash_flow_report.get('reconciliation', {})
    period = cash_flow_report.get('period', {})

    meta_norm = {
        'account_name': metadata.get('name', ''),
        'account_number': metadata.get('number', ''),
        'platform': metadata.get('platform', ''),
        'opening_balance': metadata.get('opening_balance', 0),
        'closing_balance': metadata.get('closing_balance', 0),
        'period_start': period.get('start', ''),
        'period_end': period.get('end', ''),
    }
    recon_norm = {
        'overall_status': reconciliation.get('overall_status') or reconciliation.get('status') or 'UNKNOWN',
    }

    account_name = meta_norm['account_name']
    period_label = period.get('label') or f"{period.get('start', '')} to {period.get('end', '')}"

    doc = SimpleDocTemplate(
        str(safe_output_path),
        pagesize=A4,
        topMargin=MARGIN_T + 14 * mm,
        bottomMargin=MARGIN_B + 10 * mm,
        leftMargin=MARGIN_L,
        rightMargin=MARGIN_R,
        title=f'Financial Report - {account_name}',
        author=firm_name or 'BStatAnalysis',
        subject=f'Cash Basis Statement {period_label}',
    )

    page_fn = _make_page_template(
        firm_name=firm_name,
        account_name=f'{account_name} | {meta_norm["account_number"]}',
        period=period_label,
    )

    story = []

    story.extend(_build_cover_block(meta_norm, recon_norm))
    story.extend(_build_kpi_row(cash_flow_report, meta_norm))

    monthly_chart = _build_cashflow_chart(cash_flow_report)
    if monthly_chart:
        story.append(section_header('Monthly Cash Flow'))
        story.append(Spacer(1, 3 * mm))
        story.append(monthly_chart)
        story.append(Spacer(1, 5 * mm))

    income_chart = _build_income_chart(cash_flow_report)
    expense_chart = _build_expense_chart(cash_flow_report)
    if income_chart or expense_chart:
        story.append(section_header('Income and Expense Analysis'))
        story.append(Spacer(1, 3 * mm))
        chart_row = Table(
            [[
                income_chart if income_chart else Spacer(1, 1),
                expense_chart if expense_chart else Spacer(1, 1),
            ]],
            colWidths=[CONTENT_W * 0.49, CONTENT_W * 0.49],
        )
        chart_row.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 2),
            ('RIGHTPADDING', (0, 0), (-1, -1), 2),
        ]))
        story.append(chart_row)
        story.append(Spacer(1, 4 * mm))

    story.extend(_build_breakdown_tables(cash_flow_report))
    story.append(Spacer(1, 5 * mm))

    total_staked = float(gambling.get('total_staked', 0) or 0)
    if total_staked > 0:
        story.append(section_header('Gambling Activity'))
        story.append(Spacer(1, 3 * mm))

        gamb_chart = _build_gambling_chart(gambling)
        net_pos = float(gambling.get('net_position', 0) or 0)
        total_returned = float(gambling.get('total_returned', 0) or 0)
        ret_rate = float(
            gambling.get(
                'return_rate_pct',
                total_returned / total_staked * 100 if total_staked > 0 else 0,
            ) or 0
        )

        gamb_summary = [
            ['Metric', 'Value'],
            ['Total Staked', naira(total_staked)],
            ['Total Returned', naira(total_returned)],
            ['Net Position', naira(net_pos, show_sign=True)],
            ['Return Rate', f'{ret_rate:.1f}%'],
            ['Stakes', str(gambling.get('stake_count', 0))],
            ['Returns', str(gambling.get('return_count', 0))],
        ]
        gamb_table = _styled_table(
            [
                [
                    Paragraph(row[0], S_TABLE_HDR if i == 0 else S_TABLE_CELL),
                    Paragraph(row[1], S_TABLE_HDR if i == 0 else (S_AMOUNT_NEG if i == 3 else S_TABLE_CELL_R)),
                ]
                for i, row in enumerate(gamb_summary)
            ],
            [65 * mm, 55 * mm],
        )

        if gamb_chart:
            gamb_row = Table([[gamb_table, gamb_chart]], colWidths=[CONTENT_W * 0.45, CONTENT_W * 0.55])
            gamb_row.setStyle(TableStyle([
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('LEFTPADDING', (0, 0), (-1, -1), 0),
                ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ]))
            story.append(gamb_row)
        else:
            story.append(gamb_table)

        story.append(Paragraph(
            'Gambling transactions are excluded from P&L. Net position shows actual financial impact.',
            S_SMALL,
        ))
        story.append(Spacer(1, 5 * mm))

    story.append(section_header('Items Excluded from P&L Analysis'))
    story.append(Spacer(1, 3 * mm))
    excluded_rows = [
        [
            Paragraph('Item', S_TABLE_HDR),
            Paragraph('Count', S_TABLE_HDR),
            Paragraph('Amount', S_TABLE_HDR),
            Paragraph('Note', S_TABLE_HDR),
        ],
        [
            Paragraph('POS Cash Withdrawals', S_TABLE_CELL),
            Paragraph(str(excluded.get('cash_withdrawal_count', 0)), S_TABLE_CELL),
            Paragraph(naira(float(excluded.get('cash_withdrawals', 0) or 0)), S_TABLE_CELL_R),
            Paragraph('Cash destination unknown', S_TABLE_CELL),
        ],
        [
            Paragraph('Internal Transfers', S_TABLE_CELL),
            Paragraph(str(excluded.get('self_transfer_count', 0)), S_TABLE_CELL),
            Paragraph(naira(float(excluded.get('self_transfers', 0) or 0)), S_TABLE_CELL_R),
            Paragraph('Own-account movements', S_TABLE_CELL),
        ],
        [
            Paragraph('Transaction Reversals', S_TABLE_CELL),
            Paragraph(str(excluded.get('reversal_count', 0)), S_TABLE_CELL),
            Paragraph(naira(float(excluded.get('reversals_total', 0) or 0)), S_TABLE_CELL_R),
            Paragraph('Failed/reversed transactions', S_TABLE_CELL),
        ],
        [
            Paragraph('Loans Received', S_TABLE_CELL),
            Paragraph('-', S_TABLE_CELL),
            Paragraph(naira(float(liabilities.get('loans_received', 0) or 0)), S_TABLE_CELL_R),
            Paragraph('Liability - not income', S_TABLE_CELL),
        ],
        [
            Paragraph('Community Funds', S_TABLE_CELL),
            Paragraph(str(liabilities.get('community_fund_count', 0)), S_TABLE_CELL),
            Paragraph(naira(float(liabilities.get('community_funds_collected', 0) or 0)), S_TABLE_CELL_R),
            Paragraph('Held on behalf of others', S_TABLE_CELL),
        ],
    ]
    story.append(_styled_table(excluded_rows, [65 * mm, 20 * mm, 40 * mm, 45 * mm]))
    story.append(Spacer(1, 5 * mm))

    if unresolved.get('count', 0) > 0:
        story.append(section_header(
            f'Transactions Requiring Review ({unresolved.get("count", 0)})',
            'All transactions are shown - review every item before using this report',
        ))
        story.append(Spacer(1, 3 * mm))
        story.extend(_build_unresolved_table(unresolved))
        story.append(Spacer(1, 5 * mm))

    story.append(Spacer(1, 8 * mm))
    sig_data = [[
        Table([
            [Paragraph('Prepared by', S_SMALL)],
            [HRFlowable(width=50 * mm, thickness=0.5, color=C_NEUTRAL_300)],
            [Paragraph(firm_name or 'Name / Firm', S_BODY)],
            [Paragraph('Signature / Stamp', S_SMALL)],
        ], colWidths=[CONTENT_W / 3 - 4 * mm]),
        Table([
            [Paragraph('Date', S_SMALL)],
            [HRFlowable(width=50 * mm, thickness=0.5, color=C_NEUTRAL_300)],
            [Paragraph(datetime.now(timezone.utc).strftime('%d %B %Y'), S_BODY)],
            [Paragraph('Date of Preparation', S_SMALL)],
        ], colWidths=[CONTENT_W / 3 - 4 * mm]),
        Table([
            [Paragraph('Client Acknowledgement', S_SMALL)],
            [HRFlowable(width=50 * mm, thickness=0.5, color=C_NEUTRAL_300)],
            [Paragraph('', S_BODY)],
            [Paragraph('Signature / Date', S_SMALL)],
        ], colWidths=[CONTENT_W / 3 - 4 * mm]),
    ]]
    sig_table = Table(sig_data, colWidths=[CONTENT_W / 3] * 3)
    sig_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2),
    ]))
    story.append(sig_table)

    story.append(Spacer(1, 6 * mm))
    disclaimer_text = (
        'STATEMENT OF LIMITATIONS: This report was prepared on a cash basis using transaction '
        'data extracted from the bank statement provided. It does not constitute a complete '
        'financial statement, audit, tax advice, or compliance report. Classification accuracy '
        'depends on the quality of transaction narrations. Unresolved transactions must be '
        'reviewed and classified before this report is relied upon for any financial, legal, '
        'or tax purpose. Prepared by BStatAnalysis - an automated analysis tool.'
    )
    disc_table = Table([[Paragraph(disclaimer_text, S_DISCLAIMER)]], colWidths=[CONTENT_W])
    disc_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), C_NEUTRAL_100),
        ('BOX', (0, 0), (-1, -1), 0.5, C_NEUTRAL_300),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(disc_table)

    doc.build(story, onFirstPage=page_fn, onLaterPages=page_fn)

    return str(safe_output_path)


def _safe_pdf_output_path(output_path: str, output_dir: str | None = None) -> Path:
    base_dir = Path(
        output_dir
        or os.environ.get('STATEMENT_PARSER_OUTPUT_DIR')
        or 'output'
    ).resolve()
    raw_path = Path(output_path)

    if raw_path.is_absolute():
        candidate = raw_path.resolve()
    else:
        candidate = (Path.cwd() / raw_path).resolve()
        if not _is_relative_to(candidate, base_dir):
            candidate = (base_dir / raw_path).resolve()

    if not _is_relative_to(candidate, base_dir):
        raise ValueError(f'Refusing to write PDF report outside output directory: {candidate}')
    return candidate


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _render_pdf_report(cash_flow_report: Dict, output_path: str) -> str:
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    def safe_text(value, max_length=None):
        text = str(value if value is not None else 'N/A')
        text = ''.join(char if char >= ' ' else ' ' for char in text)
        text = ' '.join(text.split())
        if max_length is not None:
            text = text[:max_length]
        return escape(text)

    def plain_text(value, max_length=None):
        text = str(value if value is not None else 'N/A')
        text = ''.join(char if char >= ' ' else ' ' for char in text)
        text = ' '.join(text.split())
        if max_length is not None:
            text = text[:max_length]
        return text

    def money(value):
        return f"₦{float(value or 0.0):,.2f}"

    def amount_paragraph(value):
        numeric = float(value or 0.0)
        color = '#006400' if numeric >= 0 else '#8B0000'
        return Paragraph(
            f'<font color="{color}">{money(numeric)}</font>',
            styles['Right']
        )

    def section_title(title):
        return Table(
            [[Paragraph(title, styles['SectionTitle'])]],
            colWidths=[170 * mm],
            style=[
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#4A4A4A')),
                ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
                ('BOX', (0, 0), (-1, -1), 0.25, colors.HexColor('#4A4A4A')),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ]
        )

    def styled_table(rows, col_widths, total_row_index=None):
        table = Table(rows, colWidths=col_widths, hAlign='LEFT')
        table_style = [
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A4A4A')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#D8D8D8')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]
        for row_index in range(1, len(rows)):
            if row_index % 2 == 0:
                table_style.append(('BACKGROUND', (0, row_index), (-1, row_index), colors.HexColor('#F7F7F7')))
        if total_row_index is not None:
            table_style.extend([
                ('FONTNAME', (0, total_row_index), (-1, total_row_index), 'Helvetica-Bold'),
                ('BACKGROUND', (0, total_row_index), (-1, total_row_index), colors.HexColor('#EAEAEA')),
            ])
        table.setStyle(TableStyle(table_style))
        return table

    def page_header(canvas, doc):
        account = cash_flow_report.get('account', {})
        account_name = plain_text(account.get('name') or 'N/A', 80)
        account_number = plain_text(account.get('number') or 'N/A', 40)
        disclaimer = 'This is not a complete financial statement'

        canvas.saveState()
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(colors.HexColor('#333333'))
        canvas.drawString(20 * mm, A4[1] - 12 * mm, f'{account_name} | {account_number}')
        canvas.drawRightString(A4[0] - 20 * mm, A4[1] - 12 * mm, 'CASH BASIS STATEMENT — NOT A COMPLETE FINANCIAL STATEMENT')
        canvas.setStrokeColor(colors.HexColor('#D8D8D8'))
        canvas.line(20 * mm, A4[1] - 15 * mm, A4[0] - 20 * mm, A4[1] - 15 * mm)

        canvas.setFont('Helvetica', 7)
        canvas.drawString(20 * mm, 12 * mm, disclaimer)
        canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f'Page {doc.page}')
        canvas.restoreState()

    base_styles = getSampleStyleSheet()
    styles = {
        'Title': ParagraphStyle(
            'ReportTitle',
            parent=base_styles['Title'],
            fontName='Helvetica-Bold',
            fontSize=14,
            leading=18,
            alignment=TA_CENTER,
            textColor=colors.HexColor('#222222'),
        ),
        'Subtitle': ParagraphStyle(
            'ReportSubtitle',
            parent=base_styles['Normal'],
            fontName='Helvetica',
            fontSize=10,
            leading=13,
            alignment=TA_CENTER,
            textColor=colors.HexColor('#555555'),
        ),
        'Body': ParagraphStyle(
            'ReportBody',
            parent=base_styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            leading=12,
            alignment=TA_LEFT,
        ),
        'Right': ParagraphStyle(
            'ReportRight',
            parent=base_styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            leading=12,
            alignment=TA_RIGHT,
        ),
        'SectionTitle': ParagraphStyle(
            'ReportSectionTitle',
            parent=base_styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=11,
            leading=13,
            textColor=colors.white,
        ),
        'Small': ParagraphStyle(
            'ReportSmall',
            parent=base_styles['Normal'],
            fontName='Helvetica',
            fontSize=8,
            leading=10,
            alignment=TA_LEFT,
        ),
    }

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )
    story = []

    period = cash_flow_report.get('period', {})
    account = cash_flow_report.get('account', {})
    operating = cash_flow_report.get('operating', {})
    gambling = cash_flow_report.get('gambling', {})
    excluded = cash_flow_report.get('excluded', {})
    unresolved = cash_flow_report.get('unresolved', {})
    liabilities = cash_flow_report.get('liabilities', {})
    financing = cash_flow_report.get('financing', {})
    investing = cash_flow_report.get('investing', {})
    cash_use_review = cash_flow_report.get('cash_use_review', {})
    tax_charge_breakdown = cash_flow_report.get('tax_charge_breakdown', {})
    reconciliation = cash_flow_report.get('reconciliation', {})

    status = reconciliation.get('status') or 'UNKNOWN'
    status_color = colors.HexColor('#0B6B2B') if status == 'PASS' else colors.HexColor('#8B0000')
    cover_rows = [
        [Paragraph('CASH-BASIS STATEMENT ANALYSIS', styles['Title'])],
        [Paragraph(f"Cash Basis - {safe_text(period.get('label'), 80)}", styles['Subtitle'])],
        [Spacer(1, 6)],
        [Paragraph(f"<b>Account:</b> {safe_text(account.get('name'), 100)}", styles['Body'])],
        [Paragraph(f"<b>Account Number:</b> {safe_text(account.get('number'), 50)}", styles['Body'])],
        [Paragraph(f"<b>Platform:</b> {safe_text(account.get('platform'), 40)}", styles['Body'])],
        [Spacer(1, 4)],
        [Table(
            [[
                Paragraph(f"<b>Opening Balance</b><br/>{money(account.get('opening_balance', 0.00))}", styles['Body']),
                Paragraph(f"<b>Closing Balance</b><br/>{money(account.get('closing_balance', 0.00))}", styles['Body']),
                Paragraph(f'<font color="white"><b>{safe_text(status, 40)}</b></font>', styles['Body']),
            ]],
            colWidths=[55 * mm, 55 * mm, 45 * mm],
            style=[
                ('BACKGROUND', (0, 0), (1, 0), colors.white),
                ('BACKGROUND', (2, 0), (2, 0), status_color),
                ('BOX', (0, 0), (-1, -1), 0.25, colors.HexColor('#CCCCCC')),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ]
        )],
    ]
    cover = Table(
        cover_rows,
        colWidths=[170 * mm],
        style=[
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F2F2F2')),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#D8D8D8')),
            ('LEFTPADDING', (0, 0), (-1, -1), 10),
            ('RIGHTPADDING', (0, 0), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]
    )
    story.append(cover)
    story.append(Spacer(1, 10))

    story.append(section_title('HEADLINE SUMMARY'))
    unresolved_amount = unresolved.get('total_credits', 0.00) + unresolved.get('total_debits', 0.00)
    headline_rows = [
        ['Metric', 'Amount'],
        ['Operating Cash Receipts', amount_paragraph(operating.get('total_income', 0.00))],
        ['Operating Cash Payments', amount_paragraph(operating.get('total_expenses', 0.00))],
        ['Net Operating Cash Position', amount_paragraph(operating.get('net_operating', 0.00))],
        ['Net Gambling Position', amount_paragraph(gambling.get('net_position', 0.00))],
        ['Total POS Cash Withdrawn', amount_paragraph(excluded.get('cash_withdrawals', 0.00))],
        ['Unresolved Transactions', f"{unresolved.get('count', 0)} items / {money(unresolved_amount)}"],
        ['Review Queue', f"{cash_flow_report.get('review_queue_summary', {}).get('count', 0)} items"],
    ]
    story.append(styled_table(headline_rows, [95 * mm, 75 * mm]))
    story.append(Spacer(1, 10))

    story.append(section_title('OPERATING RECEIPTS ANALYSIS'))
    income_rows = [['Category', 'Transactions', 'Amount']]
    for subgroup, data in operating.get('income_breakdown', {}).items():
        income_rows.append([subgroup, data.get('count', 0), money(data.get('total', 0.00))])
    income_rows.append(['Total', '', money(operating.get('total_income', 0.00))])
    story.append(styled_table(income_rows, [80 * mm, 35 * mm, 55 * mm], total_row_index=len(income_rows) - 1))
    story.append(Spacer(1, 10))

    story.append(section_title('OPERATING PAYMENTS ANALYSIS'))
    expense_rows = [['Category', 'Transactions', 'Amount']]
    for subgroup, data in operating.get('expense_breakdown', {}).items():
        expense_rows.append([subgroup, data.get('count', 0), money(data.get('total', 0.00))])
    expense_rows.append(['Total', '', money(operating.get('total_expenses', 0.00))])
    story.append(styled_table(expense_rows, [80 * mm, 35 * mm, 55 * mm], total_row_index=len(expense_rows) - 1))
    story.append(Spacer(1, 10))

    tax_rows = [['Charge / Tax Type', 'Transactions', 'Amount']]
    for label, data in tax_charge_breakdown.get('by_category', {}).items():
        tax_rows.append([label, data.get('count', 0), money(data.get('total', 0.00))])
    if len(tax_rows) > 1:
        story.append(section_title('TAX AND BANK CHARGE ANALYSIS'))
        story.append(styled_table(tax_rows, [80 * mm, 35 * mm, 55 * mm]))
        combined_count = len(tax_charge_breakdown.get('combined_charge_estimates', []))
        if combined_count:
            story.append(Spacer(1, 4))
            story.append(Paragraph(f'{combined_count} combined charge/VAT lines include estimated VAT splits for review.', styles['Small']))
        story.append(Spacer(1, 10))

    if gambling.get('total_staked', 0.00) > 0:
        gambling_box = Table(
            [[
                Paragraph(
                    '<b>GAMBLING ACTIVITY</b><br/>'
                    f"Total Staked: {money(gambling.get('total_staked', 0.00))}<br/>"
                    f"Total Returned: {money(gambling.get('total_returned', 0.00))}<br/>"
                    f"Net Position: {money(gambling.get('net_position', 0.00))}<br/>"
                    'Gambling transactions are excluded from operating receipts/payments and shown separately',
                    styles['Body']
                )
            ]],
            colWidths=[170 * mm],
            style=[
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F2F2F2')),
                ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#D8D8D8')),
                ('LEFTPADDING', (0, 0), (-1, -1), 8),
                ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ]
        )
        story.append(gambling_box)
        story.append(Spacer(1, 10))

    story.append(section_title('FINANCING AND INTERNAL CASH MOVEMENTS'))
    financing_rows = [
        ['Item', 'Count', 'Amount'],
        ['Loans Received', financing.get('loan_received_count', 0), money(financing.get('loans_received', 0.00))],
        ['Loans Repaid', financing.get('loan_repaid_count', 0), money(financing.get('loans_repaid', 0.00))],
        ['Community Funds Collected', financing.get('community_fund_count', 0), money(financing.get('community_funds_collected', 0.00))],
        ['Owner Contributions', financing.get('owner_contribution_count', 0), money(financing.get('owner_contributions', 0.00))],
        ['Owner Drawings', financing.get('owner_drawing_count', 0), money(financing.get('owner_drawings', 0.00))],
        ['Savings Deposited', investing.get('savings_deposit_count', 0), money(investing.get('savings_deposited', 0.00))],
        ['Savings Withdrawn', investing.get('savings_withdrawal_count', 0), money(investing.get('savings_withdrawn', 0.00))],
    ]
    story.append(styled_table(financing_rows, [90 * mm, 30 * mm, 50 * mm]))
    story.append(Spacer(1, 10))

    story.append(section_title('ITEMS EXCLUDED FROM ANALYSIS'))
    loan_count = liabilities.get('loan_received_count', 0) + liabilities.get('loan_repaid_count', 0)
    loan_amount = liabilities.get('loans_received', 0.00) + liabilities.get('loans_repaid', 0.00)
    excluded_rows = [
        ['Item', 'Count', 'Amount'],
        ['POS Cash Withdrawals', excluded.get('cash_withdrawal_count', 0), money(excluded.get('cash_withdrawals', 0.00))],
        ['Internal Transfers', excluded.get('self_transfer_count', 0), money(excluded.get('self_transfers', 0.00))],
        ['Transaction Reversals', excluded.get('reversal_count', 0), money(excluded.get('reversals_total', 0.00))],
        ['Loan Transactions', loan_count, money(loan_amount)],
        ['Community Funds', liabilities.get('community_fund_count', 0), money(liabilities.get('community_funds_collected', 0.00))],
    ]
    story.append(styled_table(excluded_rows, [90 * mm, 30 * mm, 50 * mm]))
    story.append(Spacer(1, 4))
    story.append(Paragraph('These items are excluded because they do not represent confirmed operating receipts or payments.', styles['Small']))
    story.append(Spacer(1, 10))

    if cash_use_review.get('count', 0) > 0:
        cash_box = Table(
            [[
                Paragraph(
                    '<b>CASH USE REVIEW</b><br/>'
                    f"POS cash withdrawn: {money(cash_use_review.get('total_cash_withdrawn', 0.00))} "
                    f"across {cash_use_review.get('count', 0)} withdrawals.<br/>"
                    'These withdrawals are not expenses until the cash use is supported and categorized.',
                    styles['Body']
                )
            ]],
            colWidths=[170 * mm],
            style=[
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F2F2F2')),
                ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#D8D8D8')),
                ('LEFTPADDING', (0, 0), (-1, -1), 8),
                ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ]
        )
        story.append(cash_box)
        story.append(Spacer(1, 10))

    if unresolved.get('count', 0) > 0:
        warning_box = Table(
            [[
                Paragraph(
                    f"<b>TRANSACTIONS REQUIRING YOUR REVIEW</b><br/>{safe_text(unresolved.get('warning') or '', 300)}",
                    styles['Body']
                )
            ]],
            colWidths=[170 * mm],
            style=[
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#FFF3CD')),
                ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#E0A800')),
                ('LEFTPADDING', (0, 0), (-1, -1), 8),
                ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ]
        )
        story.append(warning_box)
        story.append(Spacer(1, 6))

        unresolved_transactions = unresolved.get('transactions', [])
        unresolved_rows = [['Date', 'Description', 'Credit', 'Debit']]
        for transaction in unresolved_transactions[:20]:
            unresolved_rows.append([
                transaction.get('date') or '',
                Paragraph(safe_text(transaction.get('description') or '', 120), styles['Small']),
                money(transaction.get('credit', 0.00)),
                money(transaction.get('debit', 0.00)),
            ])
        story.append(styled_table(unresolved_rows, [30 * mm, 80 * mm, 30 * mm, 30 * mm]))
        if len(unresolved_transactions) > 20:
            story.append(Spacer(1, 4))
            story.append(Paragraph(f"and {len(unresolved_transactions) - 20} more...", styles['Small']))
        story.append(Spacer(1, 10))

    final_disclaimer = (
        'This report was generated automatically from the provided bank statement. '
        'It is based on cash transactions only and does not constitute a complete '
        'financial statement, audit, or tax advice. Classification accuracy depends '
        'on transaction narration quality. Unclassified transactions require manual '
        'review before this report is used for any financial decisions.'
    )
    disclaimer_box = Table(
        [[Paragraph(final_disclaimer, styles['Small'])]],
        colWidths=[170 * mm],
        style=[
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F2F2F2')),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#D8D8D8')),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]
    )
    story.append(disclaimer_box)

    doc.build(story, onFirstPage=page_header, onLaterPages=page_header)
    return output_path
