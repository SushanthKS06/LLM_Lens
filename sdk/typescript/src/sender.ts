/* sdk/typescript/src/sender.ts */
/* Async batch sender with circuit breaker */

import { LLMEvent } from './types'

export class BatchSender {
  private queue: LLMEvent[] = []
  private endpoint: string
  private apiKey: string
  private batchSize: number
  private flushInterval: number
  private timer?: NodeJS.Timeout
  private circuitOpen = false
  private failureCount = 0

  constructor(endpoint: string, apiKey: string, batchSize = 50, flushIntervalMs = 500) {
    this.endpoint = endpoint
    this.apiKey = apiKey
    this.batchSize = batchSize
    this.flushInterval = flushIntervalMs
    this.start()
  }

  private start() {
    this.timer = setInterval(() => this.flush(), this.flushInterval)
  }

  enqueue(event: LLMEvent) {
    this.queue.push(event)
    if (this.queue.length >= this.batchSize) this.flush()
  }

  private async flush() {
    if (this.circuitOpen || this.queue.length === 0) return

    const batch = this.queue.splice(0, this.batchSize)
    
    try {
      const res = await fetch(this.endpoint, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${this.apiKey}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ events: batch }),
      })

      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      
      this.failureCount = 0
    } catch (e) {
      this.failureCount++
      if (this.failureCount >= 3) {
        this.circuitOpen = true
        console.warn('LLM Lens: Circuit breaker opened')
      }
    }
  }

  async close() {
    if (this.timer) clearInterval(this.timer)
    await this.flush()
  }
}
