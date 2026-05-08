/* dashboard/src/components/LiveFeed.tsx */
/* Real-time event feed */
/* Dependencies: react */

import { useState, useEffect } from 'react'
import { Activity, AlertCircle } from 'lucide-react'

interface LiveFeedProps {
  projectId: string
}

interface Event {
  event_id: string
  model: string
  latency_ms: number
  cost_usd: number
  quality_score: number | null
  error_type: string | null
  created_at: string
}

const mockEvents: Event[] = [
  { event_id: '1', model: 'gpt-4o', latency_ms: 1200, cost_usd: 0.012, quality_score: 4.2, error_type: null, created_at: new Date().toISOString() },
  { event_id: '2', model: 'claude-3-5-sonnet', latency_ms: 890, cost_usd: 0.008, quality_score: 4.5, error_type: null, created_at: new Date().toISOString() },
  { event_id: '3', model: 'gpt-4o', latency_ms: 3400, cost_usd: 0.015, quality_score: 2.1, error_type: null, created_at: new Date().toISOString() },
]

export default function LiveFeed({ projectId }: LiveFeedProps) {
  const [events, setEvents] = useState<Event[]>(mockEvents)

  useEffect(() => {
    // In production, connect to WebSocket for real-time updates
    const interval = setInterval(() => {
      const newEvent: Event = {
        event_id: Date.now().toString(),
        model: ['gpt-4o', 'claude-3-5-sonnet', 'gemini-1.5-pro'][Math.floor(Math.random() * 3)],
        latency_ms: Math.floor(Math.random() * 3000) + 500,
        cost_usd: Math.random() * 0.02,
        quality_score: Math.random() > 0.3 ? Math.random() * 2 + 3 : null,
        error_type: Math.random() > 0.95 ? 'rate_limit' : null,
        created_at: new Date().toISOString(),
      }
      setEvents(prev => [newEvent, ...prev].slice(0, 50))
    }, 3000)
    return () => clearInterval(interval)
  }, [projectId])

  return (
    <div className="bg-white rounded-xl p-6 shadow-sm border border-gray-100">
      <div className="flex items-center gap-2 mb-4">
        <Activity className="w-5 h-5 text-green-600" />
        <h3 className="text-lg font-semibold">Live Events</h3>
      </div>
      <div className="space-y-2 max-h-80 overflow-y-auto">
        {events.map(event => (
          <div key={event.event_id} className="flex items-center justify-between py-2 border-b border-gray-100 last:border-0">
            <div className="flex items-center gap-3">
              <span className="text-sm font-mono text-gray-500">{event.event_id.slice(0, 8)}</span>
              <span className="text-sm font-medium">{event.model}</span>
              {event.error_type && (
                <AlertCircle className="w-4 h-4 text-red-500" />
              )}
            </div>
            <div className="flex items-center gap-4 text-sm">
              <span className="text-gray-600">{event.latency_ms}ms</span>
              <span className="text-green-600">${event.cost_usd.toFixed(4)}</span>
              {event.quality_score && (
                <span className={`font-medium ${event.quality_score >= 4 ? 'text-green-600' : event.quality_score >= 3 ? 'text-yellow-600' : 'text-red-600'}`}>
                  {event.quality_score.toFixed(1)}
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
