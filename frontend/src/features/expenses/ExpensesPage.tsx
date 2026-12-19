import { CircleDollarSign, Plus, Receipt, RefreshCw, TrendingDown } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../api/client'
import {
  createExpense,
  getExpenses,
  getExpenseSummary,
  updateExpense,
  voidExpense,
} from '../../api/expensesApi'
import type { ExpenseRecord, ExpenseSummary } from '../../api/types'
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
  PrimaryButton,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
  type DateRangePreset,
} from '../../components/ui'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { KpiCardSkeleton, TableSkeleton } from '../../components/Skeletons'
import { formatMoney, formatPercent, isValidPositiveDecimal } from '../menu/menuEngineering'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

function ExpensesPage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset, setDateRangePreset } =
    useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'

  const activeBranches = useMemo(
    () => branches.filter((branch) => branch.is_active),
    [branches],
  )

  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const preset = setDateRangePreset ? dateRangePreset : localPreset
  const setPreset = setDateRangePreset ?? setLocalPreset
  const { current } = useMemo(() => dashboardDateRanges(preset), [preset])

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

  const [categoryFilter, setCategoryFilter] = useState('')
  const [expenses, setExpenses] = useState<ExpenseRecord[]>([])
  const [summary, setSummary] = useState<ExpenseSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [toast, setToast] = useState<string | null>(null)

  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<ExpenseRecord | null>(null)
  const [expBranchId, setExpBranchId] = useState('')
  const [expCategory, setExpCategory] = useState('')
  const [expAmount, setExpAmount] = useState('')
  const [expDate, setExpDate] = useState(todayIso())
  const [expDesc, setExpDesc] = useState('')
  const [expRef, setExpRef] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [voidTarget, setVoidTarget] = useState<ExpenseRecord | null>(null)

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [rows, sumData] = await Promise.all([
        getExpenses(restaurant.id, {
          branch_id: activeBranchParam,
          category: categoryFilter.trim() || undefined,
          start_date: current.startDate,
          end_date: current.endDate,
          include_voided: true,
        }),
        getExpenseSummary(restaurant.id, current.startDate, current.endDate, activeBranchParam),
      ])
      setExpenses(rows)
      setSummary(sumData)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, activeBranchParam, categoryFilter, current.startDate, current.endDate])

  useEffect(() => {
    let active = true
    Promise.all([
      getExpenses(restaurant.id, {
        branch_id: activeBranchParam,
        category: categoryFilter.trim() || undefined,
        start_date: current.startDate,
        end_date: current.endDate,
        include_voided: true,
      }),
      getExpenseSummary(restaurant.id, current.startDate, current.endDate, activeBranchParam),
    ])
      .then(([rows, sumData]) => {
        if (active) {
          setExpenses(rows)
          setSummary(sumData)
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
  }, [restaurant.id, activeBranchParam, categoryFilter, current.startDate, current.endDate, reloadToken])

  function openCreate() {
    setEditing(null)
    setExpBranchId(activeBranchParam ?? '')
    setExpCategory('')
    setExpAmount('')
    setExpDate(todayIso())
    setExpDesc('')
    setExpRef('')
    setFormError(null)
    setModalOpen(true)
  }

  function openEdit(expense: ExpenseRecord) {
    setEditing(expense)
    setExpBranchId(expense.branch_id ?? '')
    setExpCategory(expense.category)
    setExpAmount(expense.amount)
    setExpDate(expense.expense_date)
    setExpDesc(expense.description ?? '')
    setExpRef(expense.receipt_reference ?? '')
    setFormError(null)
    setModalOpen(true)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)
    if (!editing && (!expCategory.trim() || !isValidPositiveDecimal(expAmount) || !expDate)) {
      setFormError('Enter a category, positive amount, and expense date.')
      return
    }
    setSaving(true)
    try {
      if (editing) {
        await updateExpense(restaurant.id, editing.id, {
          description: expDesc.trim() || null,
          receipt_reference: expRef.trim() || null,
        })
        setToast('Expense updated.')
      } else {
        await createExpense(restaurant.id, {
          branch_id: expBranchId || null,
          category: expCategory.trim(),
          amount: expAmount.trim(),
          expense_date: expDate,
          description: expDesc.trim() || null,
          receipt_reference: expRef.trim() || null,
        })
        setToast('Expense recorded.')
      }
      setModalOpen(false)
      await refreshData()
    } catch (err) {
      setFormError(getApiErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function handleConfirmVoid() {
    if (!voidTarget) return
    try {
      await voidExpense(restaurant.id, voidTarget.id)
      setVoidTarget(null)
      setToast('Expense voided.')
      await refreshData()
    } catch (err) {
      setError(getApiErrorMessage(err))
      setVoidTarget(null)
    }
  }

  const columns: DataTableColumn<ExpenseRecord>[] = [
    {
      key: 'date',
      header: 'Date',
      render: (row) => <span className="text-xs font-medium text-bm-text">{row.expense_date}</span>,
    },
    {
      key: 'category',
      header: 'Category & Branch',
      render: (row) => (
        <div>
          <p className="font-semibold text-bm-text">{row.category}</p>
          <p className="text-xs text-bm-muted">{row.branch_name ?? 'Restaurant-wide'}</p>
        </div>
      ),
    },
    {
      key: 'description',
      header: 'Description / Receipt',
      render: (row) => (
        <div className="text-xs text-bm-muted">
          <p>{row.description ?? '—'}</p>
          {row.receipt_reference && <p>Ref: {row.receipt_reference}</p>}
        </div>
      ),
    },
    {
      key: 'amount',
      header: 'Amount',
      render: (row) => (
        <span className={row.voided_at ? 'text-bm-muted line-through' : 'font-semibold text-bm-text'}>
          {formatMoney(row.currency, row.amount)}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) =>
        row.voided_at ? (
          <StatusBadge tone="critical">Voided</StatusBadge>
        ) : (
          <StatusBadge tone="success">Active</StatusBadge>
        ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) =>
        canManage && !row.voided_at ? (
          <div className="flex gap-2">
            <SecondaryButton onClick={() => openEdit(row)} type="button">
              Edit
            </SecondaryButton>
            <SecondaryButton onClick={() => setVoidTarget(row)} type="button">
              Void
            </SecondaryButton>
          </div>
        ) : (
          <span className="text-xs text-bm-muted">{row.voided_at ? 'Locked' : 'View only'}</span>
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
          Read-only access: your role can inspect expense records, but only owners and managers can
          create, edit, or void expenses.
        </div>
      )}

      <PageHeader
        actions={
          <div className="flex flex-wrap gap-2">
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
            {canManage && (
              <PrimaryButton onClick={openCreate} type="button">
                <Plus aria-hidden="true" size={16} />
                Record expense
              </PrimaryButton>
            )}
          </div>
        }
        description={`Track operational expenses, category distributions, and net operating results (${current.startDate} through ${current.endDate}).`}
        eyebrow="Finance"
        title="Operational expenses"
      />

      {loading && !summary ? (
        <div aria-label="Loading expense summary..." className="space-y-6" role="status">
          <span className="sr-only">Loading expense summary...</span>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
          </div>
          <TableSkeleton columns={5} rows={5} />
        </div>
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={() => {
            setLoading(true)
            setReloadToken((t) => t + 1)
          }}
          title="Could not load expenses"
        />
      ) : summary ? (
        <>
          <StaggerContainer className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StaggerItem>
              <StatCard
                icon={<Receipt aria-hidden="true" size={18} />}
                label="Total expenses"
                value={formatMoney(summary.currency, summary.total_expenses)}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<TrendingDown aria-hidden="true" size={18} />}
                label="Ingredient waste cost"
                value={formatMoney(summary.currency, summary.waste_cost)}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<CircleDollarSign aria-hidden="true" size={18} />}
                label="Sales revenue"
                value={formatMoney(summary.currency, summary.sales_revenue)}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<CircleDollarSign aria-hidden="true" size={18} />}
                label="Net operating result"
                tone={Number(summary.net_operating_result) >= 0 ? 'success' : 'warning'}
                value={formatMoney(summary.currency, summary.net_operating_result)}
              />
            </StaggerItem>
          </StaggerContainer>

          <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
            <div className="bm-operation-toolbar mb-4 flex flex-wrap items-end gap-3 p-4">
              <DateRangeSelector onChange={setPreset} value={preset} />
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
              <div className="w-48">
                <FormInput
                  label="Category filter"
                  onChange={(event) => setCategoryFilter(event.target.value)}
                  placeholder="e.g. Utilities"
                  value={categoryFilter}
                />
              </div>
            </div>

            {expenses.length === 0 ? (
              <EmptyState
                description="Record operational expenses to track branch overhead and category totals."
                title="No expenses recorded in this period"
              />
            ) : (
              <DataTable columns={columns} getRowKey={(row) => row.id} rows={expenses} />
            )}
          </section>

          {summary.by_category.length > 0 && (
            <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
              <h2 className="text-base font-semibold text-bm-text">Expenses by category</h2>
              <div className="mt-3 divide-y divide-bm-border">
                {summary.by_category.map((cat) => (
                  <div className="flex items-center justify-between py-2.5 text-sm" key={cat.category}>
                    <span className="font-medium text-bm-text">
                      {cat.category}{' '}
                      <span className="text-xs text-bm-muted">({cat.record_count} entries)</span>
                    </span>
                    <span className="font-semibold text-bm-text">
                      {formatMoney(summary.currency, cat.total_amount)} ·{' '}
                      <span className="text-xs text-bm-muted">{formatPercent(cat.share_pct)}</span>
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      ) : null}

      <Modal
        onClose={() => setModalOpen(false)}
        open={modalOpen}
        title={editing ? 'Edit expense details' : 'Record operational expense'}
      >
        <form className="space-y-4" onSubmit={handleSubmit}>
          {formError && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{formError}</p>
          )}
          {!editing && (
            <>
              <FormSelect
                label="Branch (optional)"
                onChange={(event) => setExpBranchId(event.target.value)}
                value={expBranchId}
              >
                <option value="">Restaurant-wide</option>
                {activeBranches.map((branch) => (
                  <option key={branch.id} value={branch.id}>
                    {branch.name}
                  </option>
                ))}
              </FormSelect>
              <FormInput
                label="Category"
                onChange={(event) => setExpCategory(event.target.value)}
                placeholder="e.g. Utilities, Rent, Maintenance"
                value={expCategory}
              />
              <div className="grid grid-cols-2 gap-3">
                <FormInput
                  label="Amount"
                  onChange={(event) => setExpAmount(event.target.value)}
                  step="any"
                  type="number"
                  value={expAmount}
                />
                <FormInput
                  label="Expense date"
                  onChange={(event) => setExpDate(event.target.value)}
                  type="date"
                  value={expDate}
                />
              </div>
            </>
          )}
          <FormInput
            label="Description (optional)"
            onChange={(event) => setExpDesc(event.target.value)}
            placeholder="Monthly electricity bill"
            value={expDesc}
          />
          <FormInput
            label="Receipt reference (optional)"
            onChange={(event) => setExpRef(event.target.value)}
            placeholder="INV-2026-12"
            value={expRef}
          />
          <div className="flex justify-end gap-2 pt-2">
            <SecondaryButton onClick={() => setModalOpen(false)} type="button">
              Cancel
            </SecondaryButton>
            <PrimaryButton disabled={saving} type="submit">
              {saving ? 'Saving...' : 'Save expense'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <ConfirmationDialog
        confirmLabel="Void expense"
        destructive
        message={
          voidTarget
            ? `Void ${voidTarget.category} (${formatMoney(voidTarget.currency, voidTarget.amount)})? Voided expenses are excluded from active totals.`
            : ''
        }
        onCancel={() => setVoidTarget(null)}
        onConfirm={() => void handleConfirmVoid()}
        open={voidTarget !== null}
        title="Void operational expense"
      />
    </div>
  )
}

export default ExpensesPage
