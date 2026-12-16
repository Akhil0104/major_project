import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import {
  commitExcelData,
  downloadExcelTemplate,
  exportAiReportXlsx,
  generateAiReport,
  getAnalyticsCharts,
  previewExcelData,
} from '../../api/excelAnalyticsApi'
import { getRestaurants } from '../../api/restaurantApi'
import { getSalesAnalytics, getSalesImports } from '../../api/salesApi'
import type { Branch, Restaurant, SalesAnalytics } from '../../api/types'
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
  createSale: vi.fn(),
  getSalesSummary: vi.fn(),
  getSalesAnalytics: vi.fn(),
  exportSalesReportCsv: vi.fn(),
  getSalesImports: vi.fn(),
  previewSalesImport: vi.fn(),
  importSales: vi.fn(),
}))

vi.mock('../../api/excelAnalyticsApi', () => ({
  downloadExcelTemplate: vi.fn(),
  previewExcelData: vi.fn(),
  commitExcelData: vi.fn(),
  getAnalyticsCharts: vi.fn(),
  generateAiReport: vi.fn(),
  exportAiReportXlsx: vi.fn(),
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

const sampleAnalytics: SalesAnalytics = {
  restaurant_id: 'rest-1',
  branch_id: null,
  currency: 'USD',
  start_date: '2026-12-09',
  end_date: '2026-12-15',
  granularity: 'daily',
  total_revenue: '480.0000',
  total_units_sold: '40.0000',
  total_sales_line_count: 10,
  completed_orders: 8,
  completed_revenue: '480.0000',
  average_order_value: '60.0000',
  comparison: {
    previous_start_date: '2026-12-02',
    previous_end_date: '2026-12-08',
    previous_revenue: '400.0000',
    previous_units_sold: '32.0000',
    previous_sales_line_count: 8,
    previous_completed_orders: 6,
    revenue_change_pct: '20.00',
    units_change_pct: '25.00',
    orders_change_pct: '33.33',
  },
  time_series: [
    {
      period_start: '2026-12-15',
      period_end: '2026-12-15',
      label: 'Dec 15',
      revenue: '480.0000',
      units_sold: '40.0000',
      sales_line_count: 10,
      completed_orders: 8,
    },
  ],
  source_breakdown: [
    {
      source: 'import',
      revenue: '480.0000',
      units_sold: '40.0000',
      sales_line_count: 10,
      revenue_share_pct: '100.00',
    },
  ],
  branch_comparison: [],
  top_items: [],
  low_items: [],
  category_breakdown: [],
}

beforeEach(() => {
  localStorage.setItem('bizmind.active_restaurant_id', 'rest-1')
  vi.mocked(getRestaurants).mockResolvedValue([ownerRestaurant])
  vi.mocked(getBranches).mockResolvedValue(branches)
  vi.mocked(getSalesImports).mockResolvedValue([])
  vi.mocked(getSalesAnalytics).mockResolvedValue(sampleAnalytics)
  vi.mocked(downloadExcelTemplate).mockResolvedValue(new Blob(['xlsx']))
  vi.mocked(previewExcelData).mockResolvedValue({
    dataset_type: 'sales',
    filename: 'sales.xlsx',
    file_type: 'xlsx',
    sheets: ['Sales', 'Expenses'],
    selected_sheet: 'Sales',
    columns: ['Date', 'Product', 'Qty', 'Price'],
    inferred_types: { Date: 'date', Product: 'text', Qty: 'number', Price: 'number' },
    suggested_mapping: {
      business_date: 'Date',
      item_name: 'Product',
      quantity: 'Qty',
      unit_price: 'Price',
    },
    required_fields: ['business_date', 'item_name', 'quantity', 'unit_price'],
    optional_fields: [],
    sample_rows: [{ Date: '2026-12-15', Product: 'Latte', Qty: '10', Price: '4.50' }],
    total_rows: 1,
    valid_rows: 1,
    rejected_rows: 0,
    duplicate_rows: 0,
    is_duplicate_batch: false,
    can_import: true,
    row_errors: [],
  })
  vi.mocked(commitExcelData).mockResolvedValue({
    import_batch_id: 'batch-1',
    dataset_type: 'sales',
    filename: 'sales.xlsx [Sales:sales]',
    selected_sheet: 'Sales',
    branch_id: 'branch-1',
    imported_rows: 1,
    skipped_duplicates: 0,
    created_at: '2026-12-15T10:00:00Z',
  })
  vi.mocked(getAnalyticsCharts).mockResolvedValue({
    restaurant_id: 'rest-1',
    branch_id: null,
    start_date: '2026-12-09',
    end_date: '2026-12-15',
    granularity: 'daily',
    currency: 'USD',
    charts: [
      {
        id: 'revenue-profit-summary',
        chart_type: 'bar',
        title: 'Revenue, operating costs & net result',
        labels: ['Revenue', 'Expenses'],
        datasets: [{ label: 'USD', data: [480, 120] }],
      },
    ],
  })
  vi.mocked(generateAiReport).mockResolvedValue({
    restaurant_id: 'rest-1',
    branch_id: null,
    start_date: '2026-12-09',
    end_date: '2026-12-15',
    currency: 'USD',
    question: 'What actions could improve profitability?',
    executive_summary: 'Revenue grew 20% with healthy operating margin.',
    key_metrics: [{ label: 'Revenue', value: 'USD 480.0000' }],
    charts: [],
    identified_trends: ['Sales up 20%'],
    observations: ['[INFO] Sales activity tracked'],
    recommended_actions: ['[LOW] Monitor stock'],
    uncertainty_notes: [],
    llm_used: true,
    model_name: 'qwen3:8b',
  })
  vi.mocked(exportAiReportXlsx).mockResolvedValue(new Blob(['xlsx']))
  Object.defineProperty(URL, 'createObjectURL', {
    writable: true,
    value: vi.fn(() => 'blob:mock'),
  })
  Object.defineProperty(URL, 'revokeObjectURL', {
    writable: true,
    value: vi.fn(),
  })
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.clearAllMocks()
})

it('previews and commits multi-sheet Excel upload on ImportPage', async () => {
  const user = userEvent.setup()
  render(
    <AuthContext.Provider value={ownerAuth}>
      <MemoryRouter initialEntries={['/data']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  expect(await screen.findByRole('heading', { name: 'Import sales data' })).toBeTruthy()
  const fileInput = screen.getByLabelText('Choose a CSV or Excel file')
  const xlsxFile = new File(['mock-xlsx'], 'sales.xlsx', {
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  })
  fireEvent.change(fileInput, { target: { files: [xlsxFile] } })
  fireEvent.submit(fileInput.closest('form')!)

  expect(await screen.findByText('Excel preview — Sales')).toBeTruthy()
  expect(screen.getByText('Valid: 1')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: /Confirm & import 1 rows/i }))
  await waitFor(() => {
    expect(commitExcelData).toHaveBeenCalledTimes(1)
  })
})

it('renders structured charts, generates AI report, and exports Excel on AnalyticsPage', async () => {
  const user = userEvent.setup()
  render(
    <AuthContext.Provider value={ownerAuth}>
      <MemoryRouter initialEntries={['/analytics']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  expect(
    await screen.findByRole('heading', { name: 'Sales analytics' }, { timeout: 5000 }),
  ).toBeTruthy()
  expect(await screen.findByText('Revenue, operating costs & net result')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Generate AI report' }))
  expect(await screen.findByText('Revenue grew 20% with healthy operating margin.')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Download Excel report' }))
  await waitFor(() => {
    expect(exportAiReportXlsx).toHaveBeenCalledTimes(1)
  })
})
