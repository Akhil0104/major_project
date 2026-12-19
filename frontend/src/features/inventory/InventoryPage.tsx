import {
  AlertTriangle,
  ArrowLeftRight,
  Boxes,
  ClipboardCheck,
  Plus,
  RefreshCw,
  SlidersHorizontal,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getIngredients } from '../../api/intelligenceApi'
import {
  getBranchInventory,
  getInventoryTransactions,
  recordStockAdjustment,
  recordStockCount,
  recordStockTransfer,
  updateBranchStockThresholds,
} from '../../api/inventoryApi'
import type {
  BranchStockItem,
  BranchStockSummary,
  Ingredient,
  InventoryMovementType,
  InventoryTransactionRecord,
} from '../../api/types'
import {
  DataTable,
  EmptyState,
  ErrorState,
  FilterDropdown,
  FormInput,
  FormSelect,
  Modal,
  PageHeader,
  PrimaryButton,
  SearchBar,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
} from '../../components/ui'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { KpiCardSkeleton, TableSkeleton } from '../../components/Skeletons'
import { formatDecimal, formatMoney, isValidNonNegativeDecimal, isValidPositiveDecimal } from '../menu/menuEngineering'
import { useWorkspace } from '../workspace/useWorkspace'

type ActiveModal = 'adjustment' | 'count' | 'transfer' | 'thresholds' | null

function movementTone(type: InventoryMovementType) {
  if (type === 'purchase_receipt' || type === 'transfer_in' || type === 'return') return 'success'
  if (type === 'waste' || type === 'sale_deduction' || type === 'transfer_out') return 'warning'
  return 'info'
}

function movementLabel(type: InventoryMovementType) {
  return type.replace(/_/g, ' ')
}

function InventoryPage() {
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

  const [searchQuery, setSearchQuery] = useState('')
  const [lowStockOnly, setLowStockOnly] = useState(false)
  const [movementFilter, setMovementFilter] = useState<string>('all')

  const [summary, setSummary] = useState<BranchStockSummary | null>(null)
  const [transactions, setTransactions] = useState<InventoryTransactionRecord[]>([])
  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [toast, setToast] = useState<string | null>(null)

  const [modal, setModal] = useState<ActiveModal>(null)
  const [targetRow, setTargetRow] = useState<BranchStockItem | null>(null)
  const [formBranchId, setFormBranchId] = useState('')
  const [formToBranchId, setFormToBranchId] = useState('')
  const [formIngredientId, setFormIngredientId] = useState('')
  const [formQty, setFormQty] = useState('')
  const [formReorder, setFormReorder] = useState('')
  const [formNote, setFormNote] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [invData, txList, ingList] = await Promise.all([
        getBranchInventory(restaurant.id, {
          branch_id: activeBranchParam,
          search: searchQuery.trim() || undefined,
          low_stock_only: lowStockOnly || undefined,
        }),
        getInventoryTransactions(restaurant.id, {
          branch_id: activeBranchParam,
          movement_type:
            movementFilter !== 'all' ? (movementFilter as InventoryMovementType) : undefined,
          limit: 100,
        }),
        getIngredients(restaurant.id),
      ])
      setSummary(invData)
      setTransactions(txList)
      setIngredients(ingList)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, activeBranchParam, searchQuery, lowStockOnly, movementFilter])

  useEffect(() => {
    let active = true
    Promise.all([
      getBranchInventory(restaurant.id, {
        branch_id: activeBranchParam,
        search: searchQuery.trim() || undefined,
        low_stock_only: lowStockOnly || undefined,
      }),
      getInventoryTransactions(restaurant.id, {
        branch_id: activeBranchParam,
        movement_type:
          movementFilter !== 'all' ? (movementFilter as InventoryMovementType) : undefined,
        limit: 100,
      }),
      getIngredients(restaurant.id),
    ])
      .then(([invData, txList, ingList]) => {
        if (active) {
          setSummary(invData)
          setTransactions(txList)
          setIngredients(ingList)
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
  }, [restaurant.id, activeBranchParam, searchQuery, lowStockOnly, movementFilter, reloadToken])

  function openActionModal(nextModal: ActiveModal, row?: BranchStockItem) {
    setFormError(null)
    const defaultBranch = row?.branch_id ?? activeBranchParam ?? activeBranches[0]?.id ?? ''
    const otherBranch = activeBranches.find((b) => b.id !== defaultBranch)?.id ?? ''
    setTargetRow(row ?? null)
    setFormBranchId(defaultBranch)
    setFormToBranchId(otherBranch)
    setFormIngredientId(row?.ingredient_id ?? ingredients[0]?.id ?? '')
    setFormQty(
      nextModal === 'thresholds'
        ? row?.low_stock_threshold ?? ''
        : nextModal === 'count'
          ? row?.current_stock ?? ''
          : '',
    )
    setFormReorder(row?.reorder_level ?? '')
    setFormNote('')
    setModal(nextModal)
  }

  async function handleSubmitModal(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    if (modal === 'adjustment') {
      const parsed = Number(formQty)
      if (!formBranchId || !formIngredientId || !Number.isFinite(parsed) || parsed === 0) {
        setFormError('Select a branch, ingredient, and a nonzero quantity delta.')
        return
      }
      setSaving(true)
      try {
        await recordStockAdjustment(restaurant.id, {
          branch_id: formBranchId,
          ingredient_id: formIngredientId,
          quantity_delta: formQty.trim(),
          note: formNote.trim() || null,
        })
        setModal(null)
        setToast('Inventory adjustment recorded.')
        await refreshData()
      } catch (err) {
        setFormError(getApiErrorMessage(err))
      } finally {
        setSaving(false)
      }
      return
    }

    if (modal === 'count') {
      if (!formBranchId || !formIngredientId || !isValidNonNegativeDecimal(formQty)) {
        setFormError('Enter a valid non-negative counted quantity.')
        return
      }
      setSaving(true)
      try {
        await recordStockCount(restaurant.id, {
          branch_id: formBranchId,
          ingredient_id: formIngredientId,
          counted_quantity: formQty.trim(),
          note: formNote.trim() || null,
        })
        setModal(null)
        setToast('Physical stock count reconciled.')
        await refreshData()
      } catch (err) {
        setFormError(getApiErrorMessage(err))
      } finally {
        setSaving(false)
      }
      return
    }

    if (modal === 'transfer') {
      if (
        !formBranchId ||
        !formToBranchId ||
        formBranchId === formToBranchId ||
        !formIngredientId ||
        !isValidPositiveDecimal(formQty)
      ) {
        setFormError('Choose distinct source and destination branches and a positive quantity.')
        return
      }
      setSaving(true)
      try {
        await recordStockTransfer(restaurant.id, {
          from_branch_id: formBranchId,
          to_branch_id: formToBranchId,
          ingredient_id: formIngredientId,
          quantity: formQty.trim(),
          note: formNote.trim() || null,
        })
        setModal(null)
        setToast('Inter-branch stock transfer completed.')
        await refreshData()
      } catch (err) {
        setFormError(getApiErrorMessage(err))
      } finally {
        setSaving(false)
      }
      return
    }

    if (modal === 'thresholds' && targetRow) {
      if (
        (formQty.trim() !== '' && !isValidNonNegativeDecimal(formQty)) ||
        (formReorder.trim() !== '' && !isValidNonNegativeDecimal(formReorder))
      ) {
        setFormError('Thresholds must be non-negative numbers.')
        return
      }
      setSaving(true)
      try {
        await updateBranchStockThresholds(
          restaurant.id,
          targetRow.branch_id,
          targetRow.ingredient_id,
          {
            low_stock_threshold: formQty.trim() === '' ? null : formQty.trim(),
            reorder_level: formReorder.trim() === '' ? null : formReorder.trim(),
          },
        )
        setModal(null)
        setToast('Branch stock thresholds updated.')
        await refreshData()
      } catch (err) {
        setFormError(getApiErrorMessage(err))
      } finally {
        setSaving(false)
      }
    }
  }

  const stockColumns: DataTableColumn<BranchStockItem>[] = [
    {
      key: 'ingredient',
      header: 'Ingredient',
      render: (row) => (
        <div>
          <p className="font-semibold text-bm-text">{row.ingredient_name}</p>
          <p className="text-xs text-bm-muted">{row.branch_name}</p>
        </div>
      ),
    },
    {
      key: 'stock',
      header: 'Branch stock',
      render: (row) => (
        <span className="font-semibold text-bm-text">
          {formatDecimal(row.current_stock)} {row.unit}
        </span>
      ),
    },
    {
      key: 'thresholds',
      header: 'Low / Reorder',
      render: (row) => (
        <span className="text-xs text-bm-muted">
          {row.low_stock_threshold ? formatDecimal(row.low_stock_threshold) : '—'} /{' '}
          {row.reorder_level ? formatDecimal(row.reorder_level) : '—'}
        </span>
      ),
    },
    {
      key: 'value',
      header: 'Valuation',
      render: (row) => (
        <span className="font-medium text-bm-text">
          {summary ? formatMoney(summary.currency, row.stock_value) : row.stock_value}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) =>
        row.is_low_stock ? (
          <StatusBadge tone="critical">Low stock</StatusBadge>
        ) : row.needs_reorder ? (
          <StatusBadge tone="warning">Reorder</StatusBadge>
        ) : (
          <StatusBadge tone="success">Healthy</StatusBadge>
        ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) =>
        canManage ? (
          <div className="flex flex-wrap gap-2">
            <SecondaryButton onClick={() => openActionModal('count', row)} type="button">
              Count
            </SecondaryButton>
            <SecondaryButton onClick={() => openActionModal('thresholds', row)} type="button">
              Thresholds
            </SecondaryButton>
          </div>
        ) : (
          <span className="text-xs text-bm-muted">View only</span>
        ),
    },
  ]

  const txColumns: DataTableColumn<InventoryTransactionRecord>[] = [
    {
      key: 'occurred',
      header: 'Timestamp',
      render: (tx) => (
        <span className="text-xs text-bm-muted">
          {new Date(tx.occurred_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: 'item',
      header: 'Ingredient & Branch',
      render: (tx) => (
        <div>
          <p className="font-medium text-bm-text">{tx.ingredient_name ?? tx.ingredient_id}</p>
          <p className="text-xs text-bm-muted">{tx.branch_name ?? tx.branch_id}</p>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Movement',
      render: (tx) => (
        <StatusBadge tone={movementTone(tx.movement_type)}>
          {movementLabel(tx.movement_type)}
        </StatusBadge>
      ),
    },
    {
      key: 'delta',
      header: 'Quantity delta',
      render: (tx) => {
        const num = Number(tx.quantity_delta)
        return (
          <span className={num > 0 ? 'font-semibold text-emerald-700' : 'font-semibold text-amber-700'}>
            {num > 0 ? '+' : ''}
            {formatDecimal(tx.quantity_delta)} {tx.unit ?? ''}
          </span>
        )
      },
    },
    {
      key: 'note',
      header: 'Note',
      render: (tx) => <span className="text-xs text-bm-muted">{tx.note ?? '—'}</span>,
    },
  ]

  return (
    <div className="space-y-6">
      {toast && <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />}

      <PageHeader
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to="/purchases">
              <SecondaryButton type="button">Purchases</SecondaryButton>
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
            {canManage && activeBranches.length > 0 && ingredients.length > 0 && (
              <>
                <SecondaryButton onClick={() => openActionModal('transfer')} type="button">
                  <ArrowLeftRight aria-hidden="true" size={16} />
                  Transfer
                </SecondaryButton>
                <PrimaryButton onClick={() => openActionModal('adjustment')} type="button">
                  <Plus aria-hidden="true" size={16} />
                  Adjust stock
                </PrimaryButton>
              </>
            )}
          </div>
        }
        description="Track branch-level ingredient stock balances, thresholds, physical counts, inter-branch transfers, and movement history."
        eyebrow="Operations"
        title="Branch inventory"
      />

      {!canManage && (
        <p className="rounded-xl border border-bm-border bg-slate-50 px-4 py-2.5 text-xs text-bm-muted">
          Read-only access: your role can inspect branch balances and movement history, but cannot adjust or transfer stock.
        </p>
      )}

      {loading && !summary ? (
        <div aria-label="Loading branch inventory..." className="space-y-6" role="status">
          <span className="sr-only">Loading branch inventory...</span>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
          </div>
          <TableSkeleton columns={6} rows={5} />
        </div>
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={() => {
            setLoading(true)
            setReloadToken((t) => t + 1)
          }}
          title="Could not load inventory"
        />
      ) : summary ? (
        <>
          <StaggerContainer className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StaggerItem>
              <StatCard
                icon={<Boxes aria-hidden="true" size={18} />}
                label="Tracked branch items"
                value={summary.total_items.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<AlertTriangle aria-hidden="true" size={18} />}
                label="Low stock alerts"
                tone={summary.low_stock_count > 0 ? 'warning' : 'success'}
                value={summary.low_stock_count.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<ClipboardCheck aria-hidden="true" size={18} />}
                label="Reorder needed"
                value={summary.reorder_count.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<SlidersHorizontal aria-hidden="true" size={18} />}
                label="Total stock value"
                value={formatMoney(summary.currency, summary.total_stock_value)}
              />
            </StaggerItem>
          </StaggerContainer>

          <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
            <div className="bm-operation-toolbar flex flex-wrap items-end gap-3 p-4">
              <div className="min-w-[200px] flex-1">
                <SearchBar
                  onChange={setSearchQuery}
                  placeholder="Search ingredients..."
                  value={searchQuery}
                />
              </div>
              <FilterDropdown
                label="Branch"
                onChange={(value) => setBranchSelection({ syncKey: branchScopeKey, value })}
                options={[
                  { value: 'all', label: 'All active branches' },
                  ...branches.map((branch) => ({
                    value: branch.id,
                    label: branch.is_active ? branch.name : `${branch.name} (inactive)`,
                  })),
                ]}
                value={branchFilter}
              />
              <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-bm-border px-3 py-2 text-xs font-medium text-bm-text">
                <input
                  checked={lowStockOnly}
                  onChange={(event) => setLowStockOnly(event.target.checked)}
                  type="checkbox"
                />
                Low stock / reorder only
              </label>
            </div>

            <div className="mt-4">
              {summary.items.length === 0 ? (
                searchQuery.trim() || lowStockOnly || branchFilter !== 'all' ? (
                  <EmptyState
                    action={
                      <SecondaryButton
                        onClick={() => {
                          setSearchQuery('')
                          setLowStockOnly(false)
                          setBranchSelection({ syncKey: branchScopeKey, value: 'all' })
                        }}
                      >
                        Clear filters
                      </SecondaryButton>
                    }
                    description="No branch stock balances match your current search or filters."
                    icon={Boxes}
                    title="No matching inventory records"
                  />
                ) : (
                  <EmptyState
                    action={
                      canManage ? (
                        <Link
                          className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-bm-blue-800"
                          to="/ingredients"
                        >
                          Manage ingredients
                        </Link>
                      ) : undefined
                    }
                    description="Ingredient stock data is not available yet. Add ingredients or record initial stock counts to begin tracking branch inventory."
                    icon={Boxes}
                    title="No matching inventory records"
                  />
                )
              ) : (
                <DataTable
                  columns={stockColumns}
                  getRowKey={(row) => `${row.branch_id}-${row.ingredient_id}`}
                  rows={summary.items}
                />
              )}
            </div>
          </section>

          <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-bm-text">Inventory movement ledger</h2>
                <p className="text-xs text-bm-muted">
                  Auditable history of adjustments, receipts, transfers, and stock counts.
                </p>
              </div>
              <FilterDropdown
                label="Movement"
                onChange={setMovementFilter}
                options={[
                  { value: 'all', label: 'All movements' },
                  { value: 'purchase_receipt', label: 'Purchase receipts' },
                  { value: 'adjustment', label: 'Adjustments & counts' },
                  { value: 'transfer_in', label: 'Transfers in' },
                  { value: 'transfer_out', label: 'Transfers out' },
                  { value: 'waste', label: 'Waste' },
                ]}
                value={movementFilter}
              />
            </div>

            {transactions.length === 0 ? (
              <EmptyState
                description="Stock adjustments, transfers, and confirmed purchase receipts appear here."
                title="No inventory movements recorded"
              />
            ) : (
              <DataTable
                columns={txColumns}
                getRowKey={(tx) => tx.id}
                rows={transactions}
              />
            )}
          </section>
        </>
      ) : null}

      <Modal
        onClose={() => setModal(null)}
        open={modal !== null}
        title={
          modal === 'adjustment'
            ? 'Record stock adjustment'
            : modal === 'count'
              ? 'Record physical stock count'
              : modal === 'transfer'
                ? 'Transfer stock between branches'
                : 'Update branch stock thresholds'
        }
      >
        <form className="space-y-4" onSubmit={handleSubmitModal}>
          {formError && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{formError}</p>
          )}

          {modal !== 'thresholds' && (
            <>
              <FormSelect
                disabled={modal === 'count' && targetRow !== null}
                label={modal === 'transfer' ? 'Source branch' : 'Branch'}
                onChange={(event) => setFormBranchId(event.target.value)}
                value={formBranchId}
              >
                {activeBranches.map((branch) => (
                  <option key={branch.id} value={branch.id}>
                    {branch.name}
                  </option>
                ))}
              </FormSelect>

              {modal === 'transfer' && (
                <FormSelect
                  label="Destination branch"
                  onChange={(event) => setFormToBranchId(event.target.value)}
                  value={formToBranchId}
                >
                  {activeBranches.map((branch) => (
                    <option key={branch.id} value={branch.id}>
                      {branch.name}
                    </option>
                  ))}
                </FormSelect>
              )}

              <FormSelect
                disabled={modal === 'count' && targetRow !== null}
                label="Ingredient"
                onChange={(event) => setFormIngredientId(event.target.value)}
                value={formIngredientId}
              >
                {ingredients.map((ing) => (
                  <option key={ing.id} value={ing.id}>
                    {ing.name} ({ing.unit})
                  </option>
                ))}
              </FormSelect>
            </>
          )}

          {modal === 'thresholds' ? (
            <>
              <FormInput
                label="Low-stock threshold (optional)"
                onChange={(event) => setFormQty(event.target.value)}
                placeholder="e.g. 5.00"
                type="number"
                value={formQty}
              />
              <FormInput
                label="Reorder level (optional)"
                onChange={(event) => setFormReorder(event.target.value)}
                placeholder="e.g. 10.00"
                type="number"
                value={formReorder}
              />
            </>
          ) : (
            <>
              <FormInput
                label={
                  modal === 'adjustment'
                    ? 'Quantity delta (positive or negative)'
                    : modal === 'count'
                      ? 'Counted quantity'
                      : 'Transfer quantity'
                }
                onChange={(event) => setFormQty(event.target.value)}
                placeholder={modal === 'adjustment' ? 'e.g. 10 or -2.5' : 'e.g. 5'}
                step="any"
                type="number"
                value={formQty}
              />
              <FormInput
                label="Note (optional)"
                onChange={(event) => setFormNote(event.target.value)}
                placeholder="Reason or reference"
                value={formNote}
              />
            </>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <SecondaryButton onClick={() => setModal(null)} type="button">
              Cancel
            </SecondaryButton>
            <PrimaryButton disabled={saving} type="submit">
              {saving ? 'Saving...' : 'Save'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>
    </div>
  )
}

export default InventoryPage
