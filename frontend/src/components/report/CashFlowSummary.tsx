import { CheckCircle2, TrendingDown, TrendingUp, TriangleAlert } from 'lucide-react'
import type { CashFlowStatement } from '@/lib/types/report'
import { cn } from '@/lib/utils/classNames'
import { formatNaira } from '@/lib/utils/currency'

export function CashFlowSummary({ cashFlow }: { cashFlow: CashFlowStatement }) {
  const net = cashFlow.operating.net_operating
  const netPositive = net >= 0
  const reconciliationOk = cashFlow.reconciliation.closing_balance_verified

  return (
    <section className="overflow-hidden rounded-lg border border-slate-300/70 bg-card">
      <div className="border-b border-slate-300/70 bg-slate-100/60 px-4 py-3">
        <h2 className="text-base font-semibold text-slate-950">Cash flow summary</h2>
      </div>
      <div className="space-y-5 p-4">
        <div className="grid gap-4 lg:grid-cols-[1.05fr_1.95fr]">
          <div className="flex items-center gap-4 rounded-lg border border-slate-300/70 bg-slate-50/70 p-4">
            <div className={cn(
              'flex h-12 w-12 shrink-0 items-center justify-center rounded-lg',
              netPositive ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'
            )}>
              {netPositive ? <TrendingUp className="h-6 w-6" /> : <TrendingDown className="h-6 w-6" />}
            </div>
            <div className="min-w-0">
              <p className="text-sm font-medium text-slate-600">Net Operating Position</p>
              <p className={cn('mt-1 break-words text-3xl font-bold leading-tight', netPositive ? 'text-green-700' : 'text-red-700')}>
                {formatNaira(net, true)}
              </p>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg bg-green-50/80 p-4">
              <p className="text-sm text-green-700">Total Income</p>
              <p className="mt-1 text-xl font-semibold text-green-900">
                {formatNaira(cashFlow.operating.total_income)}
              </p>
            </div>
            <div className={cn('rounded-lg p-4', netPositive ? 'bg-green-50/80' : 'bg-red-50/80')}>
              <p className={cn('text-sm', netPositive ? 'text-green-700' : 'text-red-700')}>Net Position</p>
              <p className={cn('mt-1 text-xl font-semibold', netPositive ? 'text-green-900' : 'text-red-900')}>
                {formatNaira(net, true)}
              </p>
            </div>
            <div className="rounded-lg bg-red-50/80 p-4">
              <p className="text-sm text-red-700">Total Expenses</p>
              <p className="mt-1 text-xl font-semibold text-red-900">
                {formatNaira(cashFlow.operating.total_expenses)}
              </p>
            </div>
          </div>
        </div>

        <div className="grid gap-4 rounded-lg border border-slate-300/70 bg-slate-50/60 p-4 md:grid-cols-2">
          <div>
            <p className="text-sm text-slate-500">Opening balance</p>
            <p className="mt-1 font-semibold text-slate-900">{formatNaira(cashFlow.account.opening_balance)}</p>
          </div>
          <div>
            <p className="text-sm text-slate-500">Closing balance</p>
            <p className="mt-1 font-semibold text-slate-900">{formatNaira(cashFlow.account.closing_balance)}</p>
          </div>
        </div>

        <div className={cn(
          'flex items-start gap-3 rounded-lg p-4',
          reconciliationOk ? 'bg-green-50/80 text-green-800' : 'bg-amber-50/80 text-amber-800'
        )}>
          {reconciliationOk ? <CheckCircle2 className="mt-0.5 h-5 w-5" /> : <TriangleAlert className="mt-0.5 h-5 w-5" />}
          <div>
            <p className="font-medium">Reconciliation: {cashFlow.reconciliation.status}</p>
            <p className="mt-1 text-sm opacity-90">{cashFlow.reconciliation.detail}</p>
          </div>
        </div>
      </div>
    </section>
  )
}
