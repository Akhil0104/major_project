import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { getRestaurants } from './api/restaurantApi'
import { getBranches } from './api/branchApi'
import { getSystemReadiness } from './api/healthApi'
import { getIntelligenceRadar } from './api/intelligenceApi'
import type { Restaurant } from './api/types'
import App, { ApplicationRoutes } from './App'
import { AuthContext, type AuthContextValue } from './features/auth/AuthContext'
import { authenticate } from './features/auth/authApi'

vi.mock('./api/restaurantApi', () => ({
  createRestaurant: vi.fn(),
  getRestaurants: vi.fn(),
}))

vi.mock('./api/branchApi', () => ({
  getBranches: vi.fn(),
  getBranch: vi.fn(),
  createBranch: vi.fn(),
  updateBranch: vi.fn(),
}))

vi.mock('./api/healthApi', () => ({
  getSystemReadiness: vi.fn(),
}))

vi.mock('./api/intelligenceApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./api/intelligenceApi')>()
  return {
    ...actual,
    getIntelligenceRadar: vi.fn(),
  }
})

vi.mock('./features/auth/authApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./features/auth/authApi')>()
  return {
    ...actual,
    authenticate: vi.fn(),
    refreshSession: vi.fn().mockRejectedValue(new Error('no active session')),
    logoutSession: vi.fn().mockResolvedValue(undefined),
    fetchCurrentUser: vi.fn().mockResolvedValue({
      id: 'user-1',
      email: 'owner@example.com',
      email_verified: true,
      two_factor_enabled: false,
    }),
  }
})

const restaurantList: Restaurant[] = [
  {
    id: 'restaurant-1',
    name: 'Northstar Bistro',
    timezone: 'UTC',
    currency: 'USD',
    role: 'owner',
  },
  {
    id: 'restaurant-2',
    name: 'Harbor Kitchen',
    timezone: 'UTC',
    currency: 'USD',
    role: 'manager',
  },
]

const authenticatedValue: AuthContextValue = {
  token: 'test-token',
  user: { id: 'user-1', email: 'owner@example.com' },
  acceptToken: vi.fn(),
  signOut: vi.fn(),
}

function renderRoute(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={authenticatedValue}>
        <ApplicationRoutes />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.mocked(getRestaurants).mockResolvedValue(restaurantList)
  vi.mocked(getBranches).mockResolvedValue([])
  vi.mocked(getSystemReadiness).mockResolvedValue({ status: 'ready' })
  vi.mocked(getIntelligenceRadar).mockResolvedValue({
    restaurant_id: 'restaurant-1',
    branch_id: null,
    start_date: '2026-12-09',
    end_date: '2026-12-15',
    currency: 'USD',
    critical_count: 0,
    warning_count: 0,
    info_count: 0,
    signals: [],
  })
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.clearAllMocks()
})

it.each([
  ['/users', 'Users & roles', /Team directory & role assignment/],
  ['/notifications', 'Notifications', /No notification inbox configured/],
  ['/settings', 'Settings', /System readiness/],
  ['/profile', 'Profile', /Account identity/],
])('%s renders the %s page with real workspace context', async (path, heading, expectedText) => {
  renderRoute(path)

  expect(await screen.findByRole('heading', { name: heading }, { timeout: 5000 })).toBeTruthy()
  expect(await screen.findByText(expectedText, {}, { timeout: 5000 })).toBeTruthy()
})

it('renders the restaurant directory and switches the active workspace', async () => {
  renderRoute('/restaurants')

  expect(await screen.findByRole('heading', { name: 'Restaurants' })).toBeTruthy()
  fireEvent.click(await screen.findByRole('button', { name: 'Switch to' }, { timeout: 5000 }))

  await waitFor(() => {
    const restaurantSelector = screen.getByLabelText(
      'Restaurant',
      { exact: true },
    ) as HTMLSelectElement
    expect(restaurantSelector.value).toBe('restaurant-2')
  })
})

it('redirects the legacy root route to the dashboard route', async () => {
  renderRoute('/')

  expect(
    await screen.findByRole('heading', { name: 'Owner Executive Overview' }, { timeout: 5000 }),
  ).toBeTruthy()
})

it('opens the requested protected page after successful authentication', async () => {
  const user = userEvent.setup()
  vi.mocked(authenticate).mockResolvedValue({
    access_token: 'test-access-token',
    token_type: 'bearer',
    expires_in: 900,
    user: { id: 'user-1', email: 'owner@example.com' },
  })

  render(
    <MemoryRouter initialEntries={['/branches']}>
      <App />
    </MemoryRouter>,
  )

  await user.type(await screen.findByLabelText('Email address'), 'owner@example.com')
  await user.type(screen.getByLabelText('Password'), 'correct-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  expect(await screen.findByRole('heading', { name: 'Branches', level: 2 })).toBeTruthy()
  expect(authenticate).toHaveBeenCalledWith('owner@example.com', 'correct-password', false)
})
