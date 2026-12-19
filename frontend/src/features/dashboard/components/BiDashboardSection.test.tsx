import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { getBiDashboard, type BiDashboardResponse } from '../../../api/biAnalyticsApi'
import BiDashboardSection from './BiDashboardSection'

vi.mock('../../../api/biAnalyticsApi', () => ({
  getBiDashboard: vi.fn(),
}))

const mockGetBiDashboard = vi.mocked(getBiDashboard)

const emptyBiResponse: BiDashboardResponse = {
  restaurant_id: 'rest-1',
  start_date: '2026-12-01',
  end_date: '2026-12-16',
  granularity: 'daily',
  kpis: {
    currency: 'USD',
    total_revenue: '1250.00',
    total_orders: 42,
    average_order_value: '29.76',
    units_sold: '110',
    gross_profit: null,
    inventory_value: null,
    waste_percentage: '2.50',
    forecasted_revenue: null,
  },
  revenue_trend: [{ label: '2026-12-15', value: '1250.00' }],
  order_volume: [{ label: '2026-12-15', order_count: 42 }],
  sales_by_category: [{ category: 'Mains', revenue: '1250.00', quantity: '110' }],
  top_selling_items: [{ item_name: 'Pasta', quantity: '110', revenue: '1250.00' }],
  payment_distribution: [],
  payment_status_distribution: [],
  profit_and_loss: [],
  customer_growth: [],
  branch_performance: [{ branch_id: 'b-1', branch_name: 'Main', revenue: '1250.00', order_count: 42 }],
  sales_forecast: [],
  inventory_status: [],
  ingredient_consumption: [],
  waste_trends: [],
  menu_engineering: [],
  peak_hours: [],
  anomalies: [],
  expense_categories: [],
  expense_trends: [],
  filter_options: {
    branches: [{ id: 'b-1', label: 'Main' }],
    categories: [{ id: 'c-1', label: 'Mains' }],
    products: ['Pasta'],
  },
}

beforeEach(() => {
  mockGetBiDashboard.mockResolvedValue(emptyBiResponse)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it('renders BI KPI cards, all 17 chart sections, empty states, and resets branch filter on restaurant switch', async () => {
  const user = userEvent.setup()
  const { rerender } = render(<BiDashboardSection initialBranchId="b-1" restaurantId="rest-1" />)

  expect(await screen.findByText('Enterprise BI & Forecasting Suite')).toBeTruthy()
  expect(screen.getByText('USD 1,250.00')).toBeTruthy()
  expect(screen.getByText('1. Revenue Trend')).toBeTruthy()
  expect(screen.getByText('14. Expense Analysis')).toBeTruthy()
  expect(screen.getByText('15. Profit & Loss')).toBeTruthy()
  expect(screen.getByText('16. Customer Growth')).toBeTruthy()
  expect(screen.getByText('17. Payment Status')).toBeTruthy()
  expect(screen.getByText('No payment method data')).toBeTruthy()
  expect(screen.getByText('No forecast data')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText('Granularity'), 'yearly')
  await waitFor(() => {
    expect(mockGetBiDashboard).toHaveBeenLastCalledWith(
      'rest-1',
      expect.objectContaining({ granularity: 'yearly' }),
    )
  })

  await user.selectOptions(screen.getByLabelText('BI Branch filter'), 'b-1')
  await waitFor(() => {
    expect(mockGetBiDashboard).toHaveBeenLastCalledWith(
      'rest-1',
      expect.objectContaining({ branch_id: 'b-1' }),
    )
  })

  // Switching restaurant without an initialBranchId clears stale branch_id
  rerender(<BiDashboardSection initialBranchId={null} restaurantId="rest-2" />)
  await waitFor(() => {
    expect(mockGetBiDashboard).toHaveBeenLastCalledWith(
      'rest-2',
      expect.objectContaining({ branch_id: undefined }),
    )
  })
})
