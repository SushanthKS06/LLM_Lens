/* dashboard/src/components/ClusterExplorer.tsx */
/* Failure cluster explorer */
/* Dependencies: react */

import { useState } from 'react'
import { AlertTriangle, XCircle, Info } from 'lucide-react'

interface ClusterExplorerProps {
  projectId: string
}

const mockClusters = [
  { cluster_id: 1, label: 'Safety refusals on geographic queries', failure_type: 'refusal', severity: 'warning', count: 47, avg_quality_score: 1.2 },
  { cluster_id: 2, label: 'JSON format hallucinations', failure_type: 'hallucination', severity: 'critical', count: 23, avg_quality_score: 1.0 },
  { cluster_id: 3, label: 'Off-topic responses', failure_type: 'off_topic', severity: 'info', count: 15, avg_quality_score: 2.5 },
]

const severityColors: Record<string, string> = {
  critical: 'bg-red-100 text-red-700',
  warning: 'bg-yellow-100 text-yellow-700',
  info: 'bg-blue-100 text-blue-700',
}

const severityIcons: Record<string, typeof AlertTriangle> = {
  critical: XCircle,
  warning: AlertTriangle,
  info: Info,
}

export default function ClusterExplorer({ projectId }: ClusterExplorerProps) {
  const [filter, setFilter] = useState<string | null>(null)

  const filteredClusters = filter 
    ? mockClusters.filter(c => c.severity === filter)
    : mockClusters

  return (
    <div className="bg-white rounded-xl p-6 shadow-sm border border-gray-100">
      <div className="flex items-center justify-between mb-6">
        <h3 className="text-lg font-semibold">Failure Clusters</h3>
        <div className="flex gap-2">
          {['critical', 'warning', 'info'].map(sev => (
            <button
              key={sev}
              onClick={() => setFilter(filter === sev ? null : sev)}
              className={`px-3 py-1 rounded-full text-sm font-medium ${filter === sev ? severityColors[sev] : 'bg-gray-100 text-gray-600'}`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>
      <div className="space-y-4">
        {filteredClusters.map(cluster => {
          const Icon = severityIcons[cluster.severity]
          return (
            <div key={cluster.cluster_id} className="border border-gray-200 rounded-lg p-4">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <Icon className={`w-5 h-5 ${cluster.severity === 'critical' ? 'text-red-500' : cluster.severity === 'warning' ? 'text-yellow-500' : 'text-blue-500'}`} />
                    <span className="font-medium">{cluster.label}</span>
                  </div>
                  <p className="text-sm text-gray-500 mt-1">{cluster.failure_type} • {cluster.count} events</p>
                </div>
                <span className={`px-2 py-1 rounded text-xs font-medium ${severityColors[cluster.severity]}`}>
                  {cluster.severity}
                </span>
              </div>
              <div className="mt-3 text-sm text-gray-600">
                Avg quality: {cluster.avg_quality_score?.toFixed(1)}/5
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
