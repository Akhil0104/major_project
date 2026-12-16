import { apiClient } from '../../api/client'
import type { TokenResponse } from '../../api/types'

export async function authenticate(email: string, password: string, register: boolean) {
  const path = register ? '/auth/register' : '/auth/login'
  const response = await apiClient.post<TokenResponse>(path, { email, password })
  return response.data
}
