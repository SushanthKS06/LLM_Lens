/* dashboard/src/components/LatencyChart.tsx */
/* Latency percentiles chart */
/* Dependencies: react, recharts */

import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts'

interface LatencyChartProps {
  projectId: string
}

const mockData = [
  { ts: 1716200000, p50: 890, p95: 3200, p99: 8100 },
  { ts: 1716200100, p50: 920, p95: 3400, p99: 8500 },
  { ts: 1716200200, p50: 850, p95: 3000, p99: 7800 },
  { ts: 1716200300, p50: 980, p95: 3600, p99: 9200 },
  { ts: 1716200400, p50: 910, p95: 3300, p99: 8400 },
]

export default function LatencyChart({ projectId }: LatencyChartProps) {
  return (
    <div className="bg-white rounded-xl p-6 shadow-sm border border-gray-100">
      <h3 className="text-lg font-semibold mb-4">Latency Percentiles</h3>
      <ResponsiveContainer width="100%" height={300}>
        <AreaChart data={mockData}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
          <XAxis dataKey="ts" tickFormatter={(v: number) => new Date(v * 1000).toLocaleTimeString()} />
          <YAxis tickFormatter={(v: number) => `${v}ms`} />
          <Tooltip formatter={(value: number) => [`${value}ms`, '']} />
          <Legend />
          <Area type="monotone" dataKey="p50" stackId="1" stroke="#10B981" fill="#10B981" fillOpacity={0.3} name="P50" />
          <Area type="monotone" dataKey="p95" stackId="2" stroke="#3B82F6" fill="#3B82F6" fillOpacity={0.3} name="P95" />
          <Area type="monotone" dataKey="p99" stackId="3" stroke="#F59E0B" fill="#F59E0B" fillOpacity={0.3} name="P99" />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}
