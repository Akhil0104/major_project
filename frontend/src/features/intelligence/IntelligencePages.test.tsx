import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import { getIntelligenceRadar, getRecommendations } from '../../api/intelligenceApi'
import { getRestaurants } from '../../api/restaurantApi'
import type { Branch, IntelligenceRadar, RecommendationsData, Restaurant } from '../../api/types'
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

vi.mock('../../api/intelligenceApi', () => ({
  getIntelligenceRadar: vi.fn(),
  getMlAnomalies: vi.fn().mockResolvedValue([]),
  getRootCauseAnalysis: vi.fn().mockResolvedValue(null),
  updateMlAnomalyStatus: vi.fn(),
  getRecommendations: vi.fn(),
  createWasteRecord: vi.fn(),
  createWasteObservation: vi.fn(),
  getPreparationSuggestions: vi.fn(),
  getWasteRecords: vi.fn(),
  getWasteSummary: vi.fn(),
  getIngredients: vi.fn(),
  createIngredient: vi.fn(),
  getDemandForecast: vi.fn(),
  getMenuProfitability: vi.fn(),
  getIngredientPlan: vi.fn(),
}))

const ownerAuth: AuthContextValue = {
  token: 'test-token',
  user: { id: 'user-1', email: 'owner@example.com' },
  acceptToken: vi.fn(),
  signOut: vi.fn(),
}

const ownerRestaurant: Restaurant = {
  id: 'rest-1',
  name: 'Northstar Bistro',
  timezone: 'UTC',
  currency: 'USD',
  role: 'owner',
}

const branches: Branch[] = [
  {
    id: 'branch-1',
    restaurant_id: 'rest-1',
    name: 'Downtown',
    timezone: 'UTC',
    address: null,
    phone: null,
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
      id: 'inventory-low-stock',
      domain: 'inventory',
      severity: 'critical',
      title: 'Low-stock branch alerts active',
      summary: '2 branch ingredient balances are below threshold.',
      metric_label: 'Low-stock items',
      metric_value: '2',
      action_route: '/inventory',
    },
    {
      id: 'menu-uncosted',
      domain: 'menu',
      severity: 'warning',
      title: 'Menu items missing recipe costing',
      summary: '1 menu item lacks complete recipe ingredient costs.',
      metric_label: 'Uncosted items',
      metric_value: '1',
      action_route: '/recipes',
    },
  ],
}

const sampleRecs: RecommendationsData = {
  restaurant_id: 'rest-1',
  branch_id: null,
  start_date: '2026-12-09',
  end_date: '2026-12-15',
  currency: 'USD',
  recommendations: [
    {
      id: 'rec-reorder-stock',
      priority: 'high',
      domain: 'inventory',
      title: 'Create purchase orders for low-stock ingredients',
      rationale: '2 branch ingredient balances are below threshold.',
      evidence: 'Low-stock items: 2',
      target_route: '/purchases',
      target_label: 'Open purchases',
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

function renderRoute(path: string) {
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
  vi.mocked(getRestaurants).mockResolvedValue([ownerRestaurant])
  vi.mocked(getBranches).mockResolvedValue(branches)
  vi.mocked(getIntelligenceRadar).mockResolvedValue(sampleRadar)
  vi.mocked(getRecommendations).mockResolvedValue(sampleRecs)
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.clearAllMocks()
})

it('renders IntelligenceRadarPage signals and filters by severity', async () => {
  const user = userEvent.setup()
  renderRoute('/ai-insights')

  expect(await screen.findByRole('heading', { name: 'Intelligence Radar' })).toBeTruthy()
  expect(await screen.findByText('Low-stock branch alerts active')).toBeTruthy()
  expect(screen.getByText('Menu items missing recipe costing')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText('Severity'), 'critical')
  expect(screen.getByText('Low-stock branch alerts active')).toBeTruthy()
  expect(screen.queryByText('Menu items missing recipe costing')).toBeNull()
})

it('renders IntelligenceRadarPage error and empty states', async () => {
  renderRoute('/ai-insights')
  expect(await screen.findByText('Low-stock branch alerts active')).toBeTruthy()

  vi.mocked(getIntelligenceRadar).mockRejectedValueOnce(
    makeAxiosError(500, 'Radar unavailable'),
  )
  fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect(await screen.findByText('Radar unavailable', {}, { timeout: 3000 })).toBeTruthy()

  vi.mocked(getIntelligenceRadar).mockResolvedValueOnce({
    ...sampleRadar,
    critical_count: 0,
    warning_count: 0,
    signals: [],
  })
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('No signals to display', {}, { timeout: 3000 })).toBeTruthy()
})

it('renders RecommendationsPage actions and filters by priority', async () => {
  const user = userEvent.setup()
  renderRoute('/recommendations')

  expect(await screen.findByRole('heading', { name: 'Recommendations' })).toBeTruthy()
  expect(await screen.findByText('Create purchase orders for low-stock ingredients')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText('Priority'), 'low')
  expect(screen.getByText('No active recommendations')).toBeTruthy()
})
