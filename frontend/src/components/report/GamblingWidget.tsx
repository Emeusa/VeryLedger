import { AlertTriangle } from 'lucide-react'
import type { CashFlowStatement } from '@/lib/types/report'
import { cn } from '@/lib/utils/classNames'
import { formatNaira } from '@/lib/utils/currency'

type Gambling = CashFlowStatement['gambling']

export function GamblingWidget({ gambling }: { gambling: Gambling }) {
  if (gambling.total_staked <= 0) return null

  const netGain = gambling.net_position >= 0
  const significantLoss = gambling.net_position < -50_000

  return (
    <section className="overflow-hidden rounded-lg border border-slate-300/70 bg-card">
      <div className="border-b border-slate-300/70 bg-slate-100/60 px-4 py-3">
        <h2 className="text-base font-semibold text-slate-950">Gambling activity</h2>
      </div>
      <div className="space-y-5 p-4">
        <div className="grid gap-4 md:grid-cols-3">
          <div className="rounded-lg bg-red-50/80 p-4">
            <p className="text-sm text-red-700">Total staked</p>
            <p className="mt-1 text-xl font-semibold text-red-900">{formatNaira(gambling.total_staked)}</p>
            <p className="mt-1 text-xs text-red-700">{gambling.stake_count.toLocaleString()} stakes</p>
          </div>
          <div className="rounded-lg bg-green-50/80 p-4">
            <p className="text-sm text-green-700">Total returned</p>
            <p className="mt-1 text-xl font-semibold text-green-900">{formatNaira(gambling.total_returned)}</p>
            <p className="mt-1 text-xs text-green-700">{gambling.return_count.toLocaleString()} returns</p>
          </div>
          <div className={cn('rounded-lg p-4', netGain ? 'bg-green-50/80' : 'bg-red-50/80')}>
            <p className={cn('text-sm font-semibold', netGain ? 'text-green-700' : 'text-red-700')}>
              {netGain ? 'NET GAIN' : 'NET LOSS'}
            </p>
            <p className={cn('mt-1 text-xl font-semibold', netGain ? 'text-green-900' : 'text-red-900')}>
              {formatNaira(gambling.net_position, true)}
            </p>
          </div>
        </div>

        <p className="rounded-lg bg-slate-100/70 p-3 text-sm text-slate-600">
          These transactions are excluded from your main P&amp;L.
        </p>

        {significantLoss && (
          <div className="flex items-start gap-3 rounded-lg bg-amber-50/80 p-4 text-amber-800">
            <AlertTriangle className="mt-0.5 h-5 w-5" />
            <p className="text-sm">
              Gambling losses are materially affecting cash flow. Consider reviewing the frequency
              and size of these transactions.
            </p>
          </div>
        )}
      </div>
    </section>
  )
}
