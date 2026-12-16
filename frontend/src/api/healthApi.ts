import { apiClient } from './client'

export type HealthStatusResponse = {
  status: string
}

export async function getSystemReadiness() {
  const response = await apiClient.get<HealthStatusResponse>('/ready')
  return response.data
}
