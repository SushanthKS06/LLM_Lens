/* dashboard/src/hooks/useClusters.ts */
/* Clusters query hook */

import { useQuery } from '@tanstack/react-query'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export function useClusters(projectId: string, severity?: string) {
  return useQuery({
    queryKey: ['clusters', projectId, severity],
    queryFn: async () => {
      const { data } = await axios.get(`${API_URL}/api/clusters`, {
        params: { project_id: projectId, severity },
      })
      return data.clusters
    },
    refetchInterval: 300000,
  })
}
