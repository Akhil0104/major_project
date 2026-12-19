import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import { getRestaurants } from '../../api/restaurantApi'
import { exportSalesReportCsv, getSales, getSalesAnalytics } from '../../api/salesApi'
import type { Branch, Restaurant, SaleRecord, SalesAnalytics } from '../../api/types'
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

vi.mock('../../api/salesApi', () => ({
  getSales: vi.fn(),
  getSalesSummary: vi.fn(),
  getSalesAnalytics: vi.fn(),
  exportSalesReportCsv: vi.fn(),
  createSale: vi.fn(),
  previewSalesImport: vi.fn(),
  importSales: vi.fn(),
  getSalesImports: vi.fn(),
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
  {
    id: 'branch-2',
    restaurant_id: 'rest-1',
    name: 'Patio',
    timezone: 'UTC',
    address: null,
    phone: null,
    is_active: true,
    created_at: '2026-01-02T10:00:00Z',
    updated_at: '2026-01-02T10:00:00Z',
  },
]

const sampleAnalytics: SalesAnalytics = {
  restaurant_id: 'rest-1',
  branch_id: null,
  start_date: '2026-12-09',
  end_date: '2026-12-15',
  granularity: 'daily',
  currency: 'USD',
  total_revenue: '480.0000',
  total_units_sold: '32.0000',
  total_sales_line_count: 14,
  completed_orders: 10,
  completed_revenue: '390.0000',
  average_order_value: '39.0000',
  comparison: {
    previous_start_date: '2026-12-02',
    previous_end_date: '2026-12-08',
    previous_revenue: '400.0000',
    previous_units_sold: '28.0000',
    previous_sales_line_count: 11,
    previous_completed_orders: 8,
    revenue_change_pct: '20.00',
    units_change_pct: '14.29',
    orders_change_pct: '25.00',
  },
  time_series: [
    {
      period_start: '2026-12-15',
      period_end: '2026-12-15',
      label: '2026-12-15',
      revenue: '480.0000',
      units_sold: '32.0000',
      sales_line_count: 14,
      completed_orders: 10,
    },
  ],
  source_breakdown: [
    {
      source: 'order',
      revenue: '360.0000',
      units_sold: '24.0000',
      sales_line_count: 10,
      revenue_share_pct: '75.00',
    },
    {
      source: 'import',
      revenue: '80.0000',
      units_sold: '5.0000',
      sales_line_count: 2,
      revenue_share_pct: '16.67',
    },
    {
      source: 'manual',
      revenue: '40.0000',
      units_sold: '3.0000',
      sales_line_count: 2,
      revenue_share_pct: '8.33',
    },
  ],
  branch_comparison: [
    {
      branch_id: 'branch-1',
      branch_name: 'Downtown',
      is_active: true,
      revenue: '320.0000',
      units_sold: '20.0000',
      sales_line_count: 9,
      completed_orders: 7,
      completed_revenue: '300.0000',
      net_revenue: '280.0000',
      average_order_value: '42.8571',
      revenue_share_pct: '66.67',
    },
    {
      branch_id: null,
      branch_name: 'Unassigned / Historical',
      is_active: null,
      revenue: '160.0000',
      units_sold: '12.0000',
      sales_line_count: 5,
      completed_orders: 0,
      completed_revenue: '0.0000',
      net_revenue: '0.0000',
      average_order_value: null,
      revenue_share_pct: '33.33',
    },
  ],
  top_items: [
    {
      item_name: 'Pasta',
      menu_item_id: 'item-1',
      category_name: 'Mains',
      units_sold: '20.0000',
      revenue: '300.0000',
      sales_line_count: 8,
      revenue_share_pct: '62.50',
    },
  ],
  low_items: [
    {
      item_name: 'Soup of Day',
      menu_item_id: 'item-2',
      category_name: 'Starters',
      units_sold: '0.0000',
      revenue: '0.0000',
      sales_line_count: 0,
      revenue_share_pct: '0.00',
    },
  ],
  category_breakdown: [
    {
      category_id: 'cat-1',
      category_name: 'Mains',
      units_sold: '20.0000',
      revenue: '300.0000',
      sales_line_count: 8,
      revenue_share_pct: '62.50',
    },
  ],
}

const sampleSalesLines: SaleRecord[] = [
  {
    id: 'sale-1',
    business_date: '2026-12-15',
    branch_id: 'branch-1',
    branch_name: 'Downtown',
    item_name: 'Pasta',
    quantity: '2.0000',
    unit_price: '15.0000',
    total_amount: '30.0000',
    source: 'order',
  },
]

function makeAxiosError(status: number, detail: string) {
  return new axios.AxiosError(detail, 'ERR_BAD_REQUEST', undefined, undefined, {
    status,
    statusText: 'Error',
    headers: new AxiosHeaders(),
    config: { headers: new AxiosHeaders() },
    data: { detail },
  })
}

function renderRoute(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={ownerAuth}>
        <ApplicationRoutes />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.mocked(getRestaurants).mockResolvedValue([ownerRestaurant])
  vi.mocked(getBranches).mockResolvedValue(branches)
  vi.mocked(getSalesAnalytics).mockResolvedValue(sampleAnalytics)
  vi.mocked(getSales).mockResolvedValue(sampleSalesLines)
  vi.mocked(exportSalesReportCsv).mockResolvedValue('bizmind-daily_summary-2026-12-09-to-2026-12-15.csv')
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it('renders AnalyticsPage KPIs, branch comparison, item rankings, and supports granularity switching', async () => {
  const user = userEvent.setup()
  renderRoute('/analytics')

  expect(
    await screen.findByRole('heading', { name: 'Sales analytics' }, { timeout: 5000 }),
  ).toBeTruthy()
  expect(await screen.findByText('USD 480.00')).toBeTruthy()
  expect(screen.getByText(/\+20\.0% vs 2026-12-02\.\.2026-12-08/)).toBeTruthy()
  expect(screen.getByText('Unassigned / Historical')).toBeTruthy()
  expect(screen.getByText('Completed Orders')).toBeTruthy()
  expect(screen.getByText('Pasta')).toBeTruthy()
  expect(screen.getByText('Soup of Day')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText('Granularity'), 'weekly')
  await waitFor(() => {
    expect(getSalesAnalytics).toHaveBeenLastCalledWith(
      'rest-1',
      expect.any(String),
      expect.any(String),
      expect.objectContaining({ granularity: 'weekly' }),
    )
  })

  const main = screen.getByRole('main')
  await user.selectOptions(within(main).getByLabelText('Branch'), 'branch-1')
  await waitFor(() => {
    expect(getSalesAnalytics).toHaveBeenLastCalledWith(
      'rest-1',
      expect.any(String),
      expect.any(String),
      expect.objectContaining({ branch_id: 'branch-1', granularity: 'weekly' }),
    )
  })
})

it('renders loading, empty, and API error states on AnalyticsPage', async () => {
  let resolveReq: ((data: SalesAnalytics) => void) | undefined
  vi.mocked(getSalesAnalytics).mockImplementationOnce(
    () =>
      new Promise<SalesAnalytics>((resolve) => {
        resolveReq = resolve
      }),
  )

  renderRoute('/analytics')
  expect(await screen.findByText('Calculating sales analytics...')).toBeTruthy()
  await waitFor(() => {
    expect(resolveReq).toBeTypeOf('function')
  })

  resolveReq?.({
    ...sampleAnalytics,
    total_revenue: '0.0000',
    total_units_sold: '0.0000',
    total_sales_line_count: 0,
    completed_orders: 0,
    average_order_value: null,
    top_items: [],
    category_breakdown: [],
  })
  expect(await screen.findByText('No sales recorded in selected range')).toBeTruthy()

  vi.mocked(getSalesAnalytics).mockRejectedValueOnce(
    makeAxiosError(422, 'Analytics date range cannot exceed 366 days.'),
  )
  fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect(
    await screen.findByText('Analytics date range cannot exceed 366 days.'),
  ).toBeTruthy()
})

it('renders ReportsPage previews across report types and triggers CSV export', async () => {
  const user = userEvent.setup()
  renderRoute('/reports')

  expect(await screen.findByRole('heading', { name: 'Sales reports' })).toBeTruthy()
  expect(await screen.findByText('2026-12-15')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText('Report type'), 'branch_comparison')
  expect(await screen.findByText('Unassigned / Historical')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText('Report type'), 'sales_lines')
  await waitFor(() => {
    expect(getSales).toHaveBeenCalledWith(
      'rest-1',
      expect.objectContaining({ limit: 500 }),
    )
  })
  expect(await screen.findByText('Pasta')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Export CSV' }))
  await waitFor(() => {
    expect(exportSalesReportCsv).toHaveBeenCalledWith(
      'rest-1',
      expect.objectContaining({ report_type: 'sales_lines' }),
    )
  })
  expect(
    await screen.findByText('Exported bizmind-daily_summary-2026-12-09-to-2026-12-15.csv.'),
  ).toBeTruthy()

  const main = screen.getByRole('main')
  await user.selectOptions(within(main).getByLabelText('Branch'), 'branch-1')
  vi.mocked(exportSalesReportCsv).mockRejectedValueOnce(
    makeAxiosError(422, 'start_date must be on or before end_date.'),
  )
  await user.click(screen.getByRole('button', { name: 'Export CSV' }))
  await waitFor(() => {
    expect(exportSalesReportCsv).toHaveBeenLastCalledWith(
      'rest-1',
      expect.objectContaining({ report_type: 'sales_lines', branch_id: 'branch-1' }),
    )
  })
  expect(await screen.findByText('start_date must be on or before end_date.')).toBeTruthy()
})
