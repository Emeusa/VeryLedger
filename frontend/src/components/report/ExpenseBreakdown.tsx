import type { CategoryBreakdown } from '@/lib/types/report'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatNaira } from '@/lib/utils/currency'

interface BreakdownRow {
  category: string
  count: number
  total: number
}

function rowsFromBreakdown(breakdown: CategoryBreakdown): BreakdownRow[] {
  return Object.entries(breakdown)
    .map(([category, value]) => ({ category, count: value.count, total: value.total }))
    .sort((a, b) => b.total - a.total)
}

export function ExpenseBreakdown({ breakdown }: { breakdown: CategoryBreakdown }) {
  const rows = rowsFromBreakdown(breakdown)
  const total = rows.reduce((sum, row) => sum + row.total, 0)
  const max = rows[0]?.total || 1

  return (
    <section className="overflow-hidden rounded-lg border border-slate-300/70 bg-card">
      <div className="border-b border-slate-300/70 bg-slate-100/60 px-4 py-3">
        <h2 className="text-base font-semibold text-slate-950">Expense breakdown</h2>
      </div>
      <div className="p-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Category</TableHead>
              <TableHead>Count</TableHead>
              <TableHead className="text-right">Total</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row, index) => (
              <TableRow key={row.category} className={index === 0 ? 'bg-red-50/60' : undefined}>
                <TableCell>
                  <div className="space-y-2">
                    <span className="font-medium text-slate-900">
                      {row.category}
                      {index === 0 && <span className="ml-2 text-xs text-red-700">Top expense</span>}
                    </span>
                    <div className="h-2 rounded-full bg-slate-100">
                      <div
                        className="h-2 rounded-full bg-red-500"
                        style={{ width: `${Math.max((row.total / max) * 100, 5)}%` }}
                      />
                    </div>
                  </div>
                </TableCell>
                <TableCell>{row.count.toLocaleString()}</TableCell>
                <TableCell className="text-right font-medium text-red-700">{formatNaira(row.total)}</TableCell>
              </TableRow>
            ))}
            <TableRow className="bg-red-50/80 font-semibold">
              <TableCell>Total expenses</TableCell>
              <TableCell>{rows.reduce((sum, row) => sum + row.count, 0).toLocaleString()}</TableCell>
              <TableCell className="text-right text-red-800">{formatNaira(total)}</TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </section>
  )
}
