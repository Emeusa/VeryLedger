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

export function HeadlineCards({ metrics }: { metrics: HeadlineMetrics }) {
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
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
      {cards.map(({ label, value, icon: Icon, className }) => (
        <Card key={label} className="rounded-lg border border-slate-200 bg-white">
          <CardContent className="flex items-center gap-4 p-5">
            <div className={cn('flex h-11 w-11 items-center justify-center rounded-lg', className)}>
              <Icon className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm text-slate-500">{label}</p>
              <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
