import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import {
  getIngredientPlan,
  getLatestForecast,
  runDemandForecast,
} from '../../api/intelligenceApi'
import { getRestaurants } from '../../api/restaurantApi'
import type { Branch, ForecastResponse, IngredientPlan, Restaurant } from '../../api/types'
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
  runDemandForecast: vi.fn(),
  getLatestForecast: vi.fn(),
  getIngredientPlan: vi.fn(),
  askCopilot: vi.fn(),
  askCopilotInsights: vi.fn(),
  getIntelligenceRadar: vi.fn(),
  getRecommendations: vi.fn(),
  createWasteRecord: vi.fn(),
  createWasteObservation: vi.fn(),
  getPreparationSuggestions: vi.fn(),
  getWasteRecords: vi.fn(),
  getWasteSummary: vi.fn(),
  getIngredients: vi.fn(),
  createIngredient: vi.fn(),
  getMenuProfitability: vi.fn(),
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

const sampleForecast: ForecastResponse = {
  run_id: 'run-1',
  branch_id: 'branch-1',
  status: 'ready',
  model_version: 'day-of-week-baseline-v1',
  history_start: '2026-11-18',
  history_end: '2026-12-15',
  coverage_days: 28,
  minimum_coverage_days: 24,
  horizon_days: 7,
  explanation: 'Day-of-week baseline from the previous 28 calendar days.',
  mae: '0.2500',
  rmse: '0.5000',
  points: [
    {
      item_name: 'Bread',
      forecast_date: '2026-12-16',
      expected_quantity: '4.0000',
      observed_minimum: '2.0000',
      observed_maximum: '4.0000',
    },
  ],
  created_at: '2026-12-16T00:00:00Z',
}

const samplePlan: IngredientPlan = {
  forecast_run_id: 'run-1',
  horizon_days: 7,
  items: [
    {
      ingredient_id: 'ing-1',
      name: 'Flour',
      unit: 'kg',
      forecast_requirement: '14.0000',
      current_stock: '5.0000',
      suggested_purchase_quantity: '9.0000',
    },
  ],
  menu_items_without_recipe: [],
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

function renderForecastPage() {
  return render(
    <AuthContext.Provider value={ownerAuth}>
      <MemoryRouter initialEntries={['/forecasts']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

beforeEach(() => {
  localStorage.setItem('bizmind.active_restaurant_id', 'rest-1')
  vi.mocked(getRestaurants).mockResolvedValue([ownerRestaurant])
  vi.mocked(getBranches).mockResolvedValue(branches)
  vi.mocked(getLatestForecast).mockResolvedValue(sampleForecast)
  vi.mocked(getIngredientPlan).mockResolvedValue(samplePlan)
  vi.mocked(runDemandForecast).mockResolvedValue(sampleForecast)
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.clearAllMocks()
})

it('loads latest forecast and ingredient plan and runs branch-scoped day-of-week forecast', async () => {
  const user = userEvent.setup()
  renderForecastPage()

  expect(
    await screen.findByRole(
      'heading',
      { name: 'Demand forecast & preparation planning' },
      { timeout: 4000 },
    ),
  ).toBeTruthy()
  expect(await screen.findByText('day-of-week-baseline-v1')).toBeTruthy()
  expect(screen.getByText('0.25')).toBeTruthy()
  expect(screen.getByText('Flour')).toBeTruthy()

  const main = screen.getByRole('main')
  await within(main).findByRole('option', { name: 'Downtown' })
  await user.selectOptions(within(main).getByLabelText('Branch'), 'branch-1')
  await user.selectOptions(within(main).getByLabelText('Horizon'), '14')
  await user.selectOptions(within(main).getByLabelText('Model'), 'day_of_week')
  await user.click(screen.getByRole('button', { name: 'Run 14-day forecast' }))

  await waitFor(() => {
    expect(runDemandForecast).toHaveBeenCalledWith('rest-1', {
      horizon_days: 14,
      branch_id: 'branch-1',
      method: 'day_of_week',
    })
  })
})

it('renders API error when forecast run fails', async () => {
  const user = userEvent.setup()
  vi.mocked(getLatestForecast).mockRejectedValueOnce(makeAxiosError(404, 'Not found'))
  vi.mocked(getIngredientPlan).mockRejectedValueOnce(makeAxiosError(409, 'No forecast'))
  vi.mocked(runDemandForecast).mockRejectedValueOnce(makeAxiosError(500, 'Forecast error'))
  renderForecastPage()

  expect(
    await screen.findByRole(
      'heading',
      { name: 'Demand forecast & preparation planning' },
      { timeout: 4000 },
    ),
  ).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Run 7-day forecast' }))
  expect(await screen.findByText('Forecast error')).toBeTruthy()
})
