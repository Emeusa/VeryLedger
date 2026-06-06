export interface PeriodInfo {
  start: string
  end: string
  label: string
}

export interface AccountInfo {
  name: string
  number: string
  platform: string
  opening_balance: number
  closing_balance: number
}

export interface CategoryBreakdown {
  [subgroup: string]: {
    total: number
    count: number
  }
}

export interface CashFlowStatement {
  statement_type: string
  basis: string
  disclaimer: string
  period: PeriodInfo
  account: AccountInfo
  operating: {
    total_income: number
    total_expenses: number
    net_operating: number
    income_breakdown: CategoryBreakdown
    expense_breakdown: CategoryBreakdown
  }
  gambling: {
    total_staked: number
    total_returned: number
    net_position: number
    stake_count: number
    return_count: number
    note: string
  }
  liabilities: {
    loans_received: number
    loans_repaid: number
    net_loan_position: number
    community_funds_collected: number
    community_fund_count: number
  }
  excluded: {
    cash_withdrawals: number
    cash_withdrawal_count: number
    self_transfers: number
    self_transfer_count: number
    reversals_total: number
    reversal_count: number
    note: string
  }
  unresolved: {
    total_credits: number
    total_debits: number
    count: number
    transactions: Array<{
      transaction_id: string | null
      date: string
      description: string
      credit: number
      debit: number
      direction: 'credit' | 'debit' | 'unknown' | null
      transaction_type: string | null
      counterparty_name: string | null
      counterparty_bank: string | null
      counterparty_account: string | null
      accounting_category: string | null
      review_reason: string | null
      source_index: number | null
      note: string
    }>
    warning: string | null
  }
  reconciliation: {
    status: string
    closing_balance_verified: boolean
    detail: string
  }
  transaction_counts: {
    total: number
    in_pnl: number
    excluded: number
    unresolved: number
    gambling: number
    liabilities: number
  }
}

export interface MonthlyData {
  month: string
  income: number
  expenses: number
  net: number
}

export interface TopExpense {
  category: string
  total: number
  count: number
  average: number
}

export interface RecurringPayee {
  name: string
  count: number
  total_sent: number
  average: number
}

export interface DashboardSummary {
  period: PeriodInfo
  account: AccountInfo
  headline: {
    total_income: number
    total_expenses: number
    net_position: number
    net_positive: boolean
    cash_withdrawn: number
    unresolved_count: number
    unresolved_amount: number
    gambling_net: number
    gambling_is_loss: boolean
  }
  top_expenses: TopExpense[]
  monthly_breakdown: MonthlyData[]
  recurring_payees: RecurringPayee[]
  reconciliation_status: string
}

export interface FullReport {
  parser_version: string
  parsed_at: string
  source_file: string
  metadata: Record<string, unknown>
  transactions: import('./statement').Transaction[]
  reconciliation: Record<string, unknown>
  cash_flow_statement: CashFlowStatement
  dashboard_summary: DashboardSummary
  summary: {
    total_transactions: number
    classified: number
    unclassified: number
    classification_rate: number
    requires_review: number
  }
}
