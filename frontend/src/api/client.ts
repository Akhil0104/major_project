import axios from 'axios'

export function resolveApiBaseUrl(rawValue?: string): string {
  const trimmed = rawValue?.trim()
  if (!trimmed) {
    return '/api/v1'
  }
  const normalized = trimmed.replace(/\/+$/, '')
  if (/^https?:\/\//i.test(normalized)) {
    try {
      const parsed = new URL(normalized)
      if (!parsed.pathname || parsed.pathname === '/') {
        return `${normalized}/api/v1`
      }
    } catch {
      return normalized
    }
  }
  return normalized
}

export const apiClient = axios.create({
  baseURL: resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL),
  timeout: 15_000,
})

let accessToken: string | null = null

export function setAccessToken(token: string | null) {
  accessToken = token
}

apiClient.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }
  return config
})

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail
    if (typeof detail === 'string') {
      return detail
    }
    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (typeof item === 'object' && item !== null && 'message' in item) {
            return String(item.message)
          }
          if (typeof item === 'object' && item !== null && 'msg' in item) {
            return String(item.msg)
          }
          return 'The server rejected part of the request.'
        })
        .join(' ')
    }
    if (!error.response) {
      return 'Could not reach BizMind. Check that the API is running and try again.'
    }
  }
  return 'Something went wrong. Please try again.'
}
