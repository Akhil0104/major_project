import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import { getIngredients } from '../../api/intelligenceApi'
import {
  getBranchInventory,
  getInventoryTransactions,
  recordStockAdjustment,
  recordStockTransfer,
} from '../../api/inventoryApi'
import {
  addSupplierCatalogItem,
  approvePurchaseOrder,
  createSupplier,
  getProcurementAnalytics,
  getPurchaseOrderAudit,
  getPurchaseOrderReceipts,
  getPurchaseOrders,
  getReorderSuggestions,
  getSupplierCatalog,
  getSuppliers,
  receivePurchaseOrder,
  submitPurchaseOrder,
} from '../../api/procurementApi'
import { getRestaurants } from '../../api/restaurantApi'
import type {
  Branch,
  BranchStockSummary,
  Ingredient,
  InventoryTransactionRecord,
  PurchaseOrderRecord,
  Restaurant,
  SupplierRecord,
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

vi.mock('../../api/intelligenceApi', () => ({
  getIngredients: vi.fn(),
  createIngredient: vi.fn(),
  getWasteSummary: vi.fn(),
  getDemandForecast: vi.fn(),
  getMenuProfitability: vi.fn(),
  getIngredientPlan: vi.fn(),
}))

vi.mock('../../api/inventoryApi', () => ({
  getBranchInventory: vi.fn(),
  updateBranchStockThresholds: vi.fn(),
  getInventoryTransactions: vi.fn(),
  recordStockAdjustment: vi.fn(),
  recordStockCount: vi.fn(),
  recordStockTransfer: vi.fn(),
}))

vi.mock('../../api/procurementApi', () => ({
  getSuppliers: vi.fn(),
  createSupplier: vi.fn(),
  updateSupplier: vi.fn(),
  getSupplierCatalog: vi.fn(),
  addSupplierCatalogItem: vi.fn(),
  updateSupplierCatalogItem: vi.fn(),
  deleteSupplierCatalogItem: vi.fn(),
  getIngredientSuppliers: vi.fn(),
  getPurchaseOrders: vi.fn(),
  createPurchaseOrder: vi.fn(),
  updatePurchaseOrder: vi.fn(),
  approvePurchaseOrder: vi.fn(),
  rejectPurchaseOrder: vi.fn(),
  submitPurchaseOrder: vi.fn(),
  cancelPurchaseOrder: vi.fn(),
  receivePurchaseOrder: vi.fn(),
  getPurchaseOrderAudit: vi.fn(),
  getPurchaseOrderReceipts: vi.fn(),
  getProcurementAnalytics: vi.fn(),
  getReorderSuggestions: vi.fn(),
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

const ingredients: Ingredient[] = [
  { id: 'ing-1', name: 'Flour', unit: 'kg', unit_cost: '2.5000', current_stock: '8.0000' },
]

const sampleInventory: BranchStockSummary = {
  restaurant_id: 'rest-1',
  branch_id: null,
  currency: 'USD',
  total_items: 1,
  low_stock_count: 1,
  reorder_count: 1,
  total_stock_value: '20.0000',
  items: [
    {
      branch_id: 'branch-1',
      branch_name: 'Downtown',
      ingredient_id: 'ing-1',
      ingredient_name: 'Flour',
      unit: 'kg',
      unit_cost: '2.5000',
      current_stock: '8.0000',
      stock_value: '20.0000',
      low_stock_threshold: '10.0000',
      reorder_level: '12.0000',
      is_low_stock: true,
      needs_reorder: true,
      updated_at: '2026-12-15T10:00:00Z',
    },
  ],
}

const sampleTx: InventoryTransactionRecord = {
  id: 'tx-1',
  restaurant_id: 'rest-1',
  branch_id: 'branch-1',
  ingredient_id: 'ing-1',
  purchase_order_item_id: null,
  order_item_id: null,
  waste_record_id: null,
  transfer_group_id: null,
  movement_type: 'adjustment',
  quantity_delta: '8.0000',
  occurred_at: '2026-12-15T10:00:00Z',
  note: 'Opening stock',
  created_at: '2026-12-15T10:00:00Z',
  branch_name: 'Downtown',
  ingredient_name: 'Flour',
  unit: 'kg',
}

const sampleSupplier: SupplierRecord = {
  id: 'sup-1',
  restaurant_id: 'rest-1',
  name: 'Fresh Mills',
  email: 'orders@freshmills.example',
  phone: null,
  is_active: true,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
}

const samplePo: PurchaseOrderRecord = {
  id: 'po-1',
  restaurant_id: 'rest-1',
  branch_id: 'branch-1',
  supplier_id: 'sup-1',
  status: 'draft',
  currency: 'USD',
  ordered_at: '2026-12-15T09:00:00Z',
  expected_at: null,
  received_at: null,
  notes: null,
  created_at: '2026-12-15T09:00:00Z',
  updated_at: '2026-12-15T09:00:00Z',
  branch_name: 'Downtown',
  supplier_name: 'Fresh Mills',
  total_ordered_cost: '25.0000',
  items: [
    {
      id: 'poi-1',
      restaurant_id: 'rest-1',
      purchase_order_id: 'po-1',
      ingredient_id: 'ing-1',
      quantity_ordered: '10.0000',
      unit_cost: '2.5000',
      created_at: '2026-12-15T09:00:00Z',
      ingredient_name: 'Flour',
      unit: 'kg',
      quantity_received: '0.0000',
      remaining_quantity: '10.0000',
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
  vi.mocked(getIngredients).mockResolvedValue(ingredients)
  vi.mocked(getBranchInventory).mockResolvedValue(sampleInventory)
  vi.mocked(getInventoryTransactions).mockResolvedValue([sampleTx])
  vi.mocked(recordStockAdjustment).mockResolvedValue(sampleTx)
  vi.mocked(recordStockTransfer).mockResolvedValue({
    transfer_group_id: 'tg-1',
    out_transaction: sampleTx,
    in_transaction: sampleTx,
  })
  vi.mocked(getSuppliers).mockResolvedValue([sampleSupplier])
  vi.mocked(createSupplier).mockResolvedValue(sampleSupplier)
  vi.mocked(getSupplierCatalog).mockResolvedValue([])
  vi.mocked(addSupplierCatalogItem).mockResolvedValue({
    id: 'cat-1',
    restaurant_id: 'rest-1',
    supplier_id: 'sup-1',
    ingredient_id: 'ing-1',
    supplier_sku: 'SKU-1',
    purchase_unit: 'kg',
    unit_price: '2.5000',
    min_order_quantity: '1.0000',
    lead_time_days: 2,
    is_preferred: true,
    created_at: '2026-12-15T09:00:00Z',
    updated_at: '2026-12-15T09:00:00Z',
    supplier_name: 'Fresh Mills',
    ingredient_name: 'Flour',
    ingredient_unit: 'kg',
  })
  vi.mocked(getPurchaseOrders).mockResolvedValue([samplePo])
  vi.mocked(approvePurchaseOrder).mockResolvedValue({ ...samplePo, status: 'approved' })
  vi.mocked(submitPurchaseOrder).mockResolvedValue({ ...samplePo, status: 'submitted' })
  vi.mocked(receivePurchaseOrder).mockResolvedValue({ ...samplePo, status: 'received' })
  vi.mocked(getPurchaseOrderAudit).mockResolvedValue([])
  vi.mocked(getPurchaseOrderReceipts).mockResolvedValue([])
  vi.mocked(getProcurementAnalytics).mockResolvedValue({
    restaurant_id: 'rest-1',
    branch_id: null,
    currency: 'USD',
    total_po_count: 1,
    open_po_count: 1,
    partially_received_count: 0,
    received_po_count: 0,
    total_ordered_spend: '25.0000',
    total_received_spend: '0.0000',
    by_supplier: [],
    by_branch: [],
    by_ingredient: [],
  })
  vi.mocked(getReorderSuggestions).mockResolvedValue({
    restaurant_id: 'rest-1',
    branch_id: 'branch-1',
    currency: 'USD',
    forecast_run_id: null,
    horizon_days: null,
    items: [
      {
        ingredient_id: 'ing-1',
        ingredient_name: 'Flour',
        unit: 'kg',
        current_stock: '8.0000',
        on_order_quantity: '0.0000',
        forecast_requirement: '15.0000',
        reorder_level: '12.0000',
        suggested_quantity: '7.0000',
        preferred_supplier_id: 'sup-1',
        preferred_supplier_name: 'Fresh Mills',
        unit_price: '2.5000',
        estimated_cost: '17.5000',
        lead_time_days: 2,
      },
    ],
  })
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.clearAllMocks()
})

it('renders InventoryPage branch stock, low-stock badge, and records stock adjustment', async () => {
  const user = userEvent.setup()
  renderRoute('/inventory')

  expect(await screen.findByRole('heading', { name: 'Branch inventory' })).toBeTruthy()
  expect(await screen.findByText('Low stock')).toBeTruthy()
  expect(screen.getAllByText('USD 20.00').length).toBeGreaterThanOrEqual(2)
  expect(screen.getByText('Opening stock')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Adjust stock' }))
  await user.type(screen.getByLabelText('Quantity delta (positive or negative)'), '5')
  await user.click(screen.getByRole('button', { name: 'Save' }))

  await waitFor(() => {
    expect(recordStockAdjustment).toHaveBeenCalledWith(
      'rest-1',
      expect.objectContaining({
        branch_id: 'branch-1',
        ingredient_id: 'ing-1',
        quantity_delta: '5',
      }),
    )
  })
})

it('renders InventoryPage loading, error, and analyst read-only states', async () => {
  vi.mocked(getBranchInventory).mockRejectedValueOnce(makeAxiosError(500, 'Inventory unavailable'))

  renderRoute('/inventory')
  expect(await screen.findByText('Inventory unavailable')).toBeTruthy()

  vi.mocked(getBranchInventory).mockResolvedValueOnce({
    ...sampleInventory,
    total_items: 0,
    items: [],
  })
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('No matching inventory records')).toBeTruthy()

  cleanup()
  vi.mocked(getRestaurants).mockResolvedValue([analystRestaurant])
  renderRoute('/inventory')
  expect(await screen.findByText('View only')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Adjust stock' })).toBeNull()
})

it('renders SuppliersPage and creates a supplier', async () => {
  const user = userEvent.setup()
  renderRoute('/suppliers')

  expect(await screen.findByRole('heading', { name: 'Suppliers' })).toBeTruthy()
  expect(await screen.findByText('Fresh Mills')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Add supplier' }))
  await user.type(screen.getByLabelText('Supplier name'), 'Valley Dairy')
  await user.click(screen.getByRole('button', { name: 'Save supplier' }))

  await waitFor(() => {
    expect(createSupplier).toHaveBeenCalledWith(
      'rest-1',
      expect.objectContaining({ name: 'Valley Dairy' }),
    )
  })
})

it('renders PurchasesPage, submits a draft PO, and confirms receiving', async () => {
  const user = userEvent.setup()
  renderRoute('/purchases')

  expect(await screen.findByRole('heading', { name: 'Purchase orders' })).toBeTruthy()
  expect(await screen.findByText('Fresh Mills')).toBeTruthy()

  vi.mocked(getPurchaseOrders).mockResolvedValue([{ ...samplePo, status: 'submitted' }])
  await user.click(screen.getByRole('button', { name: 'Submit' }))
  await waitFor(() => {
    expect(submitPurchaseOrder).toHaveBeenCalledWith('rest-1', 'po-1')
  })

  await user.click(await screen.findByRole('button', { name: 'Receive' }))
  await user.click(screen.getByRole('button', { name: 'Confirm receipt' }))
  await waitFor(() => {
    expect(receivePurchaseOrder).toHaveBeenCalledWith(
      'rest-1',
      'po-1',
      expect.objectContaining({
        items: [{ purchase_order_item_id: 'poi-1', quantity_received: '10.0000' }],
      }),
    )
  })
})

it('manages supplier catalog items on SuppliersPage', async () => {
  const user = userEvent.setup()
  renderRoute('/suppliers')

  await user.click(await screen.findByRole('button', { name: 'Catalog' }))
  expect(await screen.findByText('Fresh Mills — Ingredient catalog')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Add to catalog' }))
  await waitFor(() => {
    expect(addSupplierCatalogItem).toHaveBeenCalledWith(
      'rest-1',
      'sup-1',
      expect.objectContaining({ ingredient_id: 'ing-1' }),
    )
  })
})

it('shows procurement analytics, approves draft PO, and opens PO history', async () => {
  const user = userEvent.setup()
  renderRoute('/purchases')

  expect(await screen.findByText('Ordered spend')).toBeTruthy()
  expect(screen.getAllByText('USD 25.00').length).toBeGreaterThanOrEqual(2)

  await user.click(screen.getByRole('button', { name: 'Approve' }))
  await waitFor(() => {
    expect(approvePurchaseOrder).toHaveBeenCalledWith('rest-1', 'po-1')
  })

  await user.click(screen.getByRole('button', { name: 'History' }))
  await waitFor(() => {
    expect(getPurchaseOrderAudit).toHaveBeenCalledWith('rest-1', 'po-1')
    expect(getPurchaseOrderReceipts).toHaveBeenCalledWith('rest-1', 'po-1')
  })
})
