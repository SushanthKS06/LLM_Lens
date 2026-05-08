/* dashboard/src/components/MetricCards.tsx */
/* Real-time metric cards component */
/* Dependencies: react, @tanstack/react-query */

import { useQuery } from '@tanstack/react-query'
import { DollarSign, Clock, AlertTriangle, Star } from 'lucide-react'

interface MetricCardsProps {
  projectId: string
}

const mockData = {
  total_cost_usd: 127.45,
  total_requests: 8432,
  error_rate_pct: 2.3,
  avg_latency_ms: 1240,
  p99_latency_ms: 8100,
  avg_quality_score: 3.8,
  total_tokens_in: 1240000,
  total_tokens_out: 890000,
}

export default function MetricCards({ projectId }: MetricCardsProps) {
  // In production, use: const { data } = useQuery({ queryKey: ['metrics', projectId], queryFn: () => fetchMetrics(projectId) })
  const data = mockData

  const cards = [
    {
      label: 'Total Cost',
      value: `$${data.total_cost_usd.toFixed(2)}`,
      icon: DollarSign,
      color: 'text-green-600',
      bg: 'bg-green-50',
    },
    {
      label: 'P99 Latency',
      value: `${data.p99_latency_ms}ms`,
      icon: Clock,
      color: 'text-blue-600',
      bg: 'bg-blue-50',
    },
    {
      label: 'Error Rate',
      value: `${data.error_rate_pct}%`,
      icon: AlertTriangle,
      color: data.error_rate_pct > 5 ? 'text-red-600' : 'text-yellow-600',
      bg: data.error_rate_pct > 5 ? 'bg-red-50' : 'bg-yellow-50',
    },
    {
      label: 'Avg Quality',
      value: data.avg_quality_score?.toFixed(1) || 'N/A',
      icon: Star,
      color: 'text-purple-600',
      bg: 'bg-purple-50',
    },
  ]

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      {cards.map((card) => (
        <div key={card.label} className="bg-white rounded-xl p-6 shadow-sm border border-gray-100">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-gray-500">{card.label}</p>
              <p className="text-2xl font-bold mt-1">{card.value}</p>
            </div>
            <div className={`p-3 rounded-lg ${card.bg}`}>
              <card.icon className={`w-6 h-6 ${card.color}`} />
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}
