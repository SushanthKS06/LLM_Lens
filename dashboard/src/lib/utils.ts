/* dashboard/src/lib/utils.ts */
/* Utility functions */

export function formatCost(usd: number): string {
  if (usd >= 1) return `$${usd.toFixed(2)}`
  if (usd >= 0.01) return `$${(usd * 100).toFixed(1)}¢`
  return `$${usd.toFixed(4)}`
}

export function formatLatency(ms: number): string {
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`
  return `${ms}ms`
}

export function formatTokens(n: number): string {
  if (n >= 1000000) return `${(n / 1000000).toFixed(1)}M`
  if (n >= 1000) return `${(n / 1000).toFixed(1)}K`
  return n.toString()
}

export function severityColor(s: string): string {
  const colors: Record<string, string> = {
    critical: '#EF4444',
    warning: '#F59E0B',
    info: '#3B82F6',
  }
  return colors[s] || '#6B7280'
}
