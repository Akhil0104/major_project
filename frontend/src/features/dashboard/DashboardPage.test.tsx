import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { getBiDashboard } from '../../api/biAnalyticsApi'
import { askCopilot, getIngredientPlan, getIngredients, getMenuProfitability, getWasteSummary } from '../../api/intelligenceApi'
import { getOrders, getOrderSummary } from '../../api/ordersApi'
import { getPurchaseOrders } from '../../api/procurementApi'
import { getSalesSummary } from '../../api/salesApi'
import type {
  CopilotResponse,
  Ingredient,
  IngredientPlan,
  MenuProfitability,
  OrderSummary,
  Restaurant,
  SalesSummary,
  WasteSummary,
} from '../../api/types'
import DashboardPage from './DashboardPage'

vi.mock('../../api/salesApi', () => ({
  getSalesSummary: vi.fn(),
}))

vi.mock('../../api/ordersApi', () => ({
  getOrders: vi.fn(),
  getOrderSummary: vi.fn(),
}))

vi.mock('../../api/biAnalyticsApi', () => ({
  getBiDashboard: vi.fn(),
}))

vi.mock('../../api/procurementApi', () => ({
  getPurchaseOrders: vi.fn(),
}))

vi.mock('../../api/intelligenceApi', () => ({
  askCopilot: vi.fn(),
  getIngredientPlan: vi.fn(),
  getIngredients: vi.fn(),
  getMenuProfitability: vi.fn(),
  getWasteSummary: vi.fn(),
}))

vi.mock('./components/DashboardCharts', () => ({
  RevenueComparisonChart: ({
    current,
    previous,
  }: {
    current: SalesSummary
    previous: SalesSummary
  }) =>
    current.sales_line_count === 0 && previous.sales_line_count === 0 ? (
      <p>No sales in either period</p>
    ) : (
      <div aria-label="Revenue comparison chart" role="img" />
    ),
  TopSellingItemsChart: ({ profitability: data }: { profitability: MenuProfitability }) => (
    <div aria-label="Top-selling menu items chart" role="img">
      {data.items.map((item) => (
        <span key={item.menu_item_id}>
          {item.name}: {item.units_sold} units sold
        </span>
      ))}
    </div>
  ),
}))

vi.mock('./components/BiDashboardSection', () => ({
  default: () => <div data-testid="bi-dashboard-section" />,
}))

vi.mock('../workspace/useWorkspace', () => ({
  useWorkspace: () => ({
    restaurant: {
      id: 'restaurant-1',
      name: 'Northstar Bistro',
      timezone: 'UTC',
      currency: 'USD',
      role: 'owner',
    } satisfies Restaurant,
    selectedBranch: null,
    dateRangePreset: '7d',
  }),
}))

vi.mock('../shared/dateRange', () => ({
  dashboardDateRanges: () => ({
    current: { startDate: '2026-12-09', endDate: '2026-12-15' },
    previous: { startDate: '2026-12-02', endDate: '2026-12-08' },
  }),
}))

const salesSummary: SalesSummary = {
  restaurant_id: 'restaurant-1',
  start_date: '2026-12-09',
  end_date: '2026-12-15',
  currency: 'USD',
  revenue: '1250.00',
  units_sold: '32.0000',
  sales_line_count: 11,
  latest_business_date: '2026-12-15',
}

const previousSalesSummary: SalesSummary = {
  ...salesSummary,
  start_date: '2026-12-02',
  end_date: '2026-12-08',
  revenue: '1000.00',
  sales_line_count: 9,
}

const orderSummary: OrderSummary = {
  restaurant_id: 'restaurant-1',
  branch_id: null,
  start_date: '2026-12-09',
  end_date: '2026-12-15',
  currency: 'USD',
  open_orders: 1,
  completed_orders: 5,
  cancelled_orders: 0,
  total_orders: 6,
  completed_revenue: '250.00',
  average_order_value: '50.00',
  daily_counts: [{ business_date: '2026-12-15', order_count: 5, revenue: '250.00' }],
  category_sales: [
    { category_id: 'cat-1', category_name: 'Mains', units_sold: '10.0000', revenue: '250.00' },
  ],
}

const profitability: MenuProfitability = {
  restaurant_id: 'restaurant-1',
  start_date: salesSummary.start_date,
  end_date: salesSummary.end_date,
  cost_basis: 'Current ingredient unit costs',
  items: [
    {
      menu_item_id: 'menu-1',
      name: 'Northstar Bowl',
      selling_price: '18.00',
      recipe_complete: true,
      ingredient_cost_per_unit: '6.00',
      contribution_per_unit: '12.00',
      food_cost_ratio: '0.3333',
      units_sold: '18',
      sales_revenue: '324.00',
      estimated_ingredient_cost: '108.00',
      estimated_contribution: '216.00',
    },
  ],
}

const wasteSummary: WasteSummary = {
  restaurant_id: 'restaurant-1',
  start_date: salesSummary.start_date,
  end_date: salesSummary.end_date,
  items: [{ item_name: 'Tomato', unit: 'kg', wasted_quantity: '2.5', record_count: 3 }],
}

const ingredients: Ingredient[] = [
  { id: 'ingredient-1', name: 'Tomato', unit: 'kg', unit_cost: '2.00', current_stock: '8.5' },
]

const ingredientPlan: IngredientPlan = {
  forecast_run_id: 'forecast-1',
  horizon_days: 7,
  items: [
    {
      ingredient_id: 'ingredient-1',
      name: 'Tomato',
      unit: 'kg',
      forecast_requirement: '12',
      current_stock: '8.5',
      suggested_purchase_quantity: '3.5',
    },
  ],
  menu_items_without_recipe: [],
}

const copilotResponse: CopilotResponse = {
  answer: 'Recorded sales revenue was USD 1,250.00 in the selected period.',
  restaurant_id: 'restaurant-1',
  source: {
    record_type: 'sales_lines',
    start_date: salesSummary.start_date,
    end_date: salesSummary.end_date,
    currency: 'USD',
    sales_line_count: salesSummary.sales_line_count,
  },
}

function renderDashboard() {
  return render(
    <MemoryRouter>
      <DashboardPage />
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(getSalesSummary).mockImplementation(async (_restaurantId, startDate) =>
    startDate === previousSalesSummary.start_date ? previousSalesSummary : salesSummary,
  )
  vi.mocked(getOrders).mockResolvedValue([])
  vi.mocked(getOrderSummary).mockResolvedValue(orderSummary)
  vi.mocked(getMenuProfitability).mockResolvedValue(profitability)
  vi.mocked(getWasteSummary).mockResolvedValue(wasteSummary)
  vi.mocked(getIngredients).mockResolvedValue(ingredients)
  vi.mocked(getIngredientPlan).mockResolvedValue(ingredientPlan)
  vi.mocked(askCopilot).mockResolvedValue(copilotResponse)
  vi.mocked(getBiDashboard).mockRejectedValue(new Error('not configured in test default'))
  vi.mocked(getPurchaseOrders).mockResolvedValue([])
})

afterEach(cleanup)

it('renders verified metrics, charts, inventory, waste, and forecast data from APIs', async () => {
  renderDashboard()

  expect(await screen.findByText('USD 1,250.00')).toBeTruthy()
  expect(screen.getByText('25.0% vs previous period')).toBeTruthy()
  expect(screen.getByText('Total orders')).toBeTruthy()
  expect(screen.getByText('USD 50.00')).toBeTruthy()
  expect(screen.getByText('Mains')).toBeTruthy()
  expect(screen.getAllByText('Unavailable')).toHaveLength(3)
  expect(await screen.findByRole('img', { name: 'Revenue comparison chart' })).toBeTruthy()
  expect(await screen.findByRole('img', { name: 'Top-selling menu items chart' })).toBeTruthy()
  expect(screen.getByText(/Northstar Bowl: 18 units sold/)).toBeTruthy()
  expect(screen.getByText('8.5 kg')).toBeTruthy()
  expect(screen.getByText('3.5 kg')).toBeTruthy()
  expect(screen.getByText('3 records')).toBeTruthy()
  expect(getSalesSummary).toHaveBeenCalledTimes(2)
  expect(getOrderSummary).toHaveBeenCalledTimes(1)
})

it('shows unavailable / empty states honestly when no completed orders exist yet', async () => {
  vi.mocked(getOrderSummary).mockResolvedValueOnce({
    ...orderSummary,
    open_orders: 0,
    completed_orders: 0,
    total_orders: 0,
    completed_revenue: '0.00',
    average_order_value: null,
    daily_counts: [],
    category_sales: [],
  })

  renderDashboard()

  expect(await screen.findByText('No completed orders in this period')).toBeTruthy()
  expect(screen.getByText('No categorized order sales yet')).toBeTruthy()
  expect(screen.getByText(/No minimum-stock thresholds are exposed/i)).toBeTruthy()
})

it('calls the existing sales copilot only after an explicit action and shows its source', async () => {
  const user = userEvent.setup()
  renderDashboard()

  await user.click(await screen.findByRole('button', { name: 'Generate sales observation' }))

  expect(await screen.findByText(copilotResponse.answer)).toBeTruthy()
  expect(screen.getByText(/11 recorded sales lines/)).toBeTruthy()
  expect(askCopilot).toHaveBeenCalledWith(
    'restaurant-1',
    expect.objectContaining({
      start_date: salesSummary.start_date,
      end_date: salesSummary.end_date,
      history: [],
    }),
  )
})

it('shows empty states when the APIs return no business records', async () => {
  vi.mocked(getSalesSummary).mockResolvedValue({
    ...salesSummary,
    revenue: '0.00',
    units_sold: '0',
    sales_line_count: 0,
    latest_business_date: null,
  })
  vi.mocked(getOrderSummary).mockResolvedValue({
    ...orderSummary,
    open_orders: 0,
    completed_orders: 0,
    total_orders: 0,
    completed_revenue: '0.00',
    average_order_value: null,
    daily_counts: [],
    category_sales: [],
  })
  vi.mocked(getMenuProfitability).mockResolvedValue({ ...profitability, items: [] })
  vi.mocked(getWasteSummary).mockResolvedValue({ ...wasteSummary, items: [] })
  vi.mocked(getIngredients).mockResolvedValue([])
  vi.mocked(getIngredientPlan).mockResolvedValue({ ...ingredientPlan, items: [] })

  renderDashboard()

  expect(await screen.findByText('No sales in either period')).toBeTruthy()
  expect(screen.getByText('No ingredient inventory recorded')).toBeTruthy()
  expect(screen.getByText('No waste recorded in this period')).toBeTruthy()
  expect(screen.getByText('No forecasted purchase needs')).toBeTruthy()
})

it('treats a missing saved forecast as an unavailable planning state, not a successful forecast', async () => {
  const conflict = new AxiosError('Conflict')
  conflict.response = {
    data: { detail: 'A data-sufficient demand forecast is required.' },
    status: 409,
    statusText: 'Conflict',
    headers: new AxiosHeaders(),
    config: { headers: new AxiosHeaders() },
  }
  vi.mocked(getIngredientPlan).mockRejectedValue(conflict)

  renderDashboard()

  expect(await screen.findByText('No saved demand forecast')).toBeTruthy()
  expect(screen.queryByText('A data-sufficient demand forecast is required.')).toBeNull()
})

it('surfaces API errors instead of showing zero-valued business metrics', async () => {
  vi.mocked(getSalesSummary).mockRejectedValue(new Error('API unavailable'))

  renderDashboard()

  expect(await screen.findByText('Revenue data could not be loaded')).toBeTruthy()
  expect(screen.getAllByText('Something went wrong. Please try again.').length).toBeGreaterThan(0)
  expect(screen.queryByText('USD 0.00')).toBeNull()
})

it('shows copilot API failures instead of fabricating an AI response', async () => {
  const user = userEvent.setup()
  vi.mocked(askCopilot).mockRejectedValue(new Error('provider unavailable'))
  renderDashboard()

  await user.click(await screen.findByRole('button', { name: 'Generate sales observation' }))

  expect((await screen.findByRole('alert')).textContent).toBe('Something went wrong. Please try again.')
})

it('refreshes the dashboard using the backend APIs', async () => {
  const user = userEvent.setup()
  renderDashboard()

  await screen.findByText('USD 1,250.00')
  await user.click(screen.getByRole('button', { name: 'Refresh dashboard' }))

  await waitFor(() => {
    expect(getSalesSummary).toHaveBeenCalledTimes(4)
  })
})

it('renders live gross profit, food cost %, waste %, and recent purchase orders when available', async () => {
  vi.mocked(getBiDashboard).mockResolvedValueOnce({
    restaurant_id: 'restaurant-1',
    start_date: '2026-12-09',
    end_date: '2026-12-15',
    granularity: 'daily',
    kpis: {
      currency: 'INR',
      total_revenue: '5000.00',
      total_orders: 20,
      average_order_value: '250.00',
      units_sold: '45',
      cogs: '1300.00',
      gross_profit: '3700.00',
      gross_profit_margin: '74.00',
      food_cost_percentage: '26.00',
      food_cost_status: 'healthy',
      inventory_value: '12000.00',
      total_waste_cost: '150.00',
      waste_percentage: '3.00',
      forecasted_revenue: '5500.00',
    },
    revenue_trend: [],
    order_volume: [],
    sales_by_category: [],
    top_selling_items: [],
    payment_distribution: [],
    branch_performance: [],
    sales_forecast: [],
    inventory_status: [],
    ingredient_consumption: [],
    waste_trends: [],
    menu_engineering: [],
    peak_hours: [],
    anomalies: [],
    expense_categories: [],
    expense_trends: [],
    filter_options: { branches: [], categories: [], products: [] },
  })
  vi.mocked(getPurchaseOrders).mockResolvedValueOnce([
    {
      id: 'po-1',
      restaurant_id: 'restaurant-1',
      branch_id: 'branch-1',
      supplier_id: 'sup-1',
      status: 'received',
      currency: 'INR',
      tax_amount: '50.00',
      payment_status: 'paid',
      ordered_at: '2026-12-15T10:00:00Z',
      expected_at: null,
      received_at: '2026-12-16T10:00:00Z',
      notes: null,
      created_at: '2026-12-15T10:00:00Z',
      updated_at: '2026-12-16T10:00:00Z',
      items: [
        {
          id: 'poi-1',
          restaurant_id: 'restaurant-1',
          purchase_order_id: 'po-1',
          ingredient_id: 'ing-1',
          quantity_ordered: '20.0000',
          unit_cost: '50.0000',
          created_at: '2026-12-15T10:00:00Z',
          ingredient_name: 'Basmati Rice',
          unit: 'kg',
          quantity_received: '20.0000',
          remaining_quantity: '0.0000',
        },
      ],
      branch_name: 'Banjara Hills',
      supplier_name: 'Deccan Agro Foods',
      total_ordered_cost: '1000.00',
      total_amount: '1050.00',
    },
  ])

  renderDashboard()

  expect(await screen.findByText('INR 3,700.00')).toBeTruthy()
  expect(screen.getByText('26.00%')).toBeTruthy()
  expect(screen.getByText('3.00%')).toBeTruthy()
  expect(screen.getByText('Deccan Agro Foods')).toBeTruthy()
  expect(screen.getByText('INR 1,050.00')).toBeTruthy()
})
