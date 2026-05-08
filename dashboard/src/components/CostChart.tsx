/* dashboard/src/components/CostChart.tsx */
/* Cost over time chart */
/* Dependencies: react, recharts */

import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts'

interface CostChartProps {
  projectId: string
}

const mockData = [
  { ts: 1716200000, value: 0.34, model: 'gpt-4o' },
  { ts: 1716200100, value: 0.45, model: 'gpt-4o' },
  { ts: 1716200200, value: 0.28, model: 'gpt-4o' },
  { ts: 1716200300, value: 0.52, model: 'gpt-4o' },
  { ts: 1716200400, value: 0.38, model: 'gpt-4o' },
]

export default function CostChart({ projectId }: CostChartProps) {
  return (
    <div className="bg-white rounded-xl p-6 shadow-sm border border-gray-100">
      <h3 className="text-lg font-semibold mb-4">Cost Over Time</h3>
      <ResponsiveContainer width="100%" height={300}>
        <LineChart data={mockData}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
          <XAxis dataKey="ts" tickFormatter={(v) => new Date(v * 1000).toLocaleTimeString()} />
          <YAxis tickFormatter={(v) => `$${v}`} />
          <Tooltip formatter={(value: number) => [`$${value.toFixed(2)}`, 'Cost']} />
          <Legend />
          <Line type="monotone" dataKey="value" stroke="#10B981" strokeWidth={2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
