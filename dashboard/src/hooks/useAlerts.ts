/* dashboard/src/hooks/useAlerts.ts */
/* Alerts query and mutation hooks */

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export function useAlerts(projectId: string) {
  return useQuery({
    queryKey: ['alerts', projectId],
    queryFn: async () => {
      const { data } = await axios.get(`${API_URL}/api/alerts`, {
        params: { project_id: projectId },
      })
      return data.alerts
    },
  })
}

export function useCreateAlert() {
  const queryClient = useQueryClient()
  
  return useMutation({
    mutationFn: async (alert: { project_id: string; metric: string; threshold: number; window_minutes: number; channel: string; destination: string }) => {
      const { data } = await axios.post(`${API_URL}/api/alerts`, alert)
      return data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['alerts'] })
    },
  })
}
