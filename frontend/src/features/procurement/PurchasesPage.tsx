import {
  CheckCircle2,
  History,
  PackageCheck,
  Pencil,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  Trash2,
  XCircle,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getIngredients } from '../../api/intelligenceApi'
import {
  approvePurchaseOrder,
  cancelPurchaseOrder,
  createPurchaseOrder,
  getProcurementAnalytics,
  getPurchaseOrderAudit,
  getPurchaseOrderReceipts,
  getPurchaseOrders,
  getReorderSuggestions,
  getSuppliers,
  receivePurchaseOrder,
  rejectPurchaseOrder,
  requestApprovalPurchaseOrder,
  submitPurchaseOrder,
  updatePurchaseOrder,
} from '../../api/procurementApi'
import type {
  Ingredient,
  InventoryTransactionRecord,
  OrderAuditEvent,
  ProcurementAnalyticsResponse,
  PurchaseOrderPaymentStatus,
  PurchaseOrderRecord,
  PurchaseOrderStatus,
  ReorderSuggestionItem,
  SupplierRecord,
} from '../../api/types'
import {
  DataTable,
  EmptyState,
  ErrorState,
  FilterDropdown,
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
  type DataTableColumn,
} from '../../components/ui'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { TableSkeleton } from '../../components/Skeletons'
import {
  formatDecimal,
  formatMoney,
  isValidNonNegativeDecimal,
  isValidPositiveDecimal,
} from '../menu/menuEngineering'
import { useWorkspace } from '../workspace/useWorkspace'

type PoLineDraft = {
  ingredient_id: string
  quantity_ordered: string
  unit_cost: string
}

function statusTone(status: PurchaseOrderStatus) {
  if (status === 'received' || status === 'approved') return 'success'
  if (status === 'partially_received') return 'warning'
  if (status === 'cancelled' || status === 'rejected') return 'critical'
  return 'info'
}

function statusLabel(status: PurchaseOrderStatus) {
  return status.replace(/_/g, ' ')
}

function PurchasesPage() {
  const { restaurant, branches, selectedBranchId } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'

  const activeBranches = useMemo(
    () => branches.filter((branch) => branch.is_active),
    [branches],
  )

  const branchScopeKey = `${restaurant.id}:${selectedBranchId}`
  const [branchSelection, setBranchSelection] = useState<{ syncKey: string; value: string }>({
    syncKey: branchScopeKey,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchSelection.syncKey === branchScopeKey
      ? branchSelection.value
      : selectedBranchId || 'all'
  const activeBranchParam = branchFilter !== 'all' ? branchFilter : undefined
  const [statusFilter, setStatusFilter] = useState<string>('all')

  const [orders, setOrders] = useState<PurchaseOrderRecord[]>([])
  const [suppliers, setSuppliers] = useState<SupplierRecord[]>([])
  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [analytics, setAnalytics] = useState<ProcurementAnalyticsResponse | null>(null)
  const [suggestions, setSuggestions] = useState<ReorderSuggestionItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [toast, setToast] = useState<string | null>(null)

  const [poModalOpen, setPoModalOpen] = useState(false)
  const [editingPo, setEditingPo] = useState<PurchaseOrderRecord | null>(null)
  const [poBranchId, setPoBranchId] = useState('')
  const [poSupplierId, setPoSupplierId] = useState('')
  const [poExpectedDate, setPoExpectedDate] = useState('')
  const [poTaxAmount, setPoTaxAmount] = useState('0')
  const [poPaymentStatus, setPoPaymentStatus] = useState<PurchaseOrderPaymentStatus>('unpaid')
  const [poLines, setPoLines] = useState<PoLineDraft[]>([])
  const [poNotes, setPoNotes] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const [receivingPo, setReceivingPo] = useState<PurchaseOrderRecord | null>(null)
  const [receiveQuantities, setReceiveQuantities] = useState<Record<string, string>>({})
  const [receiveNote, setReceiveNote] = useState('')
  const [receiveError, setReceiveError] = useState<string | null>(null)

  const [rejectingPo, setRejectingPo] = useState<PurchaseOrderRecord | null>(null)
  const [rejectReason, setRejectReason] = useState('')
  const [rejectError, setRejectError] = useState<string | null>(null)

  const [historyPo, setHistoryPo] = useState<PurchaseOrderRecord | null>(null)
  const [auditEvents, setAuditEvents] = useState<OrderAuditEvent[]>([])
  const [receiptLogs, setReceiptLogs] = useState<InventoryTransactionRecord[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState<string | null>(null)

  const loadAll = useCallback(async () => {
    const [poList, supplierList, ingList, analyticsData, reorderData] = await Promise.all([
      getPurchaseOrders(restaurant.id, {
        branch_id: activeBranchParam,
        status_filter:
          statusFilter !== 'all' ? (statusFilter as PurchaseOrderStatus) : undefined,
      }),
      getSuppliers(restaurant.id, { active_only: true }),
      getIngredients(restaurant.id),
      getProcurementAnalytics(restaurant.id, { branch_id: activeBranchParam }).catch(
        () => null,
      ),
      activeBranchParam
        ? getReorderSuggestions(restaurant.id, activeBranchParam)
            .then((res) => res.items)
            .catch(() => [])
        : Promise.resolve([]),
    ])
    return { poList, supplierList, ingList, analyticsData, reorderData }
  }, [restaurant.id, activeBranchParam, statusFilter])

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { poList, supplierList, ingList, analyticsData, reorderData } = await loadAll()
      setOrders(poList)
      setSuppliers(supplierList)
      setIngredients(ingList)
      setAnalytics(analyticsData)
      setSuggestions(reorderData)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [loadAll])

  useEffect(() => {
    let active = true
    loadAll()
      .then(({ poList, supplierList, ingList, analyticsData, reorderData }) => {
        if (active) {
          setOrders(poList)
          setSuppliers(supplierList)
          setIngredients(ingList)
          setAnalytics(analyticsData)
          setSuggestions(reorderData)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [loadAll, reloadToken])

  function openCreate(prefill?: ReorderSuggestionItem) {
    setEditingPo(null)
    setFormError(null)
    setPoBranchId(activeBranchParam ?? activeBranches[0]?.id ?? '')
    setPoSupplierId(prefill?.preferred_supplier_id ?? suppliers[0]?.id ?? '')
    setPoExpectedDate('')
    setPoTaxAmount('0')
    setPoPaymentStatus('unpaid')
    const firstIng = ingredients[0]
    setPoLines(
      prefill
        ? [
            {
              ingredient_id: prefill.ingredient_id,
              quantity_ordered: prefill.suggested_quantity,
              unit_cost: prefill.unit_price,
            },
          ]
        : firstIng
          ? [
              {
                ingredient_id: firstIng.id,
                quantity_ordered: '10',
                unit_cost: firstIng.unit_cost,
              },
            ]
          : [],
    )
    setPoNotes(prefill ? `Reorder suggestion for ${prefill.ingredient_name}` : '')
    setPoModalOpen(true)
  }

  function openEditDraft(po: PurchaseOrderRecord) {
    setEditingPo(po)
    setFormError(null)
    setPoBranchId(po.branch_id)
    setPoSupplierId(po.supplier_id)
    setPoExpectedDate(po.expected_at ? po.expected_at.slice(0, 10) : '')
    setPoTaxAmount(po.tax_amount ?? '0')
    setPoPaymentStatus(po.payment_status ?? 'unpaid')
    setPoLines(
      po.items.map((item) => ({
        ingredient_id: item.ingredient_id,
        quantity_ordered: item.quantity_ordered,
        unit_cost: item.unit_cost,
      })),
    )
    setPoNotes(po.notes ?? '')
    setPoModalOpen(true)
  }

  function openReceive(po: PurchaseOrderRecord) {
    setReceiveError(null)
    const initial: Record<string, string> = {}
    for (const item of po.items) {
      if (Number(item.remaining_quantity) > 0) {
        initial[item.id] = item.remaining_quantity
      }
    }
    setReceiveQuantities(initial)
    setReceiveNote('')
    setReceivingPo(po)
  }

  async function openHistory(po: PurchaseOrderRecord) {
    setHistoryPo(po)
    setHistoryError(null)
    setHistoryLoading(true)
    try {
      const [audits, receipts] = await Promise.all([
        getPurchaseOrderAudit(restaurant.id, po.id),
        getPurchaseOrderReceipts(restaurant.id, po.id),
      ])
      setAuditEvents(audits)
      setReceiptLogs(receipts)
    } catch (err) {
      setHistoryError(getApiErrorMessage(err))
    } finally {
      setHistoryLoading(false)
    }
  }

  async function handleSavePo(event: FormEvent) {
    event.preventDefault()
    setFormError(null)
    if (!poBranchId || !poSupplierId || poLines.length === 0) {
      setFormError('Select branch, supplier, and at least one ingredient line.')
      return
    }
    for (const line of poLines) {
      if (
        !line.ingredient_id ||
        !isValidPositiveDecimal(line.quantity_ordered) ||
        !isValidNonNegativeDecimal(line.unit_cost)
      ) {
        setFormError('Every line must have an ingredient, positive quantity, and valid cost.')
        return
      }
    }
    if (!isValidNonNegativeDecimal(poTaxAmount || '0')) {
      setFormError('Tax amount must be zero or positive.')
      return
    }
    const expectedIso = poExpectedDate ? `${poExpectedDate}T12:00:00Z` : null
    setSaving(true)
    try {
      if (editingPo) {
        await updatePurchaseOrder(restaurant.id, editingPo.id, {
          expected_at: expectedIso,
          tax_amount: (poTaxAmount || '0').trim(),
          payment_status: poPaymentStatus,
          notes: poNotes.trim() || null,
          items: poLines.map((line) => ({
            ingredient_id: line.ingredient_id,
            quantity_ordered: line.quantity_ordered.trim(),
            unit_cost: line.unit_cost.trim(),
          })),
        })
        setToast('Draft purchase order updated.')
      } else {
        await createPurchaseOrder(restaurant.id, {
          branch_id: poBranchId,
          supplier_id: poSupplierId,
          expected_at: expectedIso,
          tax_amount: (poTaxAmount || '0').trim(),
          payment_status: poPaymentStatus,
          notes: poNotes.trim() || null,
          items: poLines.map((line) => ({
            ingredient_id: line.ingredient_id,
            quantity_ordered: line.quantity_ordered.trim(),
            unit_cost: line.unit_cost.trim(),
          })),
        })
        setToast('Draft purchase order created (stock unchanged until received).')
      }
      setPoModalOpen(false)
      await refreshData()
    } catch (err) {
      setFormError(getApiErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function handleRequestApprovalPo(po: PurchaseOrderRecord) {
    try {
      await requestApprovalPurchaseOrder(restaurant.id, po.id)
      setToast('Purchase order sent for approval.')
      await refreshData()
    } catch (err) {
      setError(getApiErrorMessage(err))
    }
  }

  async function handleMarkPaidPo(po: PurchaseOrderRecord) {
    try {
      await updatePurchaseOrder(restaurant.id, po.id, { payment_status: 'paid' })
      setToast('Purchase order payment marked as paid.')
      await refreshData()
    } catch (err) {
      setError(getApiErrorMessage(err))
    }
  }

  async function handleApprovePo(po: PurchaseOrderRecord) {
    try {
      await approvePurchaseOrder(restaurant.id, po.id)
      setToast('Purchase order approved.')
      await refreshData()
    } catch (err) {
      setError(getApiErrorMessage(err))
    }
  }

  async function handleRejectSubmit(event: FormEvent) {
    event.preventDefault()
    if (!rejectingPo) return
    setRejectError(null)
    if (!rejectReason.trim()) {
      setRejectError('Enter a rejection reason.')
      return
    }
    setSaving(true)
    try {
      await rejectPurchaseOrder(restaurant.id, rejectingPo.id, rejectReason.trim())
      setRejectingPo(null)
      setToast('Purchase order rejected.')
      await refreshData()
    } catch (err) {
      setRejectError(getApiErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function handleSubmitPo(po: PurchaseOrderRecord) {
    try {
      await submitPurchaseOrder(restaurant.id, po.id)
      setToast('Purchase order submitted to supplier.')
      await refreshData()
    } catch (err) {
      setError(getApiErrorMessage(err))
    }
  }

  async function handleCancelPo(po: PurchaseOrderRecord) {
    try {
      await cancelPurchaseOrder(restaurant.id, po.id)
      setToast('Purchase order cancelled.')
      await refreshData()
    } catch (err) {
      setError(getApiErrorMessage(err))
    }
  }

  async function handleReceiveSubmit(event: FormEvent) {
    event.preventDefault()
    if (!receivingPo) return
    setReceiveError(null)

    const itemsPayload = receivingPo.items
      .map((item) => ({
        item,
        raw: (receiveQuantities[item.id] ?? '').trim(),
      }))
      .filter(({ raw }) => raw !== '' && Number(raw) > 0)

    if (itemsPayload.length === 0) {
      setReceiveError('Enter a positive received quantity for at least one item.')
      return
    }
    for (const { item, raw } of itemsPayload) {
      if (!isValidPositiveDecimal(raw) || Number(raw) > Number(item.remaining_quantity)) {
        setReceiveError(
          `Received quantity for ${item.ingredient_name ?? 'item'} cannot exceed ${item.remaining_quantity}.`,
        )
        return
      }
    }

    setSaving(true)
    try {
      await receivePurchaseOrder(restaurant.id, receivingPo.id, {
        items: itemsPayload.map(({ item, raw }) => ({
          purchase_order_item_id: item.id,
          quantity_received: raw,
        })),
        note: receiveNote.trim() || null,
      })
      setReceivingPo(null)
      setToast('Receiving confirmed and branch inventory updated.')
      await refreshData()
    } catch (err) {
      setReceiveError(getApiErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const columns: DataTableColumn<PurchaseOrderRecord>[] = [
    {
      key: 'po',
      header: 'Supplier & Branch',
      render: (po) => (
        <div>
          <p className="font-semibold text-bm-text">{po.supplier_name ?? po.supplier_id}</p>
          <p className="text-xs text-bm-muted">{po.branch_name ?? po.branch_id}</p>
          {po.expected_at && (
            <p className="text-[11px] text-bm-muted">Expected: {po.expected_at.slice(0, 10)}</p>
          )}
        </div>
      ),
    },
    {
      key: 'items',
      header: 'Items',
      render: (po) => (
        <ul className="space-y-0.5 text-xs text-bm-muted">
          {po.items.map((item) => (
            <li key={item.id}>
              {item.ingredient_name ?? item.ingredient_id}:{' '}
              <span className="font-medium text-bm-text">
                {formatDecimal(item.quantity_received)} / {formatDecimal(item.quantity_ordered)}{' '}
                {item.unit ?? ''}
              </span>
            </li>
          ))}
        </ul>
      ),
    },
    {
      key: 'cost',
      header: 'Total amount',
      render: (po) => (
        <div>
          <span className="font-semibold text-bm-text">
            {formatMoney(po.currency, po.total_amount ?? po.total_ordered_cost)}
          </span>
          {Number(po.tax_amount ?? 0) > 0 && (
            <p className="text-[11px] text-bm-muted">
              Incl. tax {formatMoney(po.currency, po.tax_amount ?? '0')}
            </p>
          )}
          <p className="mt-0.5 text-[11px] capitalize text-bm-muted">
            Payment: {po.payment_status ?? 'unpaid'}
          </p>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (po) => (
        <div>
          <StatusBadge tone={statusTone(po.status)}>{statusLabel(po.status)}</StatusBadge>
          {po.rejection_reason && (
            <p className="mt-1 text-[11px] text-red-700">{po.rejection_reason}</p>
          )}
        </div>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (po) => (
        <div className="flex flex-wrap gap-2">
          {canManage && po.status === 'draft' && (
            <>
              <SecondaryButton onClick={() => openEditDraft(po)} type="button">
                <Pencil aria-hidden="true" size={14} />
                Edit
              </SecondaryButton>
              <SecondaryButton onClick={() => void handleRequestApprovalPo(po)} type="button">
                Request approval
              </SecondaryButton>
            </>
          )}
          {canManage && (po.status === 'draft' || po.status === 'pending_approval') && (
            <>
              <SecondaryButton onClick={() => void handleApprovePo(po)} type="button">
                <CheckCircle2 aria-hidden="true" size={14} />
                Approve
              </SecondaryButton>
              <SecondaryButton
                onClick={() => {
                  setRejectError(null)
                  setRejectReason('')
                  setRejectingPo(po)
                }}
                type="button"
              >
                <XCircle aria-hidden="true" size={14} />
                Reject
              </SecondaryButton>
            </>
          )}
          {canManage && (po.status === 'draft' || po.status === 'approved' || po.status === 'ordered') && (
            <SecondaryButton onClick={() => void handleSubmitPo(po)} type="button">
              <Send aria-hidden="true" size={14} />
              Submit
            </SecondaryButton>
          )}
          {canManage &&
            (po.status === 'submitted' ||
              po.status === 'ordered' ||
              po.status === 'partially_received') && (
            <PrimaryButton onClick={() => openReceive(po)} type="button">
              <PackageCheck aria-hidden="true" size={14} />
              Receive
            </PrimaryButton>
          )}
          {canManage &&
            (po.status === 'partially_received' || po.status === 'received') &&
            po.payment_status !== 'paid' && (
              <SecondaryButton onClick={() => void handleMarkPaidPo(po)} type="button">
                Mark paid
              </SecondaryButton>
            )}
          {canManage &&
            (po.status === 'draft' ||
              po.status === 'pending_approval' ||
              po.status === 'approved' ||
              po.status === 'submitted' ||
              po.status === 'ordered') && (
              <SecondaryButton onClick={() => void handleCancelPo(po)} type="button">
                <XCircle aria-hidden="true" size={14} />
                Cancel
              </SecondaryButton>
            )}
          <SecondaryButton onClick={() => void openHistory(po)} type="button">
            <History aria-hidden="true" size={14} />
            History
          </SecondaryButton>
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      {toast && <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />}

      {!canManage && (
        <div
          className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted"
          role="status"
        >
          Read-only access: your role can inspect suppliers and purchase orders, but only owners
          and managers can create or change them.
        </div>
      )}

      <PageHeader
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to="/suppliers">
              <SecondaryButton type="button">Suppliers</SecondaryButton>
            </Link>
            <Link to="/inventory">
              <SecondaryButton type="button">Branch inventory</SecondaryButton>
            </Link>
            <SecondaryButton
              onClick={() => {
                setLoading(true)
                setReloadToken((t) => t + 1)
              }}
              type="button"
            >
              <RefreshCw aria-hidden="true" size={16} />
              Refresh
            </SecondaryButton>
            {canManage &&
              activeBranches.length > 0 &&
              suppliers.length > 0 &&
              ingredients.length > 0 && (
                <PrimaryButton onClick={() => openCreate()} type="button">
                  <Plus aria-hidden="true" size={16} />
                  New purchase order
                </PrimaryButton>
              )}
          </div>
        }
        description="Create, approve, and submit purchase orders, track supplier spend, and confirm partial or full receiving into branch inventory."
        eyebrow="Procurement"
        title="Purchase orders"
      />

      {analytics && (
        <StaggerContainer className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StaggerItem>
            <StatCard
              label="Ordered spend"
              value={formatMoney(analytics.currency, analytics.total_ordered_spend)}
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              label="Received spend"
              value={formatMoney(analytics.currency, analytics.total_received_spend)}
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard label="Open POs" value={String(analytics.open_po_count)} />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              label="Partially received"
              value={String(analytics.partially_received_count)}
            />
          </StaggerItem>
        </StaggerContainer>
      )}

      {activeBranchParam && suggestions.length > 0 && (
        <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
          <div className="mb-3 flex items-center gap-2">
            <Sparkles aria-hidden="true" className="text-bm-primary" size={16} />
            <h2 className="text-sm font-semibold text-bm-text">
              Suggested branch reorders (forecast &amp; stock minus open POs)
            </h2>
          </div>
          <div className="space-y-2">
            {suggestions.map((item) => (
              <div
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-bm-border px-4 py-2.5 text-xs"
                key={item.ingredient_id}
              >
                <div>
                  <p className="font-semibold text-bm-text">{item.ingredient_name}</p>
                  <p className="text-bm-muted">
                    Stock {formatDecimal(item.current_stock)} {item.unit} · On order{' '}
                    {formatDecimal(item.on_order_quantity)} {item.unit} · Suggest{' '}
                    <span className="font-semibold text-bm-text">
                      {formatDecimal(item.suggested_quantity)} {item.unit}
                    </span>
                    {item.preferred_supplier_name ? ` via ${item.preferred_supplier_name}` : ''}
                  </p>
                </div>
                {canManage && suppliers.length > 0 && (
                  <SecondaryButton onClick={() => openCreate(item)} type="button">
                    <Plus aria-hidden="true" size={14} />
                    Draft PO
                  </SecondaryButton>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {loading && orders.length === 0 ? (
        <TableSkeleton columns={6} label="Loading purchase orders..." rows={5} />
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={() => {
            setLoading(true)
            setReloadToken((t) => t + 1)
          }}
          title="Could not load purchase orders"
        />
      ) : (
        <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
          <div className="bm-operation-toolbar mb-4 flex flex-wrap items-end gap-3 p-4">
            <FilterDropdown
              label="Branch"
              onChange={(value) => setBranchSelection({ syncKey: branchScopeKey, value })}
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
              onChange={setStatusFilter}
              options={[
                { value: 'all', label: 'All statuses' },
                { value: 'draft', label: 'Draft' },
                { value: 'approved', label: 'Approved' },
                { value: 'rejected', label: 'Rejected' },
                { value: 'submitted', label: 'Submitted' },
                { value: 'partially_received', label: 'Partially received' },
                { value: 'received', label: 'Received' },
                { value: 'cancelled', label: 'Cancelled' },
              ]}
              value={statusFilter}
            />
          </div>

          {orders.length === 0 ? (
            <EmptyState
              action={
                canManage &&
                activeBranches.length > 0 &&
                suppliers.length > 0 &&
                ingredients.length > 0 ? (
                  <PrimaryButton onClick={() => openCreate()} type="button">
                    <Plus aria-hidden="true" size={16} />
                    Create purchase order
                  </PrimaryButton>
                ) : canManage ? (
                  <Link
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-bm-blue-800"
                    to="/suppliers"
                  >
                    Manage suppliers
                  </Link>
                ) : undefined
              }
              description="Create a purchase order once you have an active branch, supplier, and ingredient."
              icon={PackageCheck}
              title="No purchase orders found"
            />
          ) : (
            <DataTable columns={columns} getRowKey={(po) => po.id} rows={orders} />
          )}
        </section>
      )}

      <Modal
        onClose={() => setPoModalOpen(false)}
        open={poModalOpen}
        title={editingPo ? 'Edit draft purchase order' : 'New purchase order'}
      >
        <form className="space-y-4" onSubmit={handleSavePo}>
          {formError && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{formError}</p>
          )}
          {!editingPo && (
            <>
              <FormSelect
                label="Branch"
                onChange={(event) => setPoBranchId(event.target.value)}
                value={poBranchId}
              >
                {activeBranches.map((branch) => (
                  <option key={branch.id} value={branch.id}>
                    {branch.name}
                  </option>
                ))}
              </FormSelect>
              <FormSelect
                label="Supplier"
                onChange={(event) => setPoSupplierId(event.target.value)}
                value={poSupplierId}
              >
                {suppliers.map((sup) => (
                  <option key={sup.id} value={sup.id}>
                    {sup.name}
                  </option>
                ))}
              </FormSelect>
            </>
          )}

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                Order items
              </span>
              {ingredients.length > 0 && (
                <SecondaryButton
                  onClick={() => {
                    const firstIng = ingredients[0]
                    if (!firstIng) return
                    setPoLines((prev) => [
                      ...prev,
                      {
                        ingredient_id: firstIng.id,
                        quantity_ordered: '10',
                        unit_cost: firstIng.unit_cost,
                      },
                    ])
                  }}
                  type="button"
                >
                  <Plus aria-hidden="true" size={14} />
                  Add line
                </SecondaryButton>
              )}
            </div>
            {poLines.map((line, idx) => (
              <div className="rounded-xl border border-bm-border p-3 space-y-2" key={idx}>
                <div className="flex items-end gap-2">
                  <div className="flex-1">
                    <FormSelect
                      label={`Ingredient #${idx + 1}`}
                      onChange={(event) => {
                        const nextId = event.target.value
                        const match = ingredients.find((ing) => ing.id === nextId)
                        setPoLines((prev) =>
                          prev.map((row, rowIdx) =>
                            rowIdx === idx
                              ? {
                                  ...row,
                                  ingredient_id: nextId,
                                  unit_cost: match ? match.unit_cost : row.unit_cost,
                                }
                              : row,
                          ),
                        )
                      }}
                      value={line.ingredient_id}
                    >
                      {ingredients.map((ing) => (
                        <option key={ing.id} value={ing.id}>
                          {ing.name} ({ing.unit})
                        </option>
                      ))}
                    </FormSelect>
                  </div>
                  {poLines.length > 1 && (
                    <SecondaryButton
                      aria-label={`Remove line ${idx + 1}`}
                      onClick={() =>
                        setPoLines((prev) => prev.filter((_, rowIdx) => rowIdx !== idx))
                      }
                      type="button"
                    >
                      <Trash2 aria-hidden="true" size={14} />
                    </SecondaryButton>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <FormInput
                    label="Quantity ordered"
                    onChange={(event) =>
                      setPoLines((prev) =>
                        prev.map((row, rowIdx) =>
                          rowIdx === idx ? { ...row, quantity_ordered: event.target.value } : row,
                        ),
                      )
                    }
                    step="any"
                    type="number"
                    value={line.quantity_ordered}
                  />
                  <FormInput
                    label="Unit cost"
                    onChange={(event) =>
                      setPoLines((prev) =>
                        prev.map((row, rowIdx) =>
                          rowIdx === idx ? { ...row, unit_cost: event.target.value } : row,
                        ),
                      )
                    }
                    step="any"
                    type="number"
                    value={line.unit_cost}
                  />
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <FormInput
              label="Expected delivery date"
              onChange={(event) => setPoExpectedDate(event.target.value)}
              type="date"
              value={poExpectedDate}
            />
            <FormInput
              label="Tax amount"
              onChange={(event) => setPoTaxAmount(event.target.value)}
              step="any"
              type="number"
              value={poTaxAmount}
            />
            <FormSelect
              label="Payment status"
              onChange={(event) =>
                setPoPaymentStatus(event.target.value as PurchaseOrderPaymentStatus)
              }
              value={poPaymentStatus}
            >
              <option value="unpaid">Unpaid</option>
              <option value="partial">Partial</option>
              <option value="paid">Paid</option>
            </FormSelect>
          </div>
          <FormInput
            label="Notes (optional)"
            onChange={(event) => setPoNotes(event.target.value)}
            placeholder="Delivery window or reference"
            value={poNotes}
          />
          <div className="flex justify-end gap-2 pt-2">
            <SecondaryButton onClick={() => setPoModalOpen(false)} type="button">
              Cancel
            </SecondaryButton>
            <PrimaryButton disabled={saving} type="submit">
              {saving ? 'Saving...' : editingPo ? 'Save draft PO' : 'Create draft PO'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <Modal
        onClose={() => setReceivingPo(null)}
        open={receivingPo !== null}
        title="Confirm purchase order receiving"
      >
        {receivingPo && (
          <form className="space-y-4" onSubmit={handleReceiveSubmit}>
            {receiveError && (
              <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{receiveError}</p>
            )}
            <p className="text-xs text-bm-muted">
              Confirm quantities physically received at{' '}
              <span className="font-semibold text-bm-text">
                {receivingPo.branch_name ?? receivingPo.branch_id}
              </span>
              .
            </p>
            {receivingPo.items.map((item) => (
              <FormInput
                disabled={Number(item.remaining_quantity) <= 0}
                key={item.id}
                label={`${item.ingredient_name ?? item.ingredient_id} (remaining: ${formatDecimal(item.remaining_quantity)} ${item.unit ?? ''})`}
                onChange={(event) =>
                  setReceiveQuantities((prev) => ({ ...prev, [item.id]: event.target.value }))
                }
                step="any"
                type="number"
                value={receiveQuantities[item.id] ?? ''}
              />
            ))}
            <FormInput
              label="Receiving note (optional)"
              onChange={(event) => setReceiveNote(event.target.value)}
              placeholder="Packing slip #"
              value={receiveNote}
            />
            <div className="flex justify-end gap-2 pt-2">
              <SecondaryButton onClick={() => setReceivingPo(null)} type="button">
                Cancel
              </SecondaryButton>
              <PrimaryButton disabled={saving} type="submit">
                {saving ? 'Confirming...' : 'Confirm receipt'}
              </PrimaryButton>
            </div>
          </form>
        )}
      </Modal>

      <Modal
        onClose={() => setRejectingPo(null)}
        open={rejectingPo !== null}
        title="Reject purchase order"
      >
        <form className="space-y-4" onSubmit={handleRejectSubmit}>
          {rejectError && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{rejectError}</p>
          )}
          <FormInput
            label="Rejection reason"
            onChange={(event) => setRejectReason(event.target.value)}
            placeholder="e.g. Price exceeds budget"
            value={rejectReason}
          />
          <div className="flex justify-end gap-2 pt-2">
            <SecondaryButton onClick={() => setRejectingPo(null)} type="button">
              Cancel
            </SecondaryButton>
            <PrimaryButton disabled={saving} type="submit">
              {saving ? 'Rejecting...' : 'Confirm reject'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <Modal
        onClose={() => setHistoryPo(null)}
        open={historyPo !== null}
        title={historyPo ? `PO history — ${historyPo.supplier_name ?? historyPo.id}` : 'PO history'}
      >
        <div className="space-y-4 text-xs">
          {historyError && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{historyError}</p>
          )}
          {historyLoading ? (
            <LoadingState label="Loading PO history..." />
          ) : (
            <>
              <div>
                <h3 className="mb-2 font-semibold text-bm-text">Receiving transactions</h3>
                {receiptLogs.length === 0 ? (
                  <p className="text-bm-muted">No inventory receipts recorded yet.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {receiptLogs.map((tx) => (
                      <li className="rounded-lg border border-bm-border px-3 py-2" key={tx.id}>
                        <span className="font-semibold text-bm-text">
                          +{formatDecimal(tx.quantity_delta)} {tx.unit ?? ''} {tx.ingredient_name}
                        </span>{' '}
                        <span className="text-bm-muted">
                          ({tx.occurred_at.slice(0, 10)}) {tx.note ? `· ${tx.note}` : ''}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <h3 className="mb-2 font-semibold text-bm-text">Audit log</h3>
                {auditEvents.length === 0 ? (
                  <p className="text-bm-muted">No audit events recorded.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {auditEvents.map((ev) => (
                      <li className="rounded-lg border border-bm-border px-3 py-2" key={ev.id}>
                        <span className="font-semibold text-bm-text">{ev.action}</span>{' '}
                        <span className="text-bm-muted">
                          by {ev.actor_email_snapshot ?? 'system'} ({ev.occurred_at.slice(0, 16)})
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          )}
        </div>
      </Modal>
    </div>
  )
}

export default PurchasesPage
