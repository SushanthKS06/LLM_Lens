/* sdk/typescript/src/interceptor.ts */
/* Interceptor for capturing LLM calls */

import { LLMEvent } from './types'
import { calculateCost } from './cost'
import { BatchSender } from './sender'

let sender: BatchSender | null = null
let projectId = ''

export function init(apiKey: string, endpoint = 'http://localhost:8000/v1/ingest') {
  projectId = apiKey.startsWith('lk_') ? apiKey.slice(3) : apiKey
  sender = new BatchSender(endpoint, apiKey)
}

export function observe<T extends (...args: unknown[]) => Promise<unknown>>(
  fn: T
): T {
  return ((...args: unknown[]) => {
    const start = performance.now()
    let errorType: string | undefined

    return (fn as (...args: unknown[]) => Promise<unknown>)(...args)
      .then((response: unknown) => {
        const latency = Math.round(performance.now() - start)
        
        const event: LLMEvent = {
          project_id: projectId,
          model_name: (args[0] as { model?: string })?.model || 'unknown',
          prompt_text: '',
          response_text: String(response).slice(0, 1000),
          tokens_in: 0,
          tokens_out: 0,
          latency_ms: latency,
          cost_usd: 0,
        }
        
        sender?.enqueue(event)
        return response
      })
      .catch((e: Error) => {
        errorType = e.name
        throw e
      })
      .finally(() => {
        if (errorType && sender) {
          const event: LLMEvent = {
            project_id: projectId,
            model_name: 'unknown',
            prompt_text: '',
            response_text: '',
            tokens_in: 0,
            tokens_out: 0,
            latency_ms: Math.round(performance.now() - start),
            cost_usd: 0,
            error_type: errorType,
          }
          sender.enqueue(event)
        }
      })
  }) as T
}

export function getSender() {
  return sender
}
