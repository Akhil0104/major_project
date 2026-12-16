import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { TokenResponse } from '../../api/types'
import { AuthProvider } from './AuthProvider'
import AuthPage from './AuthPage'
import { useAuth } from './useAuth'
import { authenticate } from './authApi'

vi.mock('./authApi', () => ({
  authenticate: vi.fn(),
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
