/* dashboard/src/components/PromptTimeline.tsx */
/* Prompt version timeline */
/* Dependencies: react */

import { FileText, AlertTriangle } from 'lucide-react'

interface PromptTimelineProps {
  projectId: string
}

interface PromptVersion {
  id: string
  version_hash: string
  similarity_to_prev: number | null
  avg_quality_score: number | null
  created_at: string
}

const mockVersions: PromptVersion[] = [
  { id: '1', version_hash: 'abc123', similarity_to_prev: 0.92, avg_quality_score: 4.2, created_at: '2024-05-01' },
  { id: '2', version_hash: 'def456', similarity_to_prev: 0.78, avg_quality_score: 3.8, created_at: '2024-04-28' },
  { id: '3', version_hash: 'ghi789', similarity_to_prev: 0.95, avg_quality_score: 4.5, created_at: '2024-04-25' },
]

export default function PromptTimeline({ projectId }: PromptTimelineProps) {
  return (
    <div className="bg-white rounded-xl p-6 shadow-sm border border-gray-100">
      <div className="flex items-center gap-2 mb-6">
        <FileText className="w-5 h-5 text-gray-600" />
        <h3 className="text-lg font-semibold">Prompt Versions</h3>
      </div>
      <div className="relative">
        <div className="absolute left-4 top-0 bottom-0 w-0.5 bg-gray-200" />
        <div className="space-y-6">
          {mockVersions.map((version, idx) => (
            <div key={version.id} className="relative pl-10">
              <div className="absolute left-2.5 w-3 h-3 bg-blue-600 rounded-full border-2 border-white" />
              <div className="bg-gray-50 rounded-lg p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-mono text-sm text-gray-500">{version.version_hash}</p>
                    <p className="text-sm text-gray-400">{version.created_at}</p>
                  </div>
                  <div className="text-right">
                    {version.similarity_to_prev && version.similarity_to_prev < 0.85 && (
                      <div className="flex items-center gap-1 text-amber-600 text-sm mb-1">
                        <AlertTriangle className="w-4 h-4" />
                        <span>Significant change</span>
                      </div>
                    )}
                    {version.avg_quality_score && (
                      <span className="text-sm font-medium">Quality: {version.avg_quality_score.toFixed(1)}</span>
                    )}
                  </div>
                </div>
                {version.similarity_to_prev && (
                  <p className="text-sm text-gray-500 mt-2">
                    Similarity to previous: {(version.similarity_to_prev * 100).toFixed(0)}%
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
