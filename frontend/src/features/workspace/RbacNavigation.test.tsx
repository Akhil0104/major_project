import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import { getRestaurants } from '../../api/restaurantApi'
import { AuthContext, type AuthContextValue } from '../auth/AuthContext'

vi.mock('../../api/restaurantApi', () => ({
  getRestaurants: vi.fn(),
  getRestaurant: vi.fn(),
  createRestaurant: vi.fn(),
  updateRestaurant: vi.fn(),
}))

vi.mock('../../api/branchApi', () => ({
  getBranches: vi.fn(),
  getBranch: vi.fn(),
  createBranch: vi.fn(),
  updateBranch: vi.fn(),
}))

vi.mock('../../features/dashboard/DashboardPage', () => ({
  default: () => <div>Analyst dashboard view</div>,
}))

vi.mock('../../features/analytics/AnalyticsPage', () => ({
  default: () => <div>Analytics view</div>,
}))

const authValue: AuthContextValue = {
  token: 'test-token',
  user: { id: 'user-1', email: 'member@example.com' },
  acceptToken: vi.fn(),
  signOut: vi.fn(),
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(getBranches).mockResolvedValue([
    {
      id: 'b-1',
      restaurant_id: 'r-1',
      name: 'Main',
      timezone: 'UTC',
      address: null,
      phone: null,
      is_active: true,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: null,
    },
  ])
})

afterEach(() => {
  cleanup()
})

it('shows owner navigation including Restaurants, Users & Roles, and Settings', async () => {
  vi.mocked(getRestaurants).mockResolvedValue([
    { id: 'r-1', name: 'Owner Hub', timezone: 'UTC', currency: 'USD', role: 'owner' },
  ])

  render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={['/profile']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  expect(await screen.findAllByText('OWNER')).not.toHaveLength(0)
  expect(screen.getByRole('link', { name: 'Restaurants' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Users & Roles' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Settings' })).toBeTruthy()
})

it('shows manager navigation and blocks restricted /users and /settings URLs', async () => {
  vi.mocked(getRestaurants).mockResolvedValue([
    { id: 'r-1', name: 'Ops Kitchen', timezone: 'UTC', currency: 'USD', role: 'manager' },
  ])

  render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={['/settings']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  expect(await screen.findByText('You do not have permission to view this page')).toBeTruthy()
  expect(screen.getAllByText('MANAGER').length).toBeGreaterThan(0)
  expect(screen.getByRole('link', { name: 'Sales Management' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Inventory' })).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Restaurants' })).toBeNull()
  expect(screen.queryByRole('link', { name: 'Users & Roles' })).toBeNull()
  expect(screen.queryByRole('link', { name: 'Settings' })).toBeNull()
})

it('shows analyst navigation and blocks restricted /settings and /users URLs', async () => {
  vi.mocked(getRestaurants).mockResolvedValue([
    { id: 'r-1', name: 'Analytics Hub', timezone: 'UTC', currency: 'USD', role: 'analyst' },
  ])

  render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={['/settings']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  expect(await screen.findByText('You do not have permission to view this page')).toBeTruthy()
  expect(screen.getAllByText('ANALYST').length).toBeGreaterThan(0)
  expect(screen.getByRole('link', { name: 'Sales Overview' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Analytics' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Demand Forecasting' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Reports' })).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Inventory' })).toBeNull()
  expect(screen.queryByRole('link', { name: 'Users & Roles' })).toBeNull()
})

it('allows analyst direct dashboard and analytics route entry', async () => {
  vi.mocked(getRestaurants).mockResolvedValue([
    { id: 'r-1', name: 'Analytics Hub', timezone: 'UTC', currency: 'USD', role: 'analyst' },
  ])

  const dashboard = render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={['/dashboard']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  expect(await screen.findByText('Analyst dashboard view')).toBeTruthy()
  dashboard.unmount()

  render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={['/analytics']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  expect(await screen.findByText('Analytics view')).toBeTruthy()
})

it('allows manager direct analytics route entry', async () => {
  vi.mocked(getRestaurants).mockResolvedValue([
    { id: 'r-1', name: 'Ops Kitchen', timezone: 'UTC', currency: 'USD', role: 'manager' },
  ])

  render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={['/analytics']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  expect(await screen.findByText('Analytics view')).toBeTruthy()
})
