import {
  CheckCircle2,
  ClipboardList,
  Eye,
  Plus,
  RefreshCw,
  ShoppingBasket,
  Trash2,
  XCircle,
} from 'lucide-react'
import { useCallback, useEffect, useId, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getMenuItems } from '../../api/menuItemApi'
import {
  cancelOrder,
  completeOrder,
  createOrder,
  getCustomers,
  getOrders,
  getOrderSummary,
} from '../../api/ordersApi'
import type {
  Branch,
  Customer,
  MenuItem,
  Order,
  OrderSource,
  OrderSummary,
} from '../../api/types'
import {
  ConfirmationDialog,
  DataTable,
  DateRangeSelector,
  EmptyState,
  ErrorState,
  FilterDropdown,
  FormInput,
  FormSelect,
  Modal,
  PageHeader,
  Pagination,
  PrimaryButton,
  SearchBar,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
  type DateRangePreset,
} from '../../components/ui'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { TableSkeleton } from '../../components/Skeletons'
import {
  formatMoney,
  isValidNonNegativeDecimal,
  isValidPositiveDecimal,
} from '../menu/menuEngineering'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'

const PAGE_SIZE = 10

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

function orderStatusBadge(status: Order['status']) {
  if (status === 'completed') return <StatusBadge tone="success">Completed</StatusBadge>
  if (status === 'cancelled') return <StatusBadge tone="critical">Cancelled</StatusBadge>
  return <StatusBadge tone="info">Open</StatusBadge>
}

function OrdersPage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset, setDateRangePreset } =
    useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const preset = setDateRangePreset ? dateRangePreset : localPreset
  const setPreset = setDateRangePreset ?? setLocalPreset
  const { current } = useMemo(() => dashboardDateRanges(preset), [preset])

  const [orders, setOrders] = useState<Order[]>([])
  const [summary, setSummary] = useState<OrderSummary | null>(null)
  const [menuItems, setMenuItems] = useState<MenuItem[]>([])
  const [customers, setCustomers] = useState<Customer[]>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const branchScopeKey = `${restaurant.id}:${selectedBranchId}`
  const [branchSelection, setBranchSelection] = useState<{ syncKey: string; value: string }>({
    syncKey: branchScopeKey,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchSelection.syncKey === branchScopeKey
      ? branchSelection.value
      : selectedBranchId || 'all'
  const [statusFilter, setStatusFilter] = useState<string>('all')
  const [sourceFilter, setSourceFilter] = useState<string>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [page, setPage] = useState(1)

  const [createOpen, setCreateOpen] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [actionOrder, setActionOrder] = useState<{
    order: Order
    type: 'complete' | 'cancel'
  } | null>(null)
  const [cancelReason, setCancelReason] = useState('')
  const [actionBusy, setActionBusy] = useState(false)

  const activeBranchParam = branchFilter !== 'all' ? branchFilter : undefined

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [ordersList, summaryData, itemList, customerList] = await Promise.all([
        getOrders(restaurant.id, {
          branch_id: activeBranchParam,
          start_date: current.startDate,
          end_date: current.endDate,
        }),
        getOrderSummary(restaurant.id, current.startDate, current.endDate, activeBranchParam),
        getMenuItems(restaurant.id).catch(() => [] as MenuItem[]),
        getCustomers(restaurant.id).catch(() => [] as Customer[]),
      ])
      setOrders(ordersList)
      setSummary(summaryData)
      setMenuItems(itemList)
      setCustomers(customerList)
      setError(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, activeBranchParam, current.startDate, current.endDate])

  useEffect(() => {
    let active = true
    Promise.all([
      getOrders(restaurant.id, {
        branch_id: activeBranchParam,
        start_date: current.startDate,
        end_date: current.endDate,
      }),
      getOrderSummary(restaurant.id, current.startDate, current.endDate, activeBranchParam),
      getMenuItems(restaurant.id).catch(() => [] as MenuItem[]),
      getCustomers(restaurant.id).catch(() => [] as Customer[]),
    ])
      .then(([ordersList, summaryData, itemList, customerList]) => {
        if (active) {
          setOrders(ordersList)
          setSummary(summaryData)
          setMenuItems(itemList)
          setCustomers(customerList)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, activeBranchParam, current.startDate, current.endDate, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  const filteredOrders = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return orders.filter((order) => {
      if (statusFilter !== 'all' && order.status !== statusFilter) return false
      if (sourceFilter !== 'all' && order.source !== sourceFilter) return false
      if (!query) return true
      return (
        (order.order_number ?? '').toLowerCase().includes(query) ||
        (order.branch_name ?? '').toLowerCase().includes(query) ||
        (order.customer_name ?? '').toLowerCase().includes(query) ||
        order.id.toLowerCase().includes(query)
      )
    })
  }, [orders, statusFilter, sourceFilter, searchQuery])

  const pageCount = Math.max(1, Math.ceil(filteredOrders.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const pagedOrders = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredOrders.slice(start, start + PAGE_SIZE)
  }, [filteredOrders, currentPage])

  async function handleConfirmAction() {
    if (!actionOrder) return
    const { order, type } = actionOrder
    const reasonToSend = cancelReason
    setActionOrder(null)
    setCancelReason('')
    setActionBusy(true)
    setError(null)
    try {
      if (type === 'complete') {
        await completeOrder(restaurant.id, order.id)
        setToast(
          `Completed order ${order.order_number ?? order.id.slice(0, 8)} and recorded branch sales.`,
        )
      } else {
        await cancelOrder(restaurant.id, order.id, reasonToSend)
        setToast(`Cancelled order ${order.order_number ?? order.id.slice(0, 8)}.`)
      }
      await refreshData()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setActionBusy(false)
    }
  }

  const activeBranches = useMemo(
    () => branches.filter((branch) => branch.is_active),
    [branches],
  )

  const columns: Array<DataTableColumn<Order>> = [
    {
      key: 'order_number',
      header: 'Order',
      render: (order) => (
        <div className="space-y-0.5">
          <Link
            className="font-semibold text-bm-text transition hover:text-bm-blue-700"
            to={`/orders/${order.id}`}
          >
            {order.order_number ?? `#${order.id.slice(0, 8)}`}
          </Link>
          <p className="text-xs text-bm-muted">{order.customer_name ?? 'Walk-in customer'}</p>
        </div>
      ),
    },
    {
      key: 'branch',
      header: 'Branch',
      render: (order) => (
        <span className="text-sm font-medium text-bm-text">{order.branch_name ?? 'Branch'}</span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (order) => orderStatusBadge(order.status),
    },
    {
      key: 'source',
      header: 'Source',
      render: (order) => (
        <StatusBadge tone="neutral">{order.source.toUpperCase()}</StatusBadge>
      ),
    },
    {
      key: 'business_date',
      header: 'Date',
      render: (order) => <span className="text-sm text-bm-muted">{order.business_date}</span>,
    },
    {
      key: 'total',
      header: 'Total',
      render: (order) => (
        <div>
          <span className="font-semibold text-bm-text">
            {formatMoney(order.currency, order.total_amount)}
          </span>
          <p className="text-[11px] text-bm-muted">
            {order.items.length} {order.items.length === 1 ? 'item' : 'items'}
          </p>
        </div>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (order) => (
        <div className="flex flex-wrap items-center gap-2">
          <Link
            className="inline-flex min-h-8 items-center gap-1.5 rounded-lg border border-bm-border bg-white px-3 py-1 text-xs font-semibold text-bm-text transition hover:bg-bm-canvas"
            to={`/orders/${order.id}`}
          >
            <Eye aria-hidden="true" size={14} />
            Details
          </Link>
          {canManage && order.status === 'open' && (
            <>
              <SecondaryButton
                aria-label={`Complete order ${order.order_number ?? order.id}`}
                className="min-h-8 border-emerald-200 px-3 py-1 text-xs text-bm-success hover:bg-emerald-50"
                disabled={actionBusy}
                onClick={() => setActionOrder({ order, type: 'complete' })}
              >
                <CheckCircle2 aria-hidden="true" size={13} />
                Complete
              </SecondaryButton>
              <SecondaryButton
                aria-label={`Cancel order ${order.order_number ?? order.id}`}
                className="min-h-8 border-red-200 px-3 py-1 text-xs text-bm-critical hover:bg-red-50"
                disabled={actionBusy}
                onClick={() => {
                  setCancelReason('')
                  setActionOrder({ order, type: 'cancel' })
                }}
              >
                <XCircle aria-hidden="true" size={13} />
                Cancel
              </SecondaryButton>
            </>
          )}
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <>
            <DateRangeSelector
              onChange={(nextPreset) => {
                setPreset(nextPreset)
                setPage(1)
              }}
              value={preset}
            />
            <SecondaryButton disabled={loading} onClick={() => void refreshData()}>
              <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={15} />
              {loading ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
            {canManage && (
              <PrimaryButton
                disabled={activeBranches.length === 0 || menuItems.length === 0}
                onClick={() => setCreateOpen(true)}
              >
                <Plus aria-hidden="true" size={16} />
                Create order
              </PrimaryButton>
            )}
          </>
        }
        description={`Track branch-scoped customer orders (${current.startDate} through ${current.endDate}). Completing an order locks line items and posts net sales automatically.`}
        eyebrow={`${restaurant.name} · Branch operations`}
        title="Orders"
      />

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {!canManage && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
          Your role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can create, edit, complete, or cancel orders.
        </div>
      )}

      {canManage && (activeBranches.length === 0 || menuItems.length === 0) && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Orders require at least one active branch and one menu item.{' '}
          {activeBranches.length === 0 && (
            <Link className="font-semibold underline" to="/branches">
              Configure a branch
            </Link>
          )}
          {activeBranches.length === 0 && menuItems.length === 0 && ' and '}
          {menuItems.length === 0 && (
            <Link className="font-semibold underline" to="/menu">
              add menu items
            </Link>
          )}
          .
        </div>
      )}

      {summary && (
        <StaggerContainer className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StaggerItem>
            <StatCard
              detail={`${summary.completed_orders} completed · ${summary.cancelled_orders} cancelled`}
              icon={<ShoppingBasket aria-hidden="true" size={18} />}
              label="Total orders"
              value={summary.total_orders}
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              detail="Orders ready for editing or completion"
              icon={<ClipboardList aria-hidden="true" size={18} />}
              label="Open orders"
              tone={summary.open_orders > 0 ? 'warning' : 'default'}
              value={summary.open_orders}
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              detail={
                summary.net_revenue !== undefined
                  ? `Net sales ${formatMoney(summary.currency, summary.net_revenue)} · Tax ${formatMoney(summary.currency, summary.tax_total ?? '0')}`
                  : 'Revenue across completed orders (incl. tax & discounts)'
              }
              label="Completed revenue"
              tone="success"
              value={formatMoney(summary.currency, summary.completed_revenue)}
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              detail="Completed revenue ÷ completed orders"
              label="Average order value"
              value={
                summary.average_order_value !== null
                  ? formatMoney(summary.currency, summary.average_order_value)
                  : 'Unavailable'
              }
            />
          </StaggerItem>
        </StaggerContainer>
      )}

      <div className="bm-operation-toolbar flex flex-wrap items-end justify-between gap-3 p-4">
        <div className="w-full sm:max-w-xs">
          <SearchBar
            label="Search orders"
            onChange={(value) => {
              setSearchQuery(value)
              setPage(1)
            }}
            placeholder="Search order #, customer, branch..."
            value={searchQuery}
          />
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <FilterDropdown
            label="Branch"
            onChange={(value) => {
              setBranchSelection({ syncKey: branchScopeKey, value })
              setPage(1)
            }}
            options={[
              { value: 'all', label: 'All branches' },
              ...branches.map((branch) => ({
                value: branch.id,
                label: branch.is_active ? branch.name : `${branch.name} (inactive)`,
              })),
            ]}
            value={branchFilter}
          />
          <FilterDropdown
            label="Status"
            onChange={(value) => {
              setStatusFilter(value)
              setPage(1)
            }}
            options={[
              { value: 'all', label: 'All statuses' },
              { value: 'open', label: 'Open' },
              { value: 'completed', label: 'Completed' },
              { value: 'cancelled', label: 'Cancelled' },
            ]}
            value={statusFilter}
          />
          <FilterDropdown
            label="Source"
            onChange={(value) => {
              setSourceFilter(value)
              setPage(1)
            }}
            options={[
              { value: 'all', label: 'All sources' },
              { value: 'pos', label: 'POS' },
              { value: 'online', label: 'Online' },
              { value: 'manual', label: 'Manual' },
            ]}
            value={sourceFilter}
          />
        </div>
      </div>

      {loading && orders.length === 0 ? (
        <TableSkeleton columns={6} label="Loading orders..." rows={5} />
      ) : error ? (
        <ErrorState message={error} onRetry={handleRetry} title="Could not load orders" />
      ) : orders.length === 0 ? (
        <EmptyState
          action={
            canManage && activeBranches.length > 0 && menuItems.length > 0 ? (
              <PrimaryButton onClick={() => setCreateOpen(true)}>
                <Plus aria-hidden="true" size={16} />
                Create your first order
              </PrimaryButton>
            ) : undefined
          }
          description={`No orders recorded in ${restaurant.name} for the selected period and branch filter. Create a live order or import historical sales data.`}
          icon={ShoppingBasket}
          secondaryAction={
            canManage ? (
              <Link
                className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-bm-border bg-white px-4 py-2 text-sm font-semibold text-bm-text transition hover:bg-slate-50"
                to="/data"
              >
                Import sales data
              </Link>
            ) : undefined
          }
          title="No orders yet"
        />
      ) : filteredOrders.length === 0 ? (
        <EmptyState
          action={
            <SecondaryButton
              onClick={() => {
                setSearchQuery('')
                setStatusFilter('all')
                setSourceFilter('all')
                setPage(1)
              }}
            >
              Clear filters
            </SecondaryButton>
          }
          description="No orders match your search or status filter."
          title="No matching orders"
        />
      ) : (
        <>
          <DataTable columns={columns} getRowKey={(order) => order.id} rows={pagedOrders} />
          <Pagination
            onPageChange={setPage}
            page={currentPage}
            pageSize={PAGE_SIZE}
            totalItems={filteredOrders.length}
          />
        </>
      )}

      <CreateOrderModal
        branches={activeBranches}
        currency={restaurant.currency}
        customers={customers}
        defaultBranchId={
          activeBranches.find((b) => b.id === (selectedBranchId || branchFilter))?.id ??
          activeBranches[0]?.id ??
          ''
        }
        menuItems={menuItems}
        onClose={() => setCreateOpen(false)}
        onCreated={async (created) => {
          setCreateOpen(false)
          await refreshData()
          setToast(
            `Created order ${created.order_number ?? `#${created.id.slice(0, 8)}`} (${formatMoney(created.currency, created.total_amount)}).`,
          )
        }}
        open={createOpen}
        restaurantId={restaurant.id}
      />

      <ConfirmationDialog
        confirmLabel="Complete order"
        message={
          actionOrder?.type === 'complete'
            ? `Mark order ${actionOrder.order.order_number ?? `#${actionOrder.order.id.slice(0, 8)}`} as completed? Sales lines will be recorded for ${actionOrder.order.branch_name ?? 'this branch'} and the order will lock.`
            : ''
        }
        onCancel={() => setActionOrder(null)}
        onConfirm={() => void handleConfirmAction()}
        open={actionOrder?.type === 'complete'}
        title="Complete order?"
      />

      <Modal
        description={`Cancel order ${actionOrder?.order.order_number ?? `#${actionOrder?.order.id.slice(0, 8)}`}? Cancelled orders emit no sales and cannot be reopened.`}
        footer={
          <>
            <SecondaryButton
              disabled={actionBusy}
              onClick={() => {
                setActionOrder(null)
                setCancelReason('')
              }}
            >
              Keep order
            </SecondaryButton>
            <PrimaryButton
              className="bg-bm-critical hover:bg-red-700"
              disabled={actionBusy}
              onClick={() => void handleConfirmAction()}
            >
              Cancel order
            </PrimaryButton>
          </>
        }
        onClose={() => {
          setActionOrder(null)
          setCancelReason('')
        }}
        open={actionOrder?.type === 'cancel'}
        title="Cancel order?"
      >
        <FormInput
          disabled={actionBusy}
          label="Cancellation reason (optional)"
          maxLength={255}
          onChange={(event) => setCancelReason(event.target.value)}
          placeholder="e.g. Customer requested cancellation"
          value={cancelReason}
        />
      </Modal>
    </div>
  )
}

type DraftOrderLine = {
  menu_item_id: string
  quantity: string
  discount_amount: string
  tax_amount: string
}

function CreateOrderModal({
  open,
  restaurantId,
  currency,
  branches,
  customers,
  menuItems,
  defaultBranchId,
  onClose,
  onCreated,
}: {
  open: boolean
  restaurantId: string
  currency: string
  branches: Branch[]
  customers: Customer[]
  menuItems: MenuItem[]
  defaultBranchId: string
  onClose: () => void
  onCreated: (order: Order) => Promise<void>
}) {
  if (!open) return null
  return (
    <CreateOrderModalContent
      key={`${restaurantId}-${defaultBranchId}`}
      branches={branches}
      currency={currency}
      customers={customers}
      defaultBranchId={defaultBranchId}
      menuItems={menuItems}
      onClose={onClose}
      onCreated={onCreated}
      restaurantId={restaurantId}
    />
  )
}

function CreateOrderModalContent({
  restaurantId,
  currency,
  branches,
  customers,
  menuItems,
  defaultBranchId,
  onClose,
  onCreated,
}: Omit<Parameters<typeof CreateOrderModal>[0], 'open'>) {
  const formId = useId()
  const [branchId, setBranchId] = useState(defaultBranchId)
  const [customerId, setCustomerId] = useState('')
  const [orderNumber, setOrderNumber] = useState('')
  const [source, setSource] = useState<OrderSource>('pos')
  const [businessDate, setBusinessDate] = useState(todayIso())
  const [lines, setLines] = useState<DraftOrderLine[]>([
    { menu_item_id: menuItems[0]?.id ?? '', quantity: '1', discount_amount: '0', tax_amount: '0' },
  ])
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const menuMap = useMemo(() => new Map(menuItems.map((item) => [item.id, item])), [menuItems])

  const estimatedTotal = useMemo(() => {
    let total = 0
    for (const line of lines) {
      const item = menuMap.get(line.menu_item_id)
      const qty = Number(line.quantity) || 0
      const price = item ? Number(item.selling_price) : 0
      const disc = Number(line.discount_amount) || 0
      const tax = Number(line.tax_amount) || 0
      total += qty * price - disc + tax
    }
    return total
  }, [lines, menuMap])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    if (!branchId) {
      setError('Select an active branch.')
      return
    }
    if (!businessDate) {
      setError('Enter a business date.')
      return
    }
    if (orderNumber.trim().length > 40) {
      setError('Order number must be 40 characters or fewer.')
      return
    }
    if (lines.length === 0) {
      setError('Add at least one menu item line.')
      return
    }

    for (let index = 0; index < lines.length; index += 1) {
      const line = lines[index]
      if (!line.menu_item_id) {
        setError(`Select a menu item for line ${index + 1}.`)
        return
      }
      if (!isValidPositiveDecimal(line.quantity)) {
        setError(`Enter a positive quantity (up to 4 decimals) on line ${index + 1}.`)
        return
      }
      if (
        !isValidNonNegativeDecimal(line.discount_amount) ||
        !isValidNonNegativeDecimal(line.tax_amount)
      ) {
        setError(`Discounts and taxes must be non-negative decimals on line ${index + 1}.`)
        return
      }
    }

    setSubmitting(true)
    try {
      const created = await createOrder(restaurantId, {
        branch_id: branchId,
        customer_id: customerId || null,
        order_number: orderNumber.trim() || null,
        source,
        business_date: businessDate,
        items: lines.map((line) => ({
          menu_item_id: line.menu_item_id,
          quantity: line.quantity.trim(),
          discount_amount: line.discount_amount.trim() || '0',
          tax_amount: line.tax_amount.trim() || '0',
        })),
      })
      await onCreated(created)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      description="Unit prices are snapshotted from saved menu items on the server."
      footer={
        <>
          <SecondaryButton disabled={submitting} onClick={onClose}>
            Cancel
          </SecondaryButton>
          <PrimaryButton disabled={submitting} form={formId} type="submit">
            {submitting ? 'Creating order...' : 'Create order'}
          </PrimaryButton>
        </>
      }
      onClose={onClose}
      open
      title="Create order"
    >
      <form className="space-y-4" id={formId} onSubmit={handleSubmit}>
        {error && (
          <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-bm-critical" role="alert">
            {error}
          </p>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <FormSelect
            disabled={submitting}
            label="Branch *"
            onChange={(event) => setBranchId(event.target.value)}
            value={branchId}
          >
            <option value="">Select branch...</option>
            {branches.map((branch) => (
              <option key={branch.id} value={branch.id}>
                {branch.name}
              </option>
            ))}
          </FormSelect>
          <FormInput
            disabled={submitting}
            label="Business date *"
            onChange={(event) => setBusinessDate(event.target.value)}
            type="date"
            value={businessDate}
          />
          <FormSelect
            disabled={submitting}
            label="Source *"
            onChange={(event) => setSource(event.target.value as OrderSource)}
            value={source}
          >
            <option value="pos">POS</option>
            <option value="online">Online</option>
            <option value="manual">Manual</option>
          </FormSelect>
          <FormInput
            disabled={submitting}
            label="Order number (optional)"
            onChange={(event) => setOrderNumber(event.target.value)}
            placeholder="POS-1001"
            value={orderNumber}
          />
        </div>

        {customers.length > 0 && (
          <FormSelect
            disabled={submitting}
            label="Customer (optional)"
            onChange={(event) => setCustomerId(event.target.value)}
            value={customerId}
          >
            <option value="">Walk-in customer</option>
            {customers.map((customer) => (
              <option key={customer.id} value={customer.id}>
                {customer.name}
              </option>
            ))}
          </FormSelect>
        )}

        <div className="space-y-3 border-t border-bm-border pt-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-bm-text">Order items</h3>
            <SecondaryButton
              className="min-h-8 px-3 py-1 text-xs"
              disabled={submitting}
              onClick={() =>
                setLines((current) => [
                  ...current,
                  {
                    menu_item_id: menuItems[0]?.id ?? '',
                    quantity: '1',
                    discount_amount: '0',
                    tax_amount: '0',
                  },
                ])
              }
            >
              <Plus aria-hidden="true" size={13} />
              Add item line
            </SecondaryButton>
          </div>

          {lines.map((line, index) => (
            <div
              key={index}
              className="grid gap-2 rounded-xl border border-bm-border bg-slate-50/70 p-3 sm:grid-cols-[1.5fr_80px_85px_85px_auto] sm:items-end"
            >
              <FormSelect
                aria-label={`Order item ${index + 1}`}
                disabled={submitting}
                label="Menu item"
                onChange={(event) =>
                  setLines((current) =>
                    current.map((entry, entryIdx) =>
                      entryIdx === index
                        ? { ...entry, menu_item_id: event.target.value }
                        : entry,
                    ),
                  )
                }
                value={line.menu_item_id}
              >
                <option value="">Select item...</option>
                {menuItems.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} ({currency} {item.selling_price})
                  </option>
                ))}
              </FormSelect>
              <FormInput
                aria-label={`Order quantity ${index + 1}`}
                disabled={submitting}
                label="Qty"
                onChange={(event) =>
                  setLines((current) =>
                    current.map((entry, entryIdx) =>
                      entryIdx === index ? { ...entry, quantity: event.target.value } : entry,
                    ),
                  )
                }
                value={line.quantity}
              />
              <FormInput
                aria-label={`Order discount ${index + 1}`}
                disabled={submitting}
                label="Discount"
                onChange={(event) =>
                  setLines((current) =>
                    current.map((entry, entryIdx) =>
                      entryIdx === index
                        ? { ...entry, discount_amount: event.target.value }
                        : entry,
                    ),
                  )
                }
                value={line.discount_amount}
              />
              <FormInput
                aria-label={`Order tax ${index + 1}`}
                disabled={submitting}
                label="Tax"
                onChange={(event) =>
                  setLines((current) =>
                    current.map((entry, entryIdx) =>
                      entryIdx === index ? { ...entry, tax_amount: event.target.value } : entry,
                    ),
                  )
                }
                value={line.tax_amount}
              />
              {lines.length > 1 && (
                <SecondaryButton
                  aria-label={`Remove order line ${index + 1}`}
                  className="min-h-10 border-red-200 px-2.5 text-bm-critical hover:bg-red-50"
                  disabled={submitting}
                  onClick={() =>
                    setLines((current) => current.filter((_, entryIdx) => entryIdx !== index))
                  }
                >
                  <Trash2 aria-hidden="true" size={14} />
                </SecondaryButton>
              )}
            </div>
          ))}

          <p className="text-right text-sm font-semibold text-bm-text">
            Estimated total: {formatMoney(currency, String(estimatedTotal.toFixed(2)))}
          </p>
        </div>
      </form>
    </Modal>
  )
}

export default OrdersPage
