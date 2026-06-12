import { AlertCircle, BarChart3, CalendarDays, TrendingDown, TrendingUp } from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import { cn } from '@/lib/utils/classNames'
import { formatNaira } from '@/lib/utils/currency'

export interface HeadlineMetrics {
  latestNetPosition: number
  completedStatements: number
  pendingReview: number
  uploadedThisMonth: number
}

export function HeadlineCards({
  metrics,
  compact = false,
}: {
  metrics: HeadlineMetrics
  compact?: boolean
}) {
  const netPositive = metrics.latestNetPosition >= 0
  const cards = [
    {
      label: 'Latest Net Position',
      value: formatNaira(metrics.latestNetPosition, true),
      icon: netPositive ? TrendingUp : TrendingDown,
      className: netPositive ? 'text-green-700 bg-green-50' : 'text-red-700 bg-red-50',
    },
    {
      label: 'Total Statements Analyzed',
      value: metrics.completedStatements.toLocaleString(),
      icon: BarChart3,
      className: 'text-blue-700 bg-blue-50',
    },
    {
      label: 'Pending Review',
      value: metrics.pendingReview.toLocaleString(),
      icon: AlertCircle,
      className: 'text-amber-700 bg-amber-50',
    },
    {
      label: 'This Month',
      value: metrics.uploadedThisMonth.toLocaleString(),
      icon: CalendarDays,
      className: 'text-slate-700 bg-slate-100',
    },
  ]

  return (
    <div className={cn(
      'grid min-w-0 gap-3',
      compact ? 'sm:grid-cols-2 md:grid-cols-4' : 'sm:grid-cols-2 xl:grid-cols-4 md:gap-4'
    )}>
      {cards.map(({ label, value, icon: Icon, className }) => (
        <Card key={label} className="min-w-0 border-slate-300/70 bg-card">
          <CardContent className={cn(
            'min-w-0',
            compact
              ? 'flex min-h-[82px] flex-col items-start gap-1.5 p-2.5 md:min-h-[88px]'
              : 'flex min-h-28 items-center gap-4 p-4 sm:p-5'
          )}>
            <div className={cn('flex shrink-0 items-center justify-center rounded-lg', compact ? 'h-7 w-7' : 'h-11 w-11', className)}>
              <Icon className={compact ? 'h-3.5 w-3.5' : 'h-5 w-5'} />
            </div>
            <div className="min-w-0 flex-1">
              <p className={cn(
                'break-words leading-snug text-slate-600 [overflow-wrap:anywhere]',
                compact ? 'text-[11px] md:text-xs' : 'truncate text-sm'
              )}>
                {label}
              </p>
              <p className={cn(
                'mt-1 max-w-full break-words font-semibold leading-tight text-slate-900 [overflow-wrap:anywhere]',
                compact ? 'text-[15px] sm:text-base xl:text-[17px]' : 'text-2xl'
              )}>
                {value}
              </p>
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
