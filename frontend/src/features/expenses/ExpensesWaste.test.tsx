import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import {
  createExpense,
  getExpenses,
  getExpenseSummary,
  voidExpense,
} from '../../api/expensesApi'
import {
  createWasteRecord,
  getIngredients,
  getWasteRecords,
  getWasteSummary,
} from '../../api/intelligenceApi'
import { getRestaurants } from '../../api/restaurantApi'
import type {
  Branch,
  ExpenseRecord,
  ExpenseSummary,
  Ingredient,
  Restaurant,
  WasteRecordItem,
  WasteSummary,
} from '../../api/types'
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

vi.mock('../../api/expensesApi', () => ({
  getExpenses: vi.fn(),
  createExpense: vi.fn(),
  updateExpense: vi.fn(),
  voidExpense: vi.fn(),
  getExpenseSummary: vi.fn(),
}))

vi.mock('../../api/intelligenceApi', () => ({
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

const analystRestaurant: Restaurant = {
  ...ownerRestaurant,
  role: 'analyst',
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

const sampleExpense: ExpenseRecord = {
  id: 'exp-1',
  restaurant_id: 'rest-1',
  branch_id: 'branch-1',
  branch_name: 'Downtown',
  category: 'Utilities',
  amount: '120.0000',
  currency: 'USD',
  expense_date: '2026-12-10',
  description: 'Electric bill',
  receipt_reference: 'INV-100',
  voided_at: null,
  created_at: '2026-12-10T10:00:00Z',
}

const sampleSummary: ExpenseSummary = {
  restaurant_id: 'rest-1',
  branch_id: null,
  start_date: '2026-12-01',
  end_date: '2026-12-31',
  currency: 'USD',
  total_expenses: '120.0000',
  expense_count: 1,
  voided_count: 0,
  sales_revenue: '1000.0000',
  waste_cost: '10.0000',
  net_operating_result: '870.0000',
  by_category: [
    { category: 'Utilities', total_amount: '120.0000', record_count: 1, share_pct: '100.00' },
  ],
  by_branch: [
    {
      branch_id: 'branch-1',
      branch_name: 'Downtown',
      total_amount: '120.0000',
      record_count: 1,
      share_pct: '100.00',
    },
  ],
  by_month: [{ month: '2026-12', total_amount: '120.0000', record_count: 1 }],
}

const sampleIngredients: Ingredient[] = [
  { id: 'ing-1', name: 'Tomato', unit: 'kg', unit_cost: '2.0000', current_stock: '10.0000' },
]

const sampleWasteSummary: WasteSummary = {
  restaurant_id: 'rest-1',
  branch_id: null,
  currency: 'USD',
  start_date: '2026-11-16',
  end_date: '2026-12-16',
  total_waste_cost: '5.0000',
  items: [{ item_name: 'Tomato', unit: 'kg', wasted_quantity: '2.5000', record_count: 1 }],
}

const sampleWasteRecord: WasteRecordItem = {
  id: 'w-1',
  restaurant_id: 'rest-1',
  branch_id: 'branch-1',
  branch_name: 'Downtown',
  ingredient_id: 'ing-1',
  ingredient_name: 'Tomato',
  business_date: '2026-12-15',
  item_name: 'Tomato',
  quantity: '2.5000',
  unit: 'kg',
  reason: 'spoilage',
  estimated_cost: '5.0000',
  created_at: '2026-12-15T10:00:00Z',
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
  vi.mocked(getExpenses).mockResolvedValue([sampleExpense])
  vi.mocked(getExpenseSummary).mockResolvedValue(sampleSummary)
  vi.mocked(createExpense).mockResolvedValue(sampleExpense)
  vi.mocked(voidExpense).mockResolvedValue({ ...sampleExpense, voided_at: '2026-12-15T12:00:00Z' })
  vi.mocked(getIngredients).mockResolvedValue(sampleIngredients)
  vi.mocked(getWasteSummary).mockResolvedValue(sampleWasteSummary)
  vi.mocked(getWasteRecords).mockResolvedValue([sampleWasteRecord])
  vi.mocked(createWasteRecord).mockResolvedValue({} as never)
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.clearAllMocks()
})

it('renders ExpensesPage KPIs, category breakdown, records expense, and voids expense', async () => {
  const user = userEvent.setup()
  renderRoute('/expenses')

  expect(await screen.findByRole('heading', { name: 'Operational expenses' })).toBeTruthy()
  expect(await screen.findByText('USD 870.00')).toBeTruthy()
  expect(screen.getByText('Electric bill')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Record expense' }))
  await user.type(screen.getByLabelText('Category'), 'Rent')
  await user.type(screen.getByLabelText('Amount'), '500')
  await user.click(screen.getByRole('button', { name: 'Save expense' }))

  await waitFor(() => {
    expect(createExpense).toHaveBeenCalledWith(
      'rest-1',
      expect.objectContaining({ category: 'Rent', amount: '500' }),
    )
  })

  await user.click(screen.getByRole('button', { name: 'Void' }))
  await user.click(screen.getByRole('button', { name: 'Void expense' }))
  await waitFor(() => {
    expect(voidExpense).toHaveBeenCalledWith('rest-1', 'exp-1')
  })
})

it('renders ExpensesPage error, empty, and analyst read-only states', async () => {
  renderRoute('/expenses')
  expect(await screen.findByRole('heading', { name: 'Operational expenses' })).toBeTruthy()
  expect(await screen.findAllByText('USD 120.00')).toBeTruthy()

  vi.mocked(getExpenses).mockRejectedValueOnce(makeAxiosError(500, 'Expenses unavailable'))
  fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect(await screen.findByText('Expenses unavailable', {}, { timeout: 3000 })).toBeTruthy()

  vi.mocked(getExpenses).mockResolvedValueOnce([])
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('No expenses recorded in this period', {}, { timeout: 3000 })).toBeTruthy()

  cleanup()
  vi.mocked(getRestaurants).mockResolvedValue([analystRestaurant])
  renderRoute('/expenses')
  expect(await screen.findByText(/Read-only access: your role can inspect expense records/i)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Record expense' })).toBeNull()
})

it('renders branch-aware WastePage with ingredient linking and waste history', async () => {
  const user = userEvent.setup()
  renderRoute('/waste')

  expect(await screen.findByRole('heading', { name: 'Waste tracking' })).toBeTruthy()
  expect((await screen.findAllByText('USD 5.00')).length).toBeGreaterThanOrEqual(1)
  expect(screen.getByText('spoilage')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText(/Branch \(optional\)/), 'branch-1')
  await user.selectOptions(screen.getByLabelText(/Linked ingredient/), 'ing-1')
  await user.type(screen.getByLabelText('Quantity'), '1.5')
  await user.type(screen.getByLabelText('Reason'), 'trimmed')
  await user.click(screen.getByRole('button', { name: 'Save waste record' }))

  await waitFor(() => {
    expect(createWasteRecord).toHaveBeenCalledWith(
      'rest-1',
      expect.objectContaining({
        branch_id: 'branch-1',
        ingredient_id: 'ing-1',
        item_name: 'Tomato',
        unit: 'kg',
        quantity: '1.5',
      }),
    )
  })
})
