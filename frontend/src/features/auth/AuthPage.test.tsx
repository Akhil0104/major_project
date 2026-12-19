import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { TokenResponse } from '../../api/types'
import { AuthProvider } from './AuthProvider'
import AuthPage from './AuthPage'
import { useAuth } from './useAuth'
import {
  authenticate,
  confirmPasswordReset,
  requestPasswordReset,
  resendTwoFactorCode,
  verifyPasswordResetCode,
  verifyTwoFactorCode,
} from './authApi'

vi.mock('./authApi', () => ({
  authenticate: vi.fn(),
  requestPasswordReset: vi.fn(),
  verifyPasswordResetCode: vi.fn(),
  confirmPasswordReset: vi.fn(),
  verifyTwoFactorCode: vi.fn(),
  resendTwoFactorCode: vi.fn(),
}))

const tokenResponse: TokenResponse = {
  access_token: 'test-access-token',
  token_type: 'bearer',
  expires_in: 900,
  user: { id: 'user-1', email: 'owner@example.com' },
}

function AuthStateProbe() {
  const { user } = useAuth()
  return <output>Signed in as {user?.email ?? 'nobody'}</output>
}

function renderAuthPage() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <AuthPage />
        <AuthStateProbe />
      </AuthProvider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.mocked(authenticate).mockReset()
})

afterEach(cleanup)

it('switches between sign-in and registration forms', async () => {
  const user = userEvent.setup()
  renderAuthPage()

  expect(screen.getByRole('heading', { name: 'Welcome back' })).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Create an account' }))

  expect(screen.getByRole('heading', { name: 'Create your account' })).toBeTruthy()
  expect(screen.getByLabelText('Confirm password')).toBeTruthy()
})

it('shows validation errors and does not send invalid credentials', async () => {
  const user = userEvent.setup()
  renderAuthPage()

  await user.type(screen.getByLabelText('Email address'), 'not-an-email')
  await user.type(screen.getByLabelText('Password'), 'short')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  expect(screen.getByText('Enter a valid email address.')).toBeTruthy()
  expect(authenticate).not.toHaveBeenCalled()
})

it('requires matching passwords before registration', async () => {
  const user = userEvent.setup()
  renderAuthPage()

  await user.click(screen.getByRole('button', { name: 'Create an account' }))
  await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
  await user.type(screen.getByLabelText('Password'), 'correct-password')
  await user.type(screen.getByLabelText('Confirm password'), 'different-password')
  await user.click(screen.getByRole('button', { name: 'Create account' }))

  expect(screen.getByText('Passwords must match.')).toBeTruthy()
  expect(authenticate).not.toHaveBeenCalled()
})

it('shows accessible password strength feedback during registration', async () => {
  const user = userEvent.setup()
  renderAuthPage()

  await user.click(screen.getByRole('button', { name: 'Create an account' }))
  await user.type(screen.getByLabelText('Password'), 'StrongPassword123!')

  const strength = screen.getByRole('progressbar', { name: 'Password strength' })
  expect(strength.getAttribute('aria-valuenow')).toBe('3')
  expect(screen.getByText('Strong')).toBeTruthy()
})

it('submits login credentials and accepts the returned token', async () => {
  const user = userEvent.setup()
  vi.mocked(authenticate).mockResolvedValue(tokenResponse)
  renderAuthPage()

  await user.type(screen.getByLabelText('Email address'), ' owner@example.com ')
  await user.type(screen.getByLabelText('Password'), 'correct-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  await waitFor(() => {
    expect(screen.getByText('Signed in as owner@example.com')).toBeTruthy()
  })
  expect(authenticate).toHaveBeenCalledWith('owner@example.com', 'correct-password', false)
})

it('registers with the supported credentials and accepts the returned token', async () => {
  const user = userEvent.setup()
  vi.mocked(authenticate).mockResolvedValue(tokenResponse)
  renderAuthPage()

  await user.click(screen.getByRole('button', { name: 'Create an account' }))
  await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
  await user.type(screen.getByLabelText('Password'), 'correct-password')
  await user.type(screen.getByLabelText('Confirm password'), 'correct-password')
  await user.click(screen.getByRole('button', { name: 'Create account' }))

  await waitFor(() => {
    expect(screen.getByText('Signed in as owner@example.com')).toBeTruthy()
  })
  expect(authenticate).toHaveBeenCalledWith('owner@example.com', 'correct-password', true)
})

it('displays API errors and disables submission while the request is pending', async () => {
  const user = userEvent.setup()
  let rejectRequest: (error: unknown) => void = () => {}
  const request = new Promise<TokenResponse>((_resolve, reject) => {
    rejectRequest = reject
  })
  vi.mocked(authenticate).mockReturnValue(request)
  renderAuthPage()

  await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
  await user.type(screen.getByLabelText('Password'), 'correct-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  const submitButton = screen.getByRole('button', { name: 'Signing in...' })
  expect(submitButton).toHaveProperty('disabled', true)
  expect(submitButton.getAttribute('aria-busy')).toBe('true')

  await act(async () => {
    rejectRequest({
      isAxiosError: true,
      response: { data: { detail: 'Email or password is incorrect.' } },
    })
  })
  await waitFor(() => {
    expect(screen.getByRole('alert').textContent).toBe('Email or password is incorrect.')
  })
})

it('toggles password visibility accessibly', async () => {
  const user = userEvent.setup()
  renderAuthPage()

  const passwordInput = screen.getByLabelText('Password')
  expect(passwordInput.getAttribute('type')).toBe('password')
  await user.click(screen.getByRole('button', { name: 'Show password' }))
  expect(passwordInput.getAttribute('type')).toBe('text')
  expect(screen.getByRole('button', { name: 'Hide password' }).getAttribute('aria-pressed')).toBe(
    'true',
  )
})

it('distinguishes invalid credentials (401) from backend connection failures and renders all showcase modules', async () => {
  const user = userEvent.setup()
  renderAuthPage()

  expect(screen.getByText('Multi-Branch Inventory')).toBeTruthy()
  expect(screen.getByText('Menu Engineering')).toBeTruthy()
  expect(screen.getByText('Demand Forecasting')).toBeTruthy()
  expect(screen.getByText('AI Copilot')).toBeTruthy()

  vi.mocked(authenticate).mockRejectedValueOnce({
    isAxiosError: true,
    response: { status: 401, data: { detail: 'Email or password is incorrect.' } },
  })
  await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
  await user.type(screen.getByLabelText('Password'), 'wrong-password-123')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  expect(await screen.findByText('Invalid credentials')).toBeTruthy()
  expect(screen.getByRole('alert').textContent).toBe('Email or password is incorrect.')

  vi.mocked(authenticate).mockRejectedValueOnce({
    isAxiosError: true,
  })
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  expect(await screen.findByText('Connection error')).toBeTruthy()
  expect(screen.getByRole('alert').textContent).toBe(
    'Could not reach BizMind. Check that the API is running and try again.',
  )
})

it('completes two-step verification login when challenge is returned', async () => {
  const user = userEvent.setup()
  vi.mocked(authenticate).mockResolvedValueOnce({
    requires_two_factor: true,
    challenge_token: 'challenge-abc',
    expires_in: 300,
    user: { id: 'user-1', email: 'owner@example.com', email_verified: true, two_factor_enabled: true },
  })
  vi.mocked(verifyTwoFactorCode).mockResolvedValueOnce(tokenResponse)

  renderAuthPage()

  await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
  await user.type(screen.getByLabelText('Password'), 'correct-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  expect(await screen.findByRole('heading', { name: 'Two-step verification' })).toBeTruthy()
  expect(screen.getByText('Signed in as nobody')).toBeTruthy()

  for (let i = 0; i < 6; i += 1) {
    await user.type(screen.getByLabelText(`Verification digit ${i + 1}`), String(i + 1))
  }
  await user.click(screen.getByRole('button', { name: 'Verify and sign in' }))

  await waitFor(() => {
    expect(verifyTwoFactorCode).toHaveBeenCalledWith('challenge-abc', '123456')
    expect(screen.getByText('Signed in as owner@example.com')).toBeTruthy()
  })
})

it('completes forgot-password recovery flow across all four screens', async () => {
  const user = userEvent.setup()
  vi.mocked(requestPasswordReset).mockResolvedValueOnce({
    detail: 'If an eligible account is associated with that email address, a verification code has been sent.',
  })
  vi.mocked(verifyPasswordResetCode).mockResolvedValueOnce({ reset_token: 'reset-tok-123' })
  vi.mocked(confirmPasswordReset).mockResolvedValueOnce({
    detail: 'Password has been reset. Please sign in with your new password.',
  })

  renderAuthPage()

  await user.click(screen.getByRole('button', { name: 'Forgot password?' }))
  expect(await screen.findByRole('heading', { name: 'Find your BizMind account' })).toBeTruthy()

  await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
  await user.click(screen.getByRole('button', { name: 'Continue' }))

  expect(await screen.findByRole('heading', { name: 'Check your email' })).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Enter verification code' }))

  expect(await screen.findByRole('heading', { name: 'Verify your email' })).toBeTruthy()
  for (let i = 0; i < 6; i += 1) {
    await user.type(screen.getByLabelText(`Verification digit ${i + 1}`), '5')
  }
  await user.click(screen.getByRole('button', { name: 'Verify code' }))

  expect(await screen.findByRole('heading', { name: 'Create a new password' })).toBeTruthy()
  await user.type(screen.getByLabelText('New password'), 'NewStrongPassword123!')
  await user.type(screen.getByLabelText('Confirm password'), 'NewStrongPassword123!')
  await user.click(screen.getByRole('button', { name: 'Reset password' }))

  expect(await screen.findByRole('heading', { name: 'Password updated' })).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Return to sign in' }))
  expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeTruthy()
})

it('shows backend-enforced RBAC guidance on sign-in and create-account without self-assigned role inputs', async () => {
  const user = userEvent.setup()
  renderAuthPage()

  expect(screen.getByText(/Role-based access:/i)).toBeTruthy()
  expect(screen.queryByRole('combobox', { name: /role/i })).toBeNull()

  await user.click(screen.getByRole('button', { name: 'Create an account' }))
  expect(screen.getByText('Role-based access control')).toBeTruthy()
  expect(screen.getByText(/Roles cannot be self-assigned during public registration/i)).toBeTruthy()
  expect(screen.queryByRole('combobox', { name: /role/i })).toBeNull()
})

it('completes two-step verification OTP flow when returned on account registration', async () => {
  const user = userEvent.setup()
  vi.mocked(authenticate).mockResolvedValueOnce({
    requires_two_factor: true,
    challenge_token: 'reg-challenge-1',
    expires_in: 300,
    delivery_channel: 'email',
    user: {
      id: 'user-new',
      email: 'newowner@gmail.com',
      email_verified: false,
      two_factor_enabled: true,
    },
  })
  vi.mocked(verifyTwoFactorCode).mockResolvedValueOnce({
    ...tokenResponse,
    user: {
      id: 'user-new',
      email: 'newowner@gmail.com',
      email_verified: true,
      two_factor_enabled: true,
    },
  })
  expect(resendTwoFactorCode).toBeDefined()

  renderAuthPage()
  await user.click(screen.getByRole('button', { name: 'Create an account' }))
  await user.type(screen.getByLabelText('Email address'), 'newowner@gmail.com')
  await user.type(screen.getByLabelText('Password'), 'StrongUserPass123!')
  await user.type(screen.getByLabelText('Confirm password'), 'StrongUserPass123!')
  await user.click(screen.getByRole('button', { name: 'Create account' }))

  expect(await screen.findByRole('heading', { name: 'Two-step verification' })).toBeTruthy()
  expect(screen.getByText('Code sent to newowner@gmail.com')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Resend code in 60s' }).hasAttribute('disabled')).toBe(true)

  for (let i = 0; i < 6; i += 1) {
    await user.type(screen.getByLabelText(`Verification digit ${i + 1}`), '7')
  }
  await user.click(screen.getByRole('button', { name: 'Verify and sign in' }))

  await waitFor(() => {
    expect(verifyTwoFactorCode).toHaveBeenCalledWith('reg-challenge-1', '777777')
    expect(screen.getByText('Signed in as newowner@gmail.com')).toBeTruthy()
  })
})
