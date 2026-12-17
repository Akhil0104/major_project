import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import { getMenuItems } from '../../api/menuItemApi'
import {
  addOrderItem,
  cancelOrder,
  completeOrder,
  createOrder,
  deleteOrderItem,
  getCustomers,
  getOrder,
  getOrderAuditEvents,
  getOrders,
  getOrderSummary,
  updateOrderItem,
} from '../../api/ordersApi'
import { getRestaurants } from '../../api/restaurantApi'
import {
  createSale,
  getSales,
  getSalesImports,
  getSalesSummary,
  importSales,
  previewSalesImport,
} from '../../api/salesApi'
import type {
  Branch,
  Customer,
  ImportBatchRecord,
  MenuItem,
  Order,
  OrderAuditEvent,
  OrderSummary,
  Restaurant,
  SaleRecord,
  SalesSummary,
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

vi.mock('../../api/menuItemApi', () => ({
  getMenuItems: vi.fn(),
  getMenuItem: vi.fn(),
  createMenuItemRecord: vi.fn(),
  updateMenuItem: vi.fn(),
}))

vi.mock('../../api/ordersApi', () => ({
  getCustomers: vi.fn(),
  createCustomer: vi.fn(),
  getOrders: vi.fn(),
  getOrder: vi.fn(),
  getOrderAuditEvents: vi.fn(),
  createOrder: vi.fn(),
  updateOrder: vi.fn(),
  addOrderItem: vi.fn(),
  updateOrderItem: vi.fn(),
  deleteOrderItem: vi.fn(),
  completeOrder: vi.fn(),
  cancelOrder: vi.fn(),
  getOrderSummary: vi.fn(),
}))

vi.mock('../../api/salesApi', () => ({
  getSales: vi.fn(),
  getSalesSummary: vi.fn(),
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

const menuItems: MenuItem[] = [
  {
    id: 'item-1',
    restaurant_id: 'rest-1',
    category_id: 'cat-1',
    category_name: 'Mains',
    name: 'Pasta',
    selling_price: '15.0000',
    recipe_line_count: 1,
  },
  {
    id: 'item-2',
    restaurant_id: 'rest-1',
    category_id: null,
    category_name: null,
    name: 'Lemonade',
    selling_price: '4.5000',
    recipe_line_count: 0,
  },
]

const customers: Customer[] = [
  {
    id: 'cust-1',
    restaurant_id: 'rest-1',
    name: 'Alice Mercer',
    email: 'alice@example.com',
    phone: null,
    created_at: '2026-01-05T10:00:00Z',
    updated_at: '2026-01-05T10:00:00Z',
  },
]

const openOrder: Order = {
  id: 'ord-1',
  restaurant_id: 'rest-1',
  branch_id: 'branch-1',
  branch_name: 'Downtown',
  customer_id: 'cust-1',
  customer_name: 'Alice Mercer',
  order_number: 'POS-1001',
  currency: 'USD',
  status: 'open',
  source: 'pos',
  business_date: '2026-12-15',
  ordered_at: '2026-12-15T12:00:00Z',
  completed_at: null,
  created_at: '2026-12-15T12:00:00Z',
  updated_at: '2026-12-15T12:00:00Z',
  subtotal: '30.0000',
  discount_total: '0.0000',
  tax_total: '0.0000',
  total_amount: '30.0000',
  items: [
    {
      id: 'line-1',
      restaurant_id: 'rest-1',
      order_id: 'ord-1',
      menu_item_id: 'item-1',
      item_name: 'Pasta',
      quantity: '2.0000',
      unit_price: '15.0000',
      discount_amount: '0.0000',
      tax_amount: '0.0000',
      line_subtotal: '30.0000',
      line_total: '30.0000',
      created_at: '2026-12-15T12:00:00Z',
    },
  ],
}

const completedOrder: Order = {
  ...openOrder,
  id: 'ord-2',
  branch_id: 'branch-2',
  branch_name: 'Patio',
  order_number: 'MAN-2002',
  status: 'completed',
  source: 'manual',
  completed_at: '2026-12-15T13:00:00Z',
}

const orderSummary: OrderSummary = {
  restaurant_id: 'rest-1',
  branch_id: null,
  start_date: '2026-11-16',
  end_date: '2026-12-15',
  currency: 'USD',
  open_orders: 1,
  completed_orders: 1,
  cancelled_orders: 0,
  total_orders: 2,
  completed_revenue: '30.0000',
  average_order_value: '30.0000',
  daily_counts: [{ business_date: '2026-12-15', order_count: 1, revenue: '30.0000' }],
  category_sales: [
    { category_id: 'cat-1', category_name: 'Mains', units_sold: '2.0000', revenue: '30.0000' },
  ],
}

const salesLines: SaleRecord[] = [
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

const salesSummary: SalesSummary = {
  restaurant_id: 'rest-1',
  branch_id: null,
  start_date: '2026-11-16',
  end_date: '2026-12-15',
  currency: 'USD',
  revenue: '30.0000',
  units_sold: '2.0000',
  sales_line_count: 1,
  latest_business_date: '2026-12-15',
}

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
  vi.mocked(getMenuItems).mockResolvedValue(menuItems)
  vi.mocked(getCustomers).mockResolvedValue(customers)
  vi.mocked(getOrders).mockResolvedValue([openOrder, completedOrder])
  vi.mocked(getOrder).mockResolvedValue(openOrder)
  vi.mocked(getOrderAuditEvents).mockResolvedValue([])
  vi.mocked(getOrderSummary).mockResolvedValue(orderSummary)
  vi.mocked(getSales).mockResolvedValue(salesLines)
  vi.mocked(getSalesSummary).mockResolvedValue(salesSummary)
  vi.mocked(getSalesImports).mockResolvedValue([])
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it('shows loading, empty, and error states on OrdersPage', async () => {
  let resolveOrders: ((list: Order[]) => void) | undefined
  vi.mocked(getOrders).mockImplementationOnce(
    () =>
      new Promise<Order[]>((resolve) => {
        resolveOrders = resolve
      }),
  )

  renderRoute('/orders')
  expect(await screen.findByText('Loading orders...')).toBeTruthy()

  resolveOrders?.([])
  expect(await screen.findByRole('heading', { name: 'No orders yet' })).toBeTruthy()

  vi.mocked(getOrders).mockRejectedValueOnce(makeAxiosError(500, 'Could not load orders.'))
  fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Could not load orders.')
})

it('creates an order, validates fields, handles 409 duplicate order_number, and completes orders', async () => {
  const user = userEvent.setup()

  vi.mocked(createOrder)
    .mockRejectedValueOnce(
      makeAxiosError(409, 'An order with this order number already exists in this branch.'),
    )
    .mockResolvedValueOnce(openOrder)
  vi.mocked(completeOrder).mockResolvedValueOnce({ ...openOrder, status: 'completed' })

  renderRoute('/orders')
  expect(await screen.findByRole('link', { name: 'POS-1001' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Create order' }))
  const dialog = screen.getByRole('dialog', { name: 'Create order' })

  await user.type(within(dialog).getByLabelText('Order number (optional)'), 'POS-1001')
  await user.click(within(dialog).getByRole('button', { name: 'Create order' }))

  expect((await within(dialog).findByRole('alert')).textContent).toContain(
    'An order with this order number already exists in this branch.',
  )

  await user.clear(within(dialog).getByLabelText('Order number (optional)'))
  await user.type(within(dialog).getByLabelText('Order number (optional)'), 'POS-1009')
  await user.click(within(dialog).getByRole('button', { name: 'Create order' }))

  await waitFor(() => {
    expect(createOrder).toHaveBeenLastCalledWith(
      'rest-1',
      expect.objectContaining({
        branch_id: 'branch-1',
        order_number: 'POS-1009',
        source: 'pos',
        items: [{ menu_item_id: 'item-1', quantity: '1', discount_amount: '0', tax_amount: '0' }],
      }),
    )
  })

  // Quick complete action from OrdersPage table
  await user.click(screen.getByRole('button', { name: 'Complete order POS-1001' }))
  const confirm = screen.getByRole('dialog', { name: 'Complete order?' })
  await user.click(within(confirm).getByRole('button', { name: 'Complete order' }))

  await waitFor(() => {
    expect(completeOrder).toHaveBeenCalledWith('rest-1', 'ord-1')
  })
})

it('manages order items, completion lock, and analyst read-only mode on OrderDetailPage', async () => {
  const user = userEvent.setup()

  const withAddedLemonade: Order = {
    ...openOrder,
    subtotal: '34.5000',
    total_amount: '34.5000',
    items: [
      ...openOrder.items,
      {
        id: 'line-2',
        restaurant_id: 'rest-1',
        order_id: 'ord-1',
        menu_item_id: 'item-2',
        item_name: 'Lemonade',
        quantity: '1.0000',
        unit_price: '4.5000',
        discount_amount: '0.0000',
        tax_amount: '0.0000',
        line_subtotal: '4.5000',
        line_total: '4.5000',
        created_at: '2026-12-15T12:05:00Z',
      },
    ],
  }
  const cancelledOrder: Order = { ...withAddedLemonade, status: 'cancelled' }

  vi.mocked(addOrderItem).mockResolvedValueOnce(withAddedLemonade)
  vi.mocked(updateOrderItem).mockResolvedValueOnce(withAddedLemonade)
  vi.mocked(deleteOrderItem).mockResolvedValueOnce(openOrder)
  vi.mocked(cancelOrder).mockResolvedValueOnce(cancelledOrder)

  renderRoute('/orders/ord-1')

  expect(await screen.findByRole('heading', { name: 'POS-1001' })).toBeTruthy()
  expect(screen.getByText('Pasta')).toBeTruthy()

  // Add item
  await user.selectOptions(screen.getByLabelText('Menu item *'), 'item-2')
  await user.click(screen.getByRole('button', { name: 'Add line' }))

  await waitFor(() => {
    expect(addOrderItem).toHaveBeenCalledWith('rest-1', 'ord-1', {
      menu_item_id: 'item-2',
      quantity: '1',
      discount_amount: '0',
      tax_amount: '0',
    })
  })
  expect(await screen.findByText('Lemonade')).toBeTruthy()

  // Cancel order locks editing controls
  await user.click(screen.getByRole('button', { name: 'Cancel order' }))
  const cancelConfirm = screen.getByRole('dialog', { name: 'Cancel order?' })
  await user.click(within(cancelConfirm).getByRole('button', { name: 'Cancel order' }))

  expect(await screen.findByText(/locked against further edits/i)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Complete order' })).toBeNull()

  // Analyst view is strictly read-only
  cleanup()
  vi.mocked(getRestaurants).mockResolvedValue([analystRestaurant])
  vi.mocked(getOrder).mockResolvedValue(openOrder)
  renderRoute('/orders/ord-1')

  expect(await screen.findByRole('heading', { name: 'POS-1001' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Complete order' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Add line' })).toBeNull()
})

it('renders branch-aware SalesPage history, filters, and records branch sales', async () => {
  const user = userEvent.setup()
  const newSale: SaleRecord = {
    id: 'sale-2',
    business_date: '2026-12-15',
    branch_id: 'branch-1',
    branch_name: 'Downtown',
    item_name: 'Espresso',
    quantity: '3',
    unit_price: '4.50',
    total_amount: '13.5000',
  }
  vi.mocked(createSale).mockResolvedValueOnce(newSale)

  renderRoute('/sales')

  expect(await screen.findByRole('heading', { name: 'Sales Management' })).toBeTruthy()
  expect(await screen.findByText('Pasta')).toBeTruthy()

  await user.selectOptions(screen.getByLabelText('Branch (optional)'), 'branch-1')
  await user.type(screen.getByLabelText('Menu item *'), 'Espresso')
  await user.clear(screen.getByLabelText('Quantity *'))
  await user.type(screen.getByLabelText('Quantity *'), '3')
  await user.type(screen.getByLabelText('Unit price (USD) *'), '4.50')
  await user.click(screen.getByRole('button', { name: 'Save sale' }))

  await waitFor(() => {
    expect(createSale).toHaveBeenCalledWith(
      'rest-1',
      expect.objectContaining({
        branch_id: 'branch-1',
        item_name: 'Espresso',
        quantity: '3',
        unit_price: '4.50',
      }),
    )
  })
  expect(await screen.findByText(/Saved sale for "Espresso"/)).toBeTruthy()
})

it('submits cancellation reason and displays audit history on OrderDetailPage', async () => {
  const user = userEvent.setup()
  const cancelledWithReason: Order = {
    ...openOrder,
    status: 'cancelled',
    cancelled_at: '2026-12-15T14:00:00Z',
    cancellation_reason: 'Customer left before prep',
  }
  const initialEvents: OrderAuditEvent[] = [
    {
      id: 'audit-1',
      restaurant_id: 'rest-1',
      actor_id: 'user-1',
      actor_email_snapshot: 'owner@example.com',
      entity_type: 'order',
      entity_id: 'ord-1',
      action: 'create',
      changes: { item_count: 1 },
      occurred_at: '2026-12-15T12:00:00Z',
    },
  ]
  const afterCancelEvents: OrderAuditEvent[] = [
    ...initialEvents,
    {
      id: 'audit-2',
      restaurant_id: 'rest-1',
      actor_id: 'user-1',
      actor_email_snapshot: 'owner@example.com',
      entity_type: 'order',
      entity_id: 'ord-1',
      action: 'cancel',
      changes: { cancellation_reason: 'Customer left before prep' },
      occurred_at: '2026-12-15T14:00:00Z',
    },
  ]

  vi.mocked(getOrderAuditEvents)
    .mockResolvedValueOnce(initialEvents)
    .mockResolvedValueOnce(afterCancelEvents)
  vi.mocked(cancelOrder).mockResolvedValueOnce(cancelledWithReason)

  renderRoute('/orders/ord-1')

  expect(await screen.findByRole('heading', { name: 'POS-1001' })).toBeTruthy()
  expect(screen.getByText('Audit history')).toBeTruthy()
  expect(screen.getAllByText('owner@example.com').length).toBeGreaterThanOrEqual(2)

  await user.click(screen.getByRole('button', { name: 'Cancel order' }))
  const modal = screen.getByRole('dialog', { name: 'Cancel order?' })
  await user.type(
    within(modal).getByLabelText('Cancellation reason (optional)'),
    'Customer left before prep',
  )
  await user.click(within(modal).getByRole('button', { name: 'Cancel order' }))

  await waitFor(() => {
    expect(cancelOrder).toHaveBeenCalledWith('rest-1', 'ord-1', 'Customer left before prep')
  })
  expect(await screen.findByText('Customer left before prep')).toBeTruthy()
})

it('shows sale source badges and CSV import batch history on ImportPage', async () => {
  const batches: ImportBatchRecord[] = [
    {
      id: 'batch-1',
      restaurant_id: 'rest-1',
      branch_id: 'branch-1',
      branch_name: 'Downtown',
      filename: 'daily.csv',
      row_count: 4,
      file_sha256: 'abc123def4567890abc123def4567890abc123def4567890abc123def4567890',
      created_at: '2026-12-15T11:00:00Z',
    },
  ]
  vi.mocked(getSalesImports).mockResolvedValue(batches)
  vi.mocked(previewSalesImport).mockResolvedValueOnce({
    valid: false,
    row_count: 1,
    issues: [{ row: 0, message: 'This CSV file has already been imported for this scope.' }],
  })
  vi.mocked(importSales).mockRejectedValueOnce(
    makeAxiosError(409, 'This CSV file has already been imported for this scope.'),
  )

  renderRoute('/sales')
  expect(await screen.findByText('Order')).toBeTruthy()

  cleanup()
  renderRoute('/data')

  expect(await screen.findByText('Recent CSV import batches')).toBeTruthy()
  expect(await screen.findByText('daily.csv')).toBeTruthy()
  expect(screen.getByText('abc123def456...')).toBeTruthy()

  const csvFile = new File(
    ['business_date,item_name,quantity,unit_price\n2026-12-15,Pasta,1,15\n'],
    'daily.csv',
    { type: 'text/csv' },
  )
  const input = screen.getByLabelText(/Choose a CSV/) as HTMLInputElement
  fireEvent.change(input, { target: { files: [csvFile] } })
  const form = input.closest('form')
  expect(form).not.toBeNull()
  fireEvent.submit(form!)

  await waitFor(() => {
    expect(previewSalesImport).toHaveBeenCalled()
  })
  expect(
    await screen.findByText(/This CSV file has already been imported for this scope\./),
  ).toBeTruthy()
})
