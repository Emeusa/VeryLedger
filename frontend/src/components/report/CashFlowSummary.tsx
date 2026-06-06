import { CheckCircle2, TrendingDown, TrendingUp, TriangleAlert } from 'lucide-react'
import type { CashFlowStatement } from '@/lib/types/report'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils/classNames'
import { formatNaira } from '@/lib/utils/currency'

export function CashFlowSummary({ cashFlow }: { cashFlow: CashFlowStatement }) {
  const net = cashFlow.operating.net_operating
  const netPositive = net >= 0
  const reconciliationOk = cashFlow.reconciliation.closing_balance_verified

  return (
    <Card className="rounded-lg border border-slate-200 bg-white">
      <CardHeader>
        <CardTitle>Cash flow summary</CardTitle>
      </CardHeader>
      <CardContent className="space-y-6">
        <div className="text-center">
          <div className={cn(
            'mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-lg',
            netPositive ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'
          )}>
            {netPositive ? <TrendingUp className="h-7 w-7" /> : <TrendingDown className="h-7 w-7" />}
          </div>
          <p className="text-sm font-medium text-slate-500">Net Operating Position</p>
          <p className={cn('mt-2 text-4xl font-bold', netPositive ? 'text-green-700' : 'text-red-700')}>
            {formatNaira(net, true)}
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <div className="rounded-lg bg-green-50 p-4 text-center">
            <p className="text-sm text-green-700">Total Income</p>
            <p className="mt-1 text-xl font-semibold text-green-900">
              {formatNaira(cashFlow.operating.total_income)}
            </p>
          </div>
          <div className={cn('rounded-lg p-4 text-center', netPositive ? 'bg-green-50' : 'bg-red-50')}>
            <p className={cn('text-sm', netPositive ? 'text-green-700' : 'text-red-700')}>Net Position</p>
            <p className={cn('mt-1 text-xl font-semibold', netPositive ? 'text-green-900' : 'text-red-900')}>
              {formatNaira(net, true)}
            </p>
          </div>
          <div className="rounded-lg bg-red-50 p-4 text-center">
            <p className="text-sm text-red-700">Total Expenses</p>
            <p className="mt-1 text-xl font-semibold text-red-900">
              {formatNaira(cashFlow.operating.total_expenses)}
            </p>
          </div>
        </div>

        <div className="grid gap-4 rounded-lg border border-slate-200 p-4 md:grid-cols-2">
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
          reconciliationOk ? 'bg-green-50 text-green-800' : 'bg-amber-50 text-amber-800'
        )}>
          {reconciliationOk ? <CheckCircle2 className="mt-0.5 h-5 w-5" /> : <TriangleAlert className="mt-0.5 h-5 w-5" />}
          <div>
            <p className="font-medium">Reconciliation: {cashFlow.reconciliation.status}</p>
            <p className="mt-1 text-sm opacity-90">{cashFlow.reconciliation.detail}</p>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}
