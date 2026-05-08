/* sdk/typescript/src/types.ts */
/* TypeScript type definitions for LLM Lens SDK */

export interface LLMEvent {
  event_id?: string
  project_id: string
  model_name: string
  prompt_text: string
  response_text: string
  tokens_in: number
  tokens_out: number
  latency_ms: number
  cost_usd: number
  user_id?: string
  session_id?: string
  custom_tags?: Record<string, string>
  error_type?: string
  created_at?: string
}

export interface LLMLensConfig {
  apiKey: string
  endpoint?: string
  batchSize?: number
  flushIntervalMs?: number
}

export interface IngestResponse {
  event_id: string
  status: string
}
