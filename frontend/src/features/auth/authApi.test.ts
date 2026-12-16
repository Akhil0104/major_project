import { AxiosHeaders, type AxiosResponse } from 'axios'
import { beforeEach, expect, it, vi } from 'vitest'
import { apiClient } from '../../api/client'
import type { TokenResponse } from '../../api/types'
import { authenticate } from './authApi'

vi.mock('../../api/client', () => ({
  apiClient: { post: vi.fn() },
}))

const tokenResponse: TokenResponse = {
  access_token: 'test-access-token',
  token_type: 'bearer',
  expires_in: 900,
  user: { id: 'user-1', email: 'owner@example.com' },
}

beforeEach(() => {
  vi.mocked(apiClient.post).mockReset()
})

it.each([
  ['login', false, '/auth/login'],
  ['registration', true, '/auth/register'],
] as const)('uses the existing %s endpoint and sends only supported credentials', async (_label, register, path) => {
  const response: AxiosResponse<TokenResponse> = {
    data: tokenResponse,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: { headers: new AxiosHeaders() },
  }
  vi.mocked(apiClient.post).mockResolvedValue(response)

  await authenticate('owner@example.com', 'correct-password', register)

  expect(apiClient.post).toHaveBeenCalledWith(path, {
    email: 'owner@example.com',
    password: 'correct-password',
  })
})
