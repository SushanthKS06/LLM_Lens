/* dashboard/src/types/index.ts */
/* TypeScript type definitions */

export interface MetricsSummary {
  total_cost_usd: number
  total_requests: number
  error_rate_pct: number
  avg_latency_ms: number
  p50_latency_ms: number
  p95_latency_ms: number
  p99_latency_ms: number
  avg_quality_score: number | null
  total_tokens_in: number
  total_tokens_out: number
}

export interface TimeseriesPoint {
  ts: number
  value: number
}

export interface Cluster {
  cluster_id: number
  label: string
  failure_type: string
  severity: string
  count: number
  avg_quality_score: number | null
  sample_prompts: string[]
}

export interface Alert {
  id: string
  metric: string
  threshold: number
  window_minutes: number
  channel: string
  destination: string
  is_active: boolean
}

export interface PromptVersion {
  id: string
  version_hash: string
  prompt_text: string
  similarity_to_prev: number | null
  avg_quality_score: number | null
  created_at: string
}

export interface LiveEvent {
  event_id: string
  model: string
  latency_ms: number
  cost_usd: number
  quality_score: number | null
  error_type: string | null
  created_at: string
}

export interface WebSocketMessage {
  type: 'metrics_update' | 'new_event' | 'alert_fired'
  data: unknown
  ts: number
}
