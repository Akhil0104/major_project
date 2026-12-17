import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import { getSystemReadiness, type HealthStatusResponse } from '../../api/healthApi'
import { getIntelligenceRadar } from '../../api/intelligenceApi'
import { getMemberships } from '../../api/membershipApi'
import { getRestaurants, updateRestaurant } from '../../api/restaurantApi'
import type { Branch, IntelligenceRadar, Restaurant } from '../../api/types'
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

vi.mock('../../api/healthApi', () => ({
  getSystemReadiness: vi.fn(),
}))

vi.mock('../../api/intelligenceApi', () => ({
  getIntelligenceRadar: vi.fn(),
}))

vi.mock('../../api/membershipApi', () => ({
  getMemberships: vi.fn(),
  assignMembership: vi.fn(),
  updateMembership: vi.fn(),
  removeMembership: vi.fn(),
}))

const ownerAuth: AuthContextValue = {
  token: 'secret-jwt-token-must-not-render',
  user: { id: 'user-1', email: 'owner@example.com' },
  acceptToken: vi.fn(),
  signOut: vi.fn(),
}

const restaurants: Restaurant[] = [
  {
    id: 'rest-1',
    name: 'Northstar Bistro',
    timezone: 'UTC',
    currency: 'USD',
    role: 'owner',
  },
  {
    id: 'rest-2',
    name: 'Harbor Kitchen',
    timezone: 'America/New_York',
    currency: 'USD',
    role: 'analyst',
  },
]

const branches: Branch[] = [
  {
    id: 'branch-1',
    restaurant_id: 'rest-1',
    name: 'Downtown',
    timezone: 'UTC',
    address: '100 Main St',
    phone: '555-0100',
    is_active: true,
    created_at: '2026-01-01T10:00:00Z',
    updated_at: '2026-01-01T10:00:00Z',
  },
]

const sampleRadar: IntelligenceRadar = {
  restaurant_id: 'rest-1',
  branch_id: null,
  start_date: '2026-12-09',
  end_date: '2026-12-15',
  currency: 'USD',
  critical_count: 1,
  warning_count: 1,
  info_count: 0,
  signals: [
    {
      id: 'sig-1',
      domain: 'inventory',
      severity: 'critical',
      title: 'Low stock on Mozzarella',
      summary: 'Stock is below threshold at Downtown.',
      metric_label: 'Current stock',
      metric_value: '2.0 kg',
      action_route: '/inventory',
    },
    {
      id: 'sig-2',
      domain: 'procurement',
      severity: 'warning',
      title: 'Overdue supplier delivery',
      summary: 'Purchase order is past expected date.',
      metric_label: 'Overdue POs',
      metric_value: '1 order',
      action_route: '/purchases',
    },
  ],
}

function makeAxiosError(statusCode: number, detail: string) {
  return new axios.AxiosError(
    detail,
    'ERR_BAD_REQUEST',
    undefined,
    undefined,
    {
      status: statusCode,
      statusText: 'Error',
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: { detail },
    },
  )
}

function renderAdminRoute(path: string) {
  return render(
    <AuthContext.Provider value={ownerAuth}>
      <MemoryRouter initialEntries={[path]}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

beforeEach(() => {
  localStorage.setItem('bizmind.active_restaurant_id', 'rest-1')
  vi.mocked(getRestaurants).mockResolvedValue(restaurants)
  vi.mocked(getBranches).mockResolvedValue(branches)
  vi.mocked(getSystemReadiness).mockResolvedValue({ status: 'ready' })
  vi.mocked(getIntelligenceRadar).mockResolvedValue(sampleRadar)
  vi.mocked(updateRestaurant).mockResolvedValue({
    ...restaurants[0],
    name: 'Northstar Updated',
  })
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.clearAllMocks()
})

it('renders /profile with authenticated user details, memberships, and never exposes raw tokens', async () => {
  renderAdminRoute('/profile')

  expect(await screen.findByRole('heading', { name: 'Profile' })).toBeTruthy()
  const main = await screen.findByRole('main')
  expect(await within(main).findByText('owner@example.com')).toBeTruthy()
  expect(within(main).getByText('user-1')).toBeTruthy()
  expect(within(main).getByText('Harbor Kitchen')).toBeTruthy()
  expect(screen.queryByText(/secret-jwt-token-must-not-render/)).toBeNull()
})

it('renders /users with active role definitions and team directory management', async () => {
  vi.mocked(getMemberships).mockResolvedValue([
    {
      user_id: 'user-1',
      email: 'owner@example.com',
      role: 'owner',
      branch_id: null,
      branch_name: null,
    },
  ])
  renderAdminRoute('/users')

  expect(await screen.findByRole('heading', { name: 'Users & roles' })).toBeTruthy()
  expect(screen.getByText('Backend role definitions')).toBeTruthy()
  expect(screen.getByText('Team directory & role assignment')).toBeTruthy()
  expect((await screen.findAllByText('owner@example.com')).length).toBeGreaterThanOrEqual(2)
})

it('renders /notifications loading, alerts filtering, empty, and API error retry states', async () => {
  let resolveRadar: ((value: IntelligenceRadar) => void) | undefined
  vi.mocked(getIntelligenceRadar).mockImplementationOnce(
    () =>
      new Promise<IntelligenceRadar>((resolve) => {
        resolveRadar = resolve
      }),
  )

  const user = userEvent.setup()
  renderAdminRoute('/notifications')

  expect(await screen.findByText('Loading operational alerts...')).toBeTruthy()
  resolveRadar?.(sampleRadar)

  expect(await screen.findByText('Low stock on Mozzarella')).toBeTruthy()
  expect(screen.getByText('Overdue supplier delivery')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText('Severity'), 'critical')
  expect(screen.getByText('Low stock on Mozzarella')).toBeTruthy()
  expect(screen.queryByText('Overdue supplier delivery')).toBeNull()

  vi.mocked(getIntelligenceRadar).mockRejectedValueOnce(
    makeAxiosError(500, 'Alerts service offline.'),
  )
  fireEvent.click(screen.getByRole('button', { name: 'Refresh alerts' }))
  expect(await screen.findByText('Alerts service offline.')).toBeTruthy()

  vi.mocked(getIntelligenceRadar).mockResolvedValueOnce({
    ...sampleRadar,
    critical_count: 0,
    warning_count: 0,
    info_count: 0,
    signals: [],
  })
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('No operational alerts')).toBeTruthy()
})

it('renders /settings readiness loading/error/retry and saves owner restaurant updates', async () => {
  let resolveReady: ((value: HealthStatusResponse) => void) | undefined
  vi.mocked(getSystemReadiness).mockImplementationOnce(
    () =>
      new Promise<HealthStatusResponse>((resolve) => {
        resolveReady = resolve
      }),
  )

  const user = userEvent.setup()
  renderAdminRoute('/settings')

  expect(await screen.findByText('Checking system readiness...')).toBeTruthy()
  resolveReady?.({ status: 'ready' })
  expect(await screen.findByText('ready')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Downtown' })).toBeTruthy()

  vi.mocked(getSystemReadiness).mockRejectedValueOnce(
    makeAxiosError(503, 'Database readiness check failed.'),
  )
  fireEvent.click(screen.getByRole('button', { name: 'Check readiness' }))
  expect(await screen.findByText('Database readiness check failed.')).toBeTruthy()

  const nameInput = screen.getByLabelText('Restaurant name')
  await user.clear(nameInput)
  await user.type(nameInput, 'Northstar Updated')
  await user.click(screen.getByRole('button', { name: 'Save restaurant settings' }))

  await waitFor(() => {
    expect(updateRestaurant).toHaveBeenCalledWith('rest-1', {
      name: 'Northstar Updated',
      timezone: 'UTC',
      currency: 'USD',
    })
  })
  expect(await screen.findByText('Restaurant settings saved.')).toBeTruthy()
})

it('blocks non-owner roles from accessing /settings', async () => {
  vi.mocked(getRestaurants).mockResolvedValueOnce([restaurants[1]])
  renderAdminRoute('/settings')

  expect(
    await screen.findByText('You do not have permission to view this page', {}, { timeout: 3000 }),
  ).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Save restaurant settings' })).toBeNull()
})
