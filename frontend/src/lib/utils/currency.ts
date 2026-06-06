export function formatNaira(amount: number, showSign = false): string {
  const formatted = new Intl.NumberFormat('en-NG', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Math.abs(amount))

  const sign = showSign && amount < 0 ? '-' : ''
  return `${sign}₦${formatted}`
}

export function formatCompact(amount: number): string {
  if (Math.abs(amount) >= 1_000_000) {
    return `₦${(amount / 1_000_000).toFixed(1)}M`
  }
  if (Math.abs(amount) >= 1_000) {
    return `₦${(amount / 1_000).toFixed(1)}K`
  }
  return formatNaira(amount)
}

export function isPositive(amount: number): boolean {
  return amount >= 0
}
