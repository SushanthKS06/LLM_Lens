/* dashboard/src/hooks/useWebSocket.ts */
/* WebSocket hook for real-time updates */
/* Dependencies: react */

import { useEffect, useState, useCallback, useRef } from 'react'

const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8001'

interface WebSocketMessage {
  type: string
  data: unknown
  ts: number
}

export function useWebSocket(projectId: string, token: string) {
  const [messages, setMessages] = useState<WebSocketMessage[]>([])
  const [connected, setConnected] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimeoutRef = useRef<number>()

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const ws = new WebSocket(`${WS_URL}/ws/live/${projectId}?token=${token}`)
    
    ws.onopen = () => setConnected(true)
    ws.onclose = () => {
      setConnected(false)
      reconnectTimeoutRef.current = window.setTimeout(connect, 3000)
    }
    ws.onerror = () => ws.close()
    ws.onmessage = (event) => {
      const message = JSON.parse(event.data) as WebSocketMessage
      setMessages((prev) => [...prev.slice(-99), message])
    }
    
    wsRef.current = ws
  }, [projectId, token])

  useEffect(() => {
    connect()
    return () => {
      wsRef.current?.close()
      clearTimeout(reconnectTimeoutRef.current)
    }
  }, [connect])

  return { messages, connected }
}
