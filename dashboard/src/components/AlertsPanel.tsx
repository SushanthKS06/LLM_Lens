/* dashboard/src/components/AlertsPanel.tsx */
/* Alert configuration panel */
/* Dependencies: react */

import { useState } from 'react'
import { Bell, Plus, Trash2 } from 'lucide-react'

interface AlertsPanelProps {
  projectId: string
}

interface Alert {
  id: string
  metric: string
  threshold: number
  channel: string
  is_active: boolean
}

const mockAlerts: Alert[] = [
  { id: '1', metric: 'cost_spike', threshold: 100, channel: 'slack', is_active: true },
  { id: '2', metric: 'error_rate', threshold: 5, channel: 'email', is_active: true },
]

const metricLabels: Record<string, string> = {
  cost_spike: 'Cost Spike',
  error_rate: 'Error Rate',
  quality_drop: 'Quality Drop',
  latency_p99: 'P99 Latency',
}

export default function AlertsPanel({ projectId }: AlertsPanelProps) {
  const [alerts, setAlerts] = useState<Alert[]>(mockAlerts)

  return (
    <div className="bg-white rounded-xl p-6 shadow-sm border border-gray-100">
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-2">
          <Bell className="w-5 h-5 text-gray-600" />
          <h3 className="text-lg font-semibold">Alert Configurations</h3>
        </div>
        <button className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700">
          <Plus className="w-4 h-4" />
          Add Alert
        </button>
      </div>
      <div className="space-y-4">
        {alerts.map(alert => (
          <div key={alert.id} className="flex items-center justify-between p-4 border border-gray-200 rounded-lg">
            <div>
              <p className="font-medium">{metricLabels[alert.metric]}</p>
              <p className="text-sm text-gray-500">
                Threshold: {alert.threshold} • Channel: {alert.channel}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <span className={`px-2 py-1 rounded text-xs font-medium ${alert.is_active ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
                {alert.is_active ? 'Active' : 'Inactive'}
              </span>
              <button className="p-2 text-gray-400 hover:text-red-500">
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
