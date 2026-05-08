/* dashboard/src/hooks/useMetrics.ts */
/* TanStack Query hooks for metrics */
/* Dependencies: @tanstack/react-query, axios */

import { useQuery } from '@tanstack/react-query'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export function useMetricsSummary(projectId: string, startTs: number, endTs: number) {
  return useQuery({
    queryKey: ['metrics', 'summary', projectId, startTs, endTs],
    queryFn: async () => {
      const { data } = await axios.get(`${API_URL}/api/metrics/summary`, {
        params: { project_id: projectId, start_ts: startTs, end_ts: endTs },
      })
      return data
    },
    refetchInterval: 30000,
  })
}

export function useMetricsTimeseries(
  projectId: string,
  metric: string,
  granularity: string,
  startTs: number,
  endTs: number
) {
  return useQuery({
    queryKey: ['metrics', 'timeseries', projectId, metric, granularity, startTs, endTs],
    queryFn: async () => {
      const { data } = await axios.get(`${API_URL}/api/metrics/timeseries`, {
        params: { project_id: projectId, metric, granularity, start_ts: startTs, end_ts: endTs },
      })
      return data.data
    },
    refetchInterval: 30000,
  })
}
