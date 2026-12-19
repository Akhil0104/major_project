import { apiClient } from '../../api/client'
import type { LoginResponse, TokenResponse, TwoFactorEnableResponse, User } from '../../api/types'

export async function authenticate(
  email: string,
  password: string,
  register: boolean,
): Promise<LoginResponse> {
  const path = register ? '/auth/register' : '/auth/login'
  const response = await apiClient.post<LoginResponse>(path, { email, password })
  return response.data
}

export async function fetchCurrentUser(): Promise<User> {
  const response = await apiClient.get<User>('/auth/me')
  return response.data
}

export async function updateProfile(input: {
  full_name?: string | null
  phone?: string | null
}): Promise<User> {
  const response = await apiClient.patch<User>('/auth/me', input)
  return response.data
}

export async function sendEmailVerification(): Promise<{
  detail: string
  cooldown_seconds: number
}> {
  const response = await apiClient.post<{ detail: string; cooldown_seconds: number }>(
    '/auth/email-verification/send',
  )
  return response.data
}

export async function verifyEmailCode(code: string): Promise<User> {
  const response = await apiClient.post<User>('/auth/email-verification/verify', { code })
  return response.data
}

export async function requestPasswordReset(email: string): Promise<{ detail: string }> {
  const response = await apiClient.post<{ detail: string }>('/auth/password-reset/request', {
    email,
  })
  return response.data
}

export async function verifyPasswordResetCode(
  email: string,
  code: string,
): Promise<{ reset_token: string }> {
  const response = await apiClient.post<{ reset_token: string }>('/auth/password-reset/verify', {
    email,
    code,
  })
  return response.data
}

export async function confirmPasswordReset(
  email: string,
  resetToken: string,
  newPassword: string,
): Promise<{ detail: string }> {
  const response = await apiClient.post<{ detail: string }>('/auth/password-reset/confirm', {
    email,
    reset_token: resetToken,
    new_password: newPassword,
  })
  return response.data
}

export async function verifyTwoFactorCode(
  challengeToken: string,
  code: string,
): Promise<TokenResponse> {
  const response = await apiClient.post<TokenResponse>('/auth/two-factor/verify', {
    challenge_token: challengeToken,
    code,
  })
  return response.data
}

export async function resendTwoFactorCode(challengeToken: string): Promise<LoginResponse> {
  const response = await apiClient.post<LoginResponse>('/auth/two-factor/resend', {
    challenge_token: challengeToken,
  })
  return response.data
}

export async function refreshSession(): Promise<TokenResponse> {
  const response = await apiClient.post<TokenResponse>('/auth/refresh')
  return response.data
}

export async function logoutSession(): Promise<void> {
  await apiClient.post('/auth/logout')
}

export async function enableTwoFactor(): Promise<TwoFactorEnableResponse> {
  const response = await apiClient.post<TwoFactorEnableResponse>('/auth/two-factor/enable')
  return response.data
}

export async function regenerateRecoveryCodes(): Promise<{ recovery_codes: string[] }> {
  const response = await apiClient.post<{ recovery_codes: string[] }>(
    '/auth/two-factor/recovery-codes',
  )
  return response.data
}

export async function disableTwoFactor(password: string): Promise<User> {
  const response = await apiClient.post<User>('/auth/two-factor/disable', { password })
  return response.data
}
