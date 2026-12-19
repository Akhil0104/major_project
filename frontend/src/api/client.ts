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
  timeout: 60_000,
  withCredentials: true,
})

let accessToken: string | null = null
let refreshSessionHandler: (() => Promise<string | null>) | null = null
let inFlightRefresh: Promise<string | null> | null = null

export function setAccessToken(token: string | null) {
  accessToken = token
}

export function registerRefreshHandler(handler: (() => Promise<string | null>) | null) {
  refreshSessionHandler = handler
}

function isAuthBootstrapOrCredentialUrl(url?: string): boolean {
  if (!url) return false
  return (
    url.includes('/auth/login') ||
    url.includes('/auth/register') ||
    url.includes('/auth/refresh') ||
    url.includes('/auth/logout') ||
    url.includes('/auth/two-factor/') ||
    url.includes('/auth/password-reset/')
  )
}

apiClient.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError(error) || !error.config) {
      return Promise.reject(error)
    }
    const status = error.response?.status
    const config = error.config as typeof error.config & { _retry?: boolean }
    if (
      status !== 401 ||
      config._retry ||
      !refreshSessionHandler ||
      isAuthBootstrapOrCredentialUrl(config.url)
    ) {
      return Promise.reject(error)
    }

    config._retry = true
    if (!inFlightRefresh) {
      inFlightRefresh = refreshSessionHandler().finally(() => {
        inFlightRefresh = null
      })
    }
    const nextToken = await inFlightRefresh
    if (!nextToken) {
      return Promise.reject(error)
    }
    config.headers = config.headers ?? {}
    config.headers.Authorization = `Bearer ${nextToken}`
    return apiClient(config)
  },
)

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
      if (error.code === 'ECONNABORTED') {
        return 'The request timed out. The server may still be waking up or sending your email—please wait a moment and try again.'
      }
      return 'Could not reach BizMind. Check that the API is running and try again.'
    }
    const status = error.response.status
    if (status === 401) return 'Your session has expired. Please sign in again.'
    if (status === 403) return 'You do not have permission to perform this action.'
    if (status === 404) return 'The requested resource was not found.'
    if (status === 429) return 'Too many requests. Please wait a moment and try again.'
    if (status === 502) return 'Upstream service returned a gateway error (502).'
    if (status === 503) return 'The requested service is temporarily unavailable (503).'
    if (status === 504) return 'The request timed out (504). Please try again.'
    if (status >= 500) return `The server encountered an error (${status}). Please try again.`
  }
  return 'Something went wrong. Please try again.'
}
