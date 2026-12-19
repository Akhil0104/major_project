import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { getSales, getSalesSummary, updateSale, voidSale } from '../../api/salesApi'
import type { Branch, Restaurant, SaleRecord, SalesSummary } from '../../api/types'
import SalesPage from './SalesPage'

vi.mock('../../api/salesApi', () => ({
  createSale: vi.fn(),
  getSales: vi.fn(),
  getSalesSummary: vi.fn(),
  updateSale: vi.fn(),
  voidSale: vi.fn(),
}))

vi.mock('../workspace/useWorkspace', () => ({
  useWorkspace: () => ({
    restaurant: {
      id: 'rest-1',
      name: 'Bistro',
      timezone: 'UTC',
      currency: 'USD',
      role: 'owner',
    } satisfies Restaurant,
    branches: [
      {
        id: 'branch-1',
        restaurant_id: 'rest-1',
        name: 'Downtown',
        timezone: null,
        address: null,
        phone: null,
        is_active: true,
        created_at: '2026-12-01T00:00:00Z',
        updated_at: null,
      } satisfies Branch,
    ],
    selectedBranchId: '',
  }),
}))

const mockGetSales = vi.mocked(getSales)
const mockGetSalesSummary = vi.mocked(getSalesSummary)
const mockUpdateSale = vi.mocked(updateSale)
const mockVoidSale = vi.mocked(voidSale)

const baseSummary: SalesSummary = {
  restaurant_id: 'rest-1',
  branch_id: null,
  start_date: '2026-12-01',
  end_date: '2026-12-17',
  currency: 'USD',
  revenue: '45.00',
  units_sold: '3',
  sales_line_count: 2,
  latest_business_date: '2026-12-10',
}

const manualSale: SaleRecord = {
  id: 'sale-1',
  business_date: '2026-12-10',
  branch_id: 'branch-1',
  branch_name: 'Downtown',
  item_name: 'Margherita Pizza',
  quantity: '2',
  unit_price: '15.00',
  total_amount: '30.00',
  source: 'manual',
}

const orderSale: SaleRecord = {
  id: 'sale-2',
  business_date: '2026-12-10',
  branch_id: 'branch-1',
  branch_name: 'Downtown',
  item_name: 'Order Salad',
  quantity: '1',
  unit_price: '15.00',
  total_amount: '15.00',
  source: 'order',
  order_item_id: 'oi-1',
}

beforeEach(() => {
  mockGetSales.mockResolvedValue([manualSale, orderSale])
  mockGetSalesSummary.mockResolvedValue(baseSummary)
  mockUpdateSale.mockResolvedValue({ ...manualSale, quantity: '3', total_amount: '45.00' })
  mockVoidSale.mockResolvedValue({ ...manualSale })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it('supports editing and voiding eligible sales while protecting order-settled sales', async () => {
  const user = userEvent.setup()
  render(
    <MemoryRouter>
      <SalesPage />
    </MemoryRouter>,
  )

  expect(await screen.findByText('Margherita Pizza')).toBeTruthy()
  expect(screen.getByText('Managed by Order')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Edit Margherita Pizza' }))
  const qtyInputs = screen.getAllByLabelText('Quantity')
  await user.clear(qtyInputs[qtyInputs.length - 1])
  await user.type(qtyInputs[qtyInputs.length - 1], '3')
  await user.click(screen.getByRole('button', { name: 'Save changes' }))

  await waitFor(() => {
    expect(mockUpdateSale).toHaveBeenCalledWith(
      'rest-1',
      'sale-1',
      expect.objectContaining({ quantity: '3' }),
    )
  })

  await user.click(screen.getByRole('button', { name: 'Void Margherita Pizza' }))
  await user.click(screen.getByRole('button', { name: 'Confirm void' }))

  await waitFor(() => {
    expect(mockVoidSale).toHaveBeenCalledWith('rest-1', 'sale-1', undefined)
  })
})

it('refreshes sales data when switching day, month, and year presets', async () => {
  const user = userEvent.setup()
  render(
    <MemoryRouter>
      <SalesPage initialTab="overview" />
    </MemoryRouter>,
  )

  expect(await screen.findByText('Daily sales breakdown')).toBeTruthy()
  mockGetSales.mockClear()

  await user.selectOptions(screen.getByLabelText('Date range'), 'today')
  await waitFor(() => {
    expect(mockGetSales).toHaveBeenCalled()
  })
  const todayCall = mockGetSales.mock.calls[mockGetSales.mock.calls.length - 1][1]
  expect(todayCall?.start_date).toBe(todayCall?.end_date)
  expect(todayCall?.limit).toBe(2000)

  await user.selectOptions(screen.getByLabelText('Date range'), 'year')
  await waitFor(() => {
    const yearCall = mockGetSales.mock.calls[mockGetSales.mock.calls.length - 1][1]
    expect(yearCall?.start_date?.endsWith('-01-01')).toBe(true)
  })

  await user.click(screen.getByRole('tab', { name: 'Yearly' }))
  expect(await screen.findByText('Yearly sales summary')).toBeTruthy()
})
