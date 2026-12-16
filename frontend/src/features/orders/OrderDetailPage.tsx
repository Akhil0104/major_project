import {
  ArrowLeft,
  Building2,
  CalendarClock,
  CheckCircle2,
  GitBranch,
  Pencil,
  Plus,
  ShoppingBasket,
  Trash2,
  XCircle,
} from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getMenuItems } from '../../api/menuItemApi'
import {
  addOrderItem,
  cancelOrder,
  completeOrder,
  deleteOrderItem,
  getOrder,
  getOrderAuditEvents,
  updateOrderItem,
} from '../../api/ordersApi'
import type { MenuItem, Order, OrderAuditEvent, OrderItem } from '../../api/types'
import {
  ConfirmationDialog,
  ErrorState,
  FormInput,
  FormSelect,
  LoadingState,
  Modal,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
} from '../../components/ui'
import {
  formatDecimal,
  formatMoney,
  isValidNonNegativeDecimal,
  isValidPositiveDecimal,
} from '../menu/menuEngineering'
import { formatRestaurantTimestamp } from '../workspace/restaurantValidation'
import { useWorkspace } from '../workspace/useWorkspace'

function statusBadge(status: Order['status']) {
  if (status === 'completed') return <StatusBadge tone="success">Completed</StatusBadge>
  if (status === 'cancelled') return <StatusBadge tone="critical">Cancelled</StatusBadge>
  return <StatusBadge tone="info">Open</StatusBadge>
}

function OrderDetailPage() {
  const { orderId } = useParams<{ orderId: string }>()
  const { restaurant } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [order, setOrder] = useState<Order | null>(null)
  const [menuItems, setMenuItems] = useState<MenuItem[]>([])
  const [auditEvents, setAuditEvents] = useState<OrderAuditEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [toast, setToast] = useState<string | null>(null)

  const [addMenuItemId, setAddMenuItemId] = useState('')
  const [addQty, setAddQty] = useState('1')
  const [addDiscount, setAddDiscount] = useState('0')
  const [addTax, setAddTax] = useState('0')
  const [addError, setAddError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)

  const [editingLineId, setEditingLineId] = useState<string | null>(null)
  const [editQty, setEditQty] = useState('')
  const [editDiscount, setEditDiscount] = useState('')
  const [editTax, setEditTax] = useState('')
  const [lineError, setLineError] = useState<string | null>(null)
  const [savingLine, setSavingLine] = useState(false)

  const [pendingAction, setPendingAction] = useState<'complete' | 'cancel' | null>(null)
  const [cancelReason, setCancelReason] = useState('')
  const [pendingDeleteLine, setPendingDeleteLine] = useState<OrderItem | null>(null)

  useEffect(() => {
    if (!orderId) return
    let active = true
    Promise.all([
      getOrder(restaurant.id, orderId),
      getMenuItems(restaurant.id).catch(() => [] as MenuItem[]),
      getOrderAuditEvents(restaurant.id, orderId).catch(() => [] as OrderAuditEvent[]),
    ])
      .then(([orderRecord, itemsList, auditList]) => {
        if (active) {
          setOrder(orderRecord)
          setMenuItems(itemsList)
          setAuditEvents(auditList)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setOrder(null)
          setAuditEvents([])
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, orderId, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  async function refreshAudit(targetOrderId: string) {
    try {
      setAuditEvents(await getOrderAuditEvents(restaurant.id, targetOrderId))
    } catch {
      // Keep existing audit events if refresh fails silently.
    }
  }

  async function handleAddItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!order) return
    setAddError(null)
    if (!addMenuItemId) {
      setAddError('Select a menu item to add.')
      return
    }
    if (!isValidPositiveDecimal(addQty)) {
      setAddError('Quantity must be greater than 0 (up to 4 decimals).')
      return
    }
    if (!isValidNonNegativeDecimal(addDiscount) || !isValidNonNegativeDecimal(addTax)) {
      setAddError('Discount and tax must be valid non-negative numbers.')
      return
    }

    setAdding(true)
    try {
      const updated = await addOrderItem(restaurant.id, order.id, {
        menu_item_id: addMenuItemId,
        quantity: addQty.trim(),
        discount_amount: addDiscount.trim() || '0',
        tax_amount: addTax.trim() || '0',
      })
      setOrder(updated)
      setAddMenuItemId('')
      setAddQty('1')
      setAddDiscount('0')
      setAddTax('0')
      setToast('Added item line to order.')
      await refreshAudit(order.id)
    } catch (requestError) {
      setAddError(getApiErrorMessage(requestError))
    } finally {
      setAdding(false)
    }
  }

  function startEditLine(line: OrderItem) {
    setEditingLineId(line.id)
    setEditQty(line.quantity)
    setEditDiscount(line.discount_amount)
    setEditTax(line.tax_amount)
    setLineError(null)
  }

  async function handleSaveLine(lineId: string) {
    if (!order) return
    setLineError(null)
    if (!isValidPositiveDecimal(editQty)) {
      setLineError('Quantity must be greater than 0.')
      return
    }
    if (!isValidNonNegativeDecimal(editDiscount) || !isValidNonNegativeDecimal(editTax)) {
      setLineError('Discount and tax must be non-negative decimals.')
      return
    }
    setSavingLine(true)
    try {
      const updated = await updateOrderItem(restaurant.id, order.id, lineId, {
        quantity: editQty.trim(),
        discount_amount: editDiscount.trim(),
        tax_amount: editTax.trim(),
      })
      setOrder(updated)
      setEditingLineId(null)
      setToast('Order line updated.')
      await refreshAudit(order.id)
    } catch (requestError) {
      setLineError(getApiErrorMessage(requestError))
    } finally {
      setSavingLine(false)
    }
  }

  async function handleConfirmDeleteLine() {
    if (!order || !pendingDeleteLine) return
    const target = pendingDeleteLine
    setPendingDeleteLine(null)
    setSavingLine(true)
    setLineError(null)
    try {
      const updated = await deleteOrderItem(restaurant.id, order.id, target.id)
      setOrder(updated)
      setToast(`Removed "${target.item_name}" from order.`)
      await refreshAudit(order.id)
    } catch (requestError) {
      setLineError(getApiErrorMessage(requestError))
    } finally {
      setSavingLine(false)
    }
  }

  async function handleConfirmLifecycle() {
    if (!order || !pendingAction) return
    const action = pendingAction
    const reasonToSend = cancelReason
    setPendingAction(null)
    setCancelReason('')
    setSavingLine(true)
    setLineError(null)
    try {
      const updated =
        action === 'complete'
          ? await completeOrder(restaurant.id, order.id)
          : await cancelOrder(restaurant.id, order.id, reasonToSend)
      setOrder(updated)
      setToast(
        action === 'complete'
          ? 'Order completed and branch sales recorded.'
          : 'Order cancelled.',
      )
      await refreshAudit(order.id)
    } catch (requestError) {
      setLineError(getApiErrorMessage(requestError))
    } finally {
      setSavingLine(false)
    }
  }

  const isOpen = order?.status === 'open'
  const editable = Boolean(canManage && isOpen)

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center gap-4">
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-bm-blue-700 transition hover:text-bm-navy-900"
          to="/orders"
        >
          <ArrowLeft aria-hidden="true" size={16} />
          Back to Orders
        </Link>
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-bm-muted transition hover:text-bm-blue-700"
          to="/sales"
        >
          <Building2 aria-hidden="true" size={16} />
          View Sales
        </Link>
      </div>

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {loading && Boolean(orderId) ? (
        <LoadingState label="Loading order details..." />
      ) : error || !order ? (
        <ErrorState
          message={error ?? 'Order could not be loaded.'}
          onRetry={handleRetry}
          title="Unable to load order details"
        />
      ) : (
        <>
          <PageHeader
            actions={
              editable ? (
                <>
                  <SecondaryButton
                    className="border-red-200 text-bm-critical hover:bg-red-50"
                    disabled={savingLine}
                    onClick={() => {
                      setCancelReason('')
                      setPendingAction('cancel')
                    }}
                  >
                    <XCircle aria-hidden="true" size={15} />
                    Cancel order
                  </SecondaryButton>
                  <PrimaryButton
                    disabled={savingLine}
                    onClick={() => setPendingAction('complete')}
                  >
                    <CheckCircle2 aria-hidden="true" size={16} />
                    Complete order
                  </PrimaryButton>
                </>
              ) : undefined
            }
            description={`Order recorded for ${order.branch_name ?? 'branch'} on ${order.business_date} (${order.source.toUpperCase()}).`}
            eyebrow={`${restaurant.name} · Order details`}
            title={order.order_number ?? `Order #${order.id.slice(0, 8)}`}
          />

          {!isOpen && (
            <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
              This order is <span className="font-semibold text-bm-text">{order.status}</span> and locked against further edits.
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              detail="Before discounts and tax"
              icon={<ShoppingBasket aria-hidden="true" size={18} />}
              label="Subtotal"
              value={formatMoney(order.currency, order.subtotal)}
            />
            <StatCard
              detail="Total item discounts"
              label="Discount"
              value={formatMoney(order.currency, order.discount_total)}
            />
            <StatCard
              detail="Total item tax"
              label="Tax"
              value={formatMoney(order.currency, order.tax_total)}
            />
            <StatCard
              detail={`Branch: ${order.branch_name ?? 'Branch'}`}
              label="Total payable"
              tone="success"
              value={formatMoney(order.currency, order.total_amount)}
            />
          </div>

          <article className="rounded-xl border border-bm-border bg-white p-6 shadow-bm-card">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-bm-border pb-4">
              <div className="flex items-center gap-2">
                <h3 className="text-base font-semibold text-bm-text">Order record</h3>
                {statusBadge(order.status)}
              </div>
              <span className="inline-flex items-center gap-1.5 text-xs text-bm-muted">
                <GitBranch aria-hidden="true" size={14} />
                {order.branch_name ?? order.branch_id}
              </span>
            </div>

            <dl className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Customer
                </dt>
                <dd className="mt-1 text-sm font-medium text-bm-text">
                  {order.customer_name ?? 'Walk-in customer'}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Source
                </dt>
                <dd className="mt-1 text-sm text-bm-text">{order.source.toUpperCase()}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Ordered at
                </dt>
                <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-bm-text">
                  <CalendarClock aria-hidden="true" className="text-bm-muted" size={14} />
                  {formatRestaurantTimestamp(order.ordered_at)}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  {order.status === 'cancelled' ? 'Cancelled at' : 'Completed at'}
                </dt>
                <dd className="mt-1 text-sm text-bm-text">
                  {order.status === 'cancelled'
                    ? order.cancelled_at
                      ? formatRestaurantTimestamp(order.cancelled_at)
                      : '—'
                    : order.completed_at
                      ? formatRestaurantTimestamp(order.completed_at)
                      : '—'}
                </dd>
              </div>
              {order.cancellation_reason && (
                <div className="sm:col-span-2 lg:col-span-4">
                  <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                    Cancellation reason
                  </dt>
                  <dd className="mt-1 text-sm text-bm-critical">{order.cancellation_reason}</dd>
                </div>
              )}
            </dl>
          </article>

          <article className="rounded-xl border border-bm-border bg-white p-6 shadow-bm-card">
            <h3 className="text-base font-semibold text-bm-text">Order line items</h3>
            <p className="mt-1 text-xs text-bm-muted">
              Unit prices reflect the authoritative menu price snapshot captured when each line was added.
            </p>

            {lineError && (
              <p className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-bm-critical" role="alert">
                {lineError}
              </p>
            )}

            <div className="mt-4 overflow-x-auto rounded-lg border border-bm-border">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase tracking-wide text-bm-muted">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Item</th>
                    <th className="px-4 py-3 font-semibold">Unit price</th>
                    <th className="px-4 py-3 font-semibold">Qty</th>
                    <th className="px-4 py-3 font-semibold">Discount</th>
                    <th className="px-4 py-3 font-semibold">Tax</th>
                    <th className="px-4 py-3 font-semibold">Line total</th>
                    {editable && <th className="px-4 py-3 font-semibold">Actions</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-bm-border">
                  {order.items.map((line) => {
                    const editing = editingLineId === line.id
                    return (
                      <tr key={line.id}>
                        <td className="px-4 py-3 font-medium text-bm-text">{line.item_name}</td>
                        <td className="px-4 py-3 text-bm-muted">
                          {formatMoney(order.currency, line.unit_price)}
                        </td>
                        <td className="px-4 py-3">
                          {editing ? (
                            <input
                              aria-label={`Edit qty for ${line.item_name}`}
                              className="w-20 rounded-lg border border-bm-border px-2 py-1 text-sm"
                              disabled={savingLine}
                              onChange={(event) => setEditQty(event.target.value)}
                              value={editQty}
                            />
                          ) : (
                            formatDecimal(line.quantity)
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {editing ? (
                            <input
                              aria-label={`Edit discount for ${line.item_name}`}
                              className="w-24 rounded-lg border border-bm-border px-2 py-1 text-sm"
                              disabled={savingLine}
                              onChange={(event) => setEditDiscount(event.target.value)}
                              value={editDiscount}
                            />
                          ) : (
                            formatMoney(order.currency, line.discount_amount)
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {editing ? (
                            <input
                              aria-label={`Edit tax for ${line.item_name}`}
                              className="w-24 rounded-lg border border-bm-border px-2 py-1 text-sm"
                              disabled={savingLine}
                              onChange={(event) => setEditTax(event.target.value)}
                              value={editTax}
                            />
                          ) : (
                            formatMoney(order.currency, line.tax_amount)
                          )}
                        </td>
                        <td className="px-4 py-3 font-semibold text-bm-text">
                          {formatMoney(order.currency, line.line_total)}
                        </td>
                        {editable && (
                          <td className="px-4 py-3">
                            {editing ? (
                              <div className="flex flex-wrap gap-2">
                                <PrimaryButton
                                  className="min-h-8 px-3 py-1 text-xs"
                                  disabled={savingLine}
                                  onClick={() => void handleSaveLine(line.id)}
                                  type="button"
                                >
                                  Save
                                </PrimaryButton>
                                <SecondaryButton
                                  className="min-h-8 px-3 py-1 text-xs"
                                  disabled={savingLine}
                                  onClick={() => setEditingLineId(null)}
                                >
                                  Cancel
                                </SecondaryButton>
                              </div>
                            ) : (
                              <div className="flex flex-wrap gap-2">
                                <SecondaryButton
                                  aria-label={`Edit line ${line.item_name}`}
                                  className="min-h-8 px-3 py-1 text-xs"
                                  disabled={savingLine}
                                  onClick={() => startEditLine(line)}
                                >
                                  <Pencil aria-hidden="true" size={13} />
                                  Edit
                                </SecondaryButton>
                                {order.items.length > 1 && (
                                  <SecondaryButton
                                    aria-label={`Remove line ${line.item_name}`}
                                    className="min-h-8 border-red-200 px-3 py-1 text-xs text-bm-critical hover:bg-red-50"
                                    disabled={savingLine}
                                    onClick={() => setPendingDeleteLine(line)}
                                  >
                                    <Trash2 aria-hidden="true" size={13} />
                                    Remove
                                  </SecondaryButton>
                                )}
                              </div>
                            )}
                          </td>
                        )}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            {editable && menuItems.length > 0 && (
              <form className="mt-5 border-t border-bm-border pt-5" onSubmit={handleAddItem}>
                <h4 className="text-sm font-semibold text-bm-text">Add menu item</h4>
                <div className="mt-3 grid gap-3 sm:grid-cols-[1.5fr_90px_100px_100px_auto] sm:items-end">
                  <FormSelect
                    disabled={adding}
                    label="Menu item *"
                    onChange={(event) => setAddMenuItemId(event.target.value)}
                    value={addMenuItemId}
                  >
                    <option value="">Select item...</option>
                    {menuItems.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name} ({order.currency} {item.selling_price})
                      </option>
                    ))}
                  </FormSelect>
                  <FormInput
                    disabled={adding}
                    label="Quantity *"
                    onChange={(event) => setAddQty(event.target.value)}
                    value={addQty}
                  />
                  <FormInput
                    disabled={adding}
                    label="Discount"
                    onChange={(event) => setAddDiscount(event.target.value)}
                    value={addDiscount}
                  />
                  <FormInput
                    disabled={adding}
                    label="Tax"
                    onChange={(event) => setAddTax(event.target.value)}
                    value={addTax}
                  />
                  <PrimaryButton disabled={adding} type="submit">
                    <Plus aria-hidden="true" size={16} />
                    {adding ? 'Adding...' : 'Add line'}
                  </PrimaryButton>
                </div>
                {addError && (
                  <p className="mt-2 text-xs font-medium text-bm-critical" role="alert">
                    {addError}
                  </p>
                )}
              </form>
            )}
          </article>

          <article className="rounded-xl border border-bm-border bg-white p-6 shadow-bm-card">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-bm-border pb-4">
              <div>
                <h3 className="text-base font-semibold text-bm-text">Audit history</h3>
                <p className="mt-1 text-xs text-bm-muted">
                  Chronological record of order creation, line updates, and lifecycle transitions.
                </p>
              </div>
              <StatusBadge tone="neutral">{auditEvents.length} events</StatusBadge>
            </div>
            {auditEvents.length === 0 ? (
              <p className="mt-4 text-sm text-bm-muted">No audit events recorded yet.</p>
            ) : (
              <ul className="mt-4 divide-y divide-bm-border">
                {auditEvents.map((event) => (
                  <li className="flex flex-wrap items-start justify-between gap-2 py-3 text-sm" key={event.id}>
                    <div>
                      <div className="flex items-center gap-2">
                        <StatusBadge
                          tone={
                            event.action === 'complete'
                              ? 'success'
                              : event.action === 'cancel'
                                ? 'critical'
                                : 'info'
                          }
                        >
                          {event.action.replace('_', ' ')}
                        </StatusBadge>
                        <span className="font-medium text-bm-text">
                          {event.actor_email_snapshot ?? 'System'}
                        </span>
                      </div>
                      {event.changes && Object.keys(event.changes).length > 0 && (
                        <p className="mt-1 font-mono text-xs text-bm-muted">
                          {JSON.stringify(event.changes)}
                        </p>
                      )}
                    </div>
                    <span className="text-xs text-bm-muted">
                      {formatRestaurantTimestamp(event.occurred_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </article>

          <ConfirmationDialog
            confirmLabel="Complete order"
            message="Complete this order? Net sales lines will be saved for this branch and the order cannot be edited afterward."
            onCancel={() => setPendingAction(null)}
            onConfirm={() => void handleConfirmLifecycle()}
            open={pendingAction === 'complete'}
            title="Complete order?"
          />

          <Modal
            description="Cancel this order? No sales will be recorded and the order cannot be reopened."
            footer={
              <>
                <SecondaryButton
                  disabled={savingLine}
                  onClick={() => {
                    setPendingAction(null)
                    setCancelReason('')
                  }}
                >
                  Keep order
                </SecondaryButton>
                <PrimaryButton
                  className="bg-bm-critical hover:bg-red-700"
                  disabled={savingLine}
                  onClick={() => void handleConfirmLifecycle()}
                >
                  Cancel order
                </PrimaryButton>
              </>
            }
            onClose={() => {
              setPendingAction(null)
              setCancelReason('')
            }}
            open={pendingAction === 'cancel'}
            title="Cancel order?"
          >
            <FormInput
              disabled={savingLine}
              label="Cancellation reason (optional)"
              maxLength={255}
              onChange={(event) => setCancelReason(event.target.value)}
              placeholder="e.g. Customer left before prep"
              value={cancelReason}
            />
          </Modal>

          <ConfirmationDialog
            confirmLabel="Remove item"
            destructive
            message={
              pendingDeleteLine
                ? `Remove "${pendingDeleteLine.item_name}" from this order?`
                : ''
            }
            onCancel={() => setPendingDeleteLine(null)}
            onConfirm={() => void handleConfirmDeleteLine()}
            open={Boolean(pendingDeleteLine)}
            title="Remove order line?"
          />
        </>
      )}
    </section>
  )
}

export default OrderDetailPage
