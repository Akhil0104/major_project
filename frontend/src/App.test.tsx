import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { getRestaurants } from './api/restaurantApi'
import { getBranches } from './api/branchApi'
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

vi.mock('./features/auth/authApi', () => ({
  authenticate: vi.fn(),
}))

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
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it.each([
  ['/users', 'Users'],
  ['/notifications', 'Notifications'],
  ['/settings', 'Settings'],
  ['/profile', 'Profile'],
])('%s renders a clearly labeled %s development screen', async (path, title) => {
  renderRoute(path)

  expect(await screen.findByRole('heading', { name: `${title} is in development` })).toBeTruthy()
  expect(screen.getByText('Development placeholder')).toBeTruthy()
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

  expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeTruthy()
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

  await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
  await user.type(screen.getByLabelText('Password'), 'correct-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  expect(await screen.findByRole('heading', { name: 'Branches', level: 2 })).toBeTruthy()
  expect(authenticate).toHaveBeenCalledWith('owner@example.com', 'correct-password', false)
})
