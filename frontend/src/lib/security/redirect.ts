export function safeRelativeRedirect(
  value: string | null | undefined,
  fallback = '/dashboard'
) {
  const candidate = (value || '').trim()

  if (
    !candidate ||
    !candidate.startsWith('/') ||
    candidate.startsWith('//') ||
    candidate.startsWith('/\\') ||
    candidate.includes('\n') ||
    candidate.includes('\r')
  ) {
    return fallback
  }

  return candidate
}
