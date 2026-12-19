import { CircleDollarSign, Pencil, Plus, RefreshCw, Trash2, TrendingUp } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { createSale, getSales, getSalesSummary, updateSale, voidSale } from '../../api/salesApi'
import type { SaleRecord, SalesSummary } from '../../api/types'
import {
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
  Tabs,
  ToastNotification,
  type DataTableColumn,
  type DateRangePreset,
} from '../../components/ui'
import {
  formatDecimal,
  formatMoney,
  isValidNonNegativeDecimal,
  isValidPositiveDecimal,
} from '../menu/menuEngineering'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { TableSkeleton } from '../../components/Skeletons'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'
import ImportPage from './ImportPage'

type SalesTab = 'overview' | 'transactions' | 'import'

type SalesPageProps = {
  initialTab?: SalesTab
}

const PAGE_SIZE = 10

const SALES_TABS: Array<{ id: SalesTab; label: string }> = [
  { id: 'overview', label: 'Sales Overview' },
  { id: 'transactions', label: 'Sales Transactions' },
  { id: 'import', label: 'Import Sales Data' },
]

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

function SalesPage({ initialTab = 'transactions' }: SalesPageProps = {}) {
  const {
    restaurant,
    branches,
    selectedBranchId,
    dateRangePreset,
    setDateRangePreset,
  } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'
  const [activeTab, setActiveTab] = useState<SalesTab>(
    initialTab === 'import' && !canManage ? 'overview' : initialTab,
  )

  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const preset = setDateRangePreset ? dateRangePreset : localPreset
  const setPreset = setDateRangePreset ?? setLocalPreset
  const [useCustomDates, setUseCustomDates] = useState(false)
  const presetRange = useMemo(() => dashboardDateRanges(preset).current, [preset])
  const [customStart, setCustomStart] = useState(presetRange.startDate)
  const [customEnd, setCustomEnd] = useState(presetRange.endDate)
  const current = useCustomDates
    ? { startDate: customStart, endDate: customEnd }
    : presetRange
  const [breakdownView, setBreakdownView] = useState<'daily' | 'monthly' | 'yearly'>('daily')

  const branchScopeKey = `${restaurant.id}:${selectedBranchId}`
  const [branchFilterSelection, setBranchFilterSelection] = useState<{
    syncKey: string
    value: string
  }>({
    syncKey: branchScopeKey,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchFilterSelection.syncKey === branchScopeKey
      ? branchFilterSelection.value
      : selectedBranchId || 'all'
  const [searchQuery, setSearchQuery] = useState('')
  const [page, setPage] = useState(1)

  const [salesLines, setSalesLines] = useState<SaleRecord[]>([])
  const [summary, setSummary] = useState<SalesSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const activeBranches = useMemo(
    () => branches.filter((branch) => branch.is_active),
    [branches],
  )
  const defaultEntryBranchId = activeBranches.find((b) => b.id === selectedBranchId)?.id ?? ''

  const [businessDate, setBusinessDate] = useState(todayIso())
  const [entryBranchSelection, setEntryBranchSelection] = useState<{
    syncKey: string
    value: string
  }>({
    syncKey: branchScopeKey,
    value: defaultEntryBranchId,
  })
  const entryBranchId =
    entryBranchSelection.syncKey === branchScopeKey
      ? entryBranchSelection.value
      : defaultEntryBranchId

  const [itemName, setItemName] = useState('')
  const [quantity, setQuantity] = useState('1')
  const [unitPrice, setUnitPrice] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [toast, setToast] = useState<string | null>(null)

  const [editingSale, setEditingSale] = useState<SaleRecord | null>(null)
  const [editDate, setEditDate] = useState('')
  const [editBranchId, setEditBranchId] = useState('')
  const [editItemName, setEditItemName] = useState('')
  const [editQuantity, setEditQuantity] = useState('')
  const [editUnitPrice, setEditUnitPrice] = useState('')
  const [editError, setEditError] = useState<string | null>(null)
  const [editSaving, setEditSaving] = useState(false)

  const [voidingSale, setVoidingSale] = useState<SaleRecord | null>(null)
  const [voidReason, setVoidReason] = useState('')
  const [voidError, setVoidError] = useState<string | null>(null)
  const [voidBusy, setVoidBusy] = useState(false)

  const activeBranchParam = branchFilter !== 'all' ? branchFilter : undefined

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    if (current.startDate > current.endDate) {
      setError('Start date must be on or before end date.')
      setLoading(false)
      return
    }
    try {
      const [records, summaryData] = await Promise.all([
        getSales(restaurant.id, {
          start_date: current.startDate,
          end_date: current.endDate,
          branch_id: activeBranchParam,
          limit: 2000,
        }),
        getSalesSummary(
          restaurant.id,
          current.startDate,
          current.endDate,
          activeBranchParam,
        ),
      ])
      setSalesLines(Array.isArray(records) ? records : [])
      setSummary(summaryData ?? null)
      setError(null)
    } catch (requestError) {
      setSalesLines([])
      setSummary(null)
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, current.startDate, current.endDate, activeBranchParam])

  useEffect(() => {
    let active = true
    if (current.startDate > current.endDate) {
      Promise.resolve().then(() => {
        if (!active) return
        setError('Start date must be on or before end date.')
        setLoading(false)
      })
      return () => {
        active = false
      }
    }
    Promise.all([
      getSales(restaurant.id, {
        start_date: current.startDate,
        end_date: current.endDate,
        branch_id: activeBranchParam,
        limit: 2000,
      }),
      getSalesSummary(
        restaurant.id,
        current.startDate,
        current.endDate,
        activeBranchParam,
      ),
    ])
      .then(([records, summaryData]) => {
        if (active) {
          setSalesLines(Array.isArray(records) ? records : [])
          setSummary(summaryData ?? null)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setSalesLines([])
          setSummary(null)
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, current.startDate, current.endDate, activeBranchParam, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    const trimmedItem = itemName.trim()
    if (!businessDate) {
      setFormError('Select a business date.')
      return
    }
    if (!trimmedItem || trimmedItem.length > 160) {
      setFormError('Enter a menu item name (1 to 160 characters).')
      return
    }
    if (!isValidPositiveDecimal(quantity)) {
      setFormError('Quantity must be greater than 0 (up to 4 decimals).')
      return
    }
    if (!isValidNonNegativeDecimal(unitPrice)) {
      setFormError('Unit price must be a non-negative number (up to 4 decimals).')
      return
    }

    setSaving(true)
    try {
      const created = await createSale(restaurant.id, {
        business_date: businessDate,
        branch_id: entryBranchId || null,
        item_name: trimmedItem,
        quantity: quantity.trim(),
        unit_price: unitPrice.trim(),
      })
      setItemName('')
      setQuantity('1')
      setUnitPrice('')
      setToast(
        `Saved sale for "${created.item_name}" (${formatMoney(restaurant.currency, created.total_amount)}).`,
      )
      await refreshData()
    } catch (requestError) {
      setFormError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  function openEditModal(line: SaleRecord) {
    setEditingSale(line)
    setEditDate(line.business_date)
    setEditBranchId(line.branch_id ?? '')
    setEditItemName(line.item_name)
    setEditQuantity(String(line.quantity))
    setEditUnitPrice(String(line.unit_price))
    setEditError(null)
  }

  async function handleSaveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!editingSale) return
    const trimmedName = editItemName.trim()
    if (!editDate) {
      setEditError('Business date is required.')
      return
    }
    if (!trimmedName) {
      setEditError('Item name is required.')
      return
    }
    if (!isValidPositiveDecimal(editQuantity)) {
      setEditError('Quantity must be greater than zero.')
      return
    }
    if (!isValidNonNegativeDecimal(editUnitPrice)) {
      setEditError('Unit price must be zero or greater.')
      return
    }

    setEditError(null)
    setEditSaving(true)
    try {
      const updated = await updateSale(restaurant.id, editingSale.id, {
        business_date: editDate,
        branch_id: editBranchId || null,
        item_name: trimmedName,
        quantity: editQuantity.trim(),
        unit_price: editUnitPrice.trim(),
      })
      setEditingSale(null)
      setToast(
        `Updated sale for "${updated.item_name}" (${formatMoney(restaurant.currency, updated.total_amount)}).`,
      )
      await refreshData()
    } catch (requestError) {
      setEditError(getApiErrorMessage(requestError))
    } finally {
      setEditSaving(false)
    }
  }

  async function handleConfirmVoid(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!voidingSale) return
    setVoidError(null)
    setVoidBusy(true)
    try {
      const voided = await voidSale(restaurant.id, voidingSale.id, voidReason.trim() || undefined)
      setVoidingSale(null)
      setVoidReason('')
      setToast(`Voided sale "${voided.item_name}" (${voided.business_date}).`)
      await refreshData()
    } catch (requestError) {
      setVoidError(getApiErrorMessage(requestError))
    } finally {
      setVoidBusy(false)
    }
  }

  const filteredLines = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    if (!query) return salesLines
    return salesLines.filter(
      (line) =>
        line.item_name.toLowerCase().includes(query) ||
        (line.branch_name ?? 'all branches').toLowerCase().includes(query),
    )
  }, [salesLines, searchQuery])

  const pageCount = Math.max(1, Math.ceil(filteredLines.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const pagedLines = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredLines.slice(start, start + PAGE_SIZE)
  }, [filteredLines, currentPage])

  const averageLineValue = useMemo(() => {
    if (!summary || summary.sales_line_count <= 0) return '0.00'
    const rev = Number(summary.revenue)
    if (!Number.isFinite(rev)) return '0.00'
    return (rev / summary.sales_line_count).toFixed(2)
  }, [summary])

  const dailyTotals = useMemo(() => {
    const map = new Map<string, { date: string; revenue: number; units: number; count: number }>()
    for (const line of salesLines) {
      const curr = map.get(line.business_date) ?? {
        date: line.business_date,
        revenue: 0,
        units: 0,
        count: 0,
      }
      curr.revenue += Number(line.total_amount) || 0
      curr.units += Number(line.quantity) || 0
      curr.count += 1
      map.set(line.business_date, curr)
    }
    return Array.from(map.values()).sort((a, b) => b.date.localeCompare(a.date))
  }, [salesLines])

  const monthlyTotals = useMemo(() => {
    const map = new Map<string, { month: string; revenue: number; units: number; count: number }>()
    for (const line of salesLines) {
      const month = line.business_date.slice(0, 7)
      const curr = map.get(month) ?? { month, revenue: 0, units: 0, count: 0 }
      curr.revenue += Number(line.total_amount) || 0
      curr.units += Number(line.quantity) || 0
      curr.count += 1
      map.set(month, curr)
    }
    return Array.from(map.values()).sort((a, b) => b.month.localeCompare(a.month))
  }, [salesLines])

  const yearlyTotals = useMemo(() => {
    const map = new Map<string, { year: string; revenue: number; units: number; count: number }>()
    for (const line of salesLines) {
      const year = line.business_date.slice(0, 4)
      const curr = map.get(year) ?? { year, revenue: 0, units: 0, count: 0 }
      curr.revenue += Number(line.total_amount) || 0
      curr.units += Number(line.quantity) || 0
      curr.count += 1
      map.set(year, curr)
    }
    return Array.from(map.values()).sort((a, b) => b.year.localeCompare(a.year))
  }, [salesLines])

  const columns: Array<DataTableColumn<SaleRecord>> = [
    {
      key: 'business_date',
      header: 'Date',
      render: (line) => <span className="text-sm text-bm-muted">{line.business_date}</span>,
    },
    {
      key: 'item_name',
      header: 'Item',
      render: (line) => <span className="font-semibold text-bm-text">{line.item_name}</span>,
    },
    {
      key: 'branch',
      header: 'Branch',
      render: (line) =>
        line.branch_name ? (
          <StatusBadge tone="info">{line.branch_name}</StatusBadge>
        ) : (
          <StatusBadge tone="neutral">Unassigned</StatusBadge>
        ),
    },
    {
      key: 'source',
      header: 'Source',
      render: (line) => {
        const source = line.source ?? 'manual'
        if (source === 'order') return <StatusBadge tone="success">Order</StatusBadge>
        if (source === 'import') return <StatusBadge tone="info">CSV Import</StatusBadge>
        return <StatusBadge tone="neutral">Manual</StatusBadge>
      },
    },
    {
      key: 'quantity',
      header: 'Quantity',
      render: (line) => formatDecimal(line.quantity),
    },
    {
      key: 'unit_price',
      header: 'Unit price',
      render: (line) => formatMoney(restaurant.currency, line.unit_price),
    },
    {
      key: 'total_amount',
      header: 'Total',
      render: (line) => (
        <span className="font-semibold text-bm-text">
          {formatMoney(restaurant.currency, line.total_amount)}
        </span>
      ),
    },
    ...(canManage
      ? [
          {
            key: 'actions',
            header: 'Actions',
            render: (line: SaleRecord) =>
              line.source === 'order' || line.order_item_id ? (
                <span className="text-xs text-bm-muted">Managed by Order</span>
              ) : (
                <div className="flex items-center gap-2">
                  <SecondaryButton
                    aria-label={`Edit ${line.item_name}`}
                    className="min-h-8 px-2.5 py-1 text-xs"
                    onClick={() => openEditModal(line)}
                    type="button"
                  >
                    <Pencil aria-hidden="true" size={13} />
                    Edit
                  </SecondaryButton>
                  <SecondaryButton
                    aria-label={`Void ${line.item_name}`}
                    className="min-h-8 border-rose-200 px-2.5 py-1 text-xs text-rose-700 hover:bg-rose-50"
                    onClick={() => {
                      setVoidingSale(line)
                      setVoidReason('')
                      setVoidError(null)
                    }}
                    type="button"
                  >
                    <Trash2 aria-hidden="true" size={13} />
                    Void
                  </SecondaryButton>
                </div>
              ),
          },
        ]
      : []),
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <>
            <DateRangeSelector
              onChange={(nextPreset) => {
                setPreset(nextPreset)
                setUseCustomDates(false)
                setPage(1)
              }}
              value={preset}
            />
            <div className="w-36">
              <FormInput
                aria-label="Start date"
                label="From"
                onChange={(event) => {
                  setCustomStart(event.target.value)
                  setUseCustomDates(true)
                  setPage(1)
                }}
                type="date"
                value={current.startDate}
              />
            </div>
            <div className="w-36">
              <FormInput
                aria-label="End date"
                label="To"
                onChange={(event) => {
                  setCustomEnd(event.target.value)
                  setUseCustomDates(true)
                  setPage(1)
                }}
                type="date"
                value={current.endDate}
              />
            </div>
            <SecondaryButton disabled={loading} onClick={() => void refreshData()}>
              <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={15} />
              {loading ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
          </>
        }
        description={`Unified sales overview, transactions, and CSV/Excel import (${current.startDate} through ${current.endDate}).`}
        eyebrow={`${restaurant.name} · Sales`}
        title="Sales Management"
      />

      <Tabs
        className="border-b border-bm-border pb-3"
        label="Sales management sections"
        onChange={setActiveTab}
        options={canManage ? SALES_TABS : SALES_TABS.filter((tab) => tab.id !== 'import')}
        value={activeTab}
      />

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {!canManage && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
          Your role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can record or import sales.
        </div>
      )}

      {activeTab === 'import' && canManage ? (
        <ImportPage embedded onImported={refreshData} />
      ) : (
        <>
          {summary && (
            <StaggerContainer className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StaggerItem>
                <StatCard
                  detail="Net recorded sales total"
                  icon={<CircleDollarSign aria-hidden="true" size={18} />}
                  label="Total revenue"
                  tone="success"
                  value={formatMoney(summary.currency, summary.revenue)}
                />
              </StaggerItem>
              <StaggerItem>
                <StatCard
                  detail="Total item units across sales lines"
                  icon={<TrendingUp aria-hidden="true" size={18} />}
                  label="Units sold"
                  value={formatDecimal(summary.units_sold)}
                />
              </StaggerItem>
              <StaggerItem>
                <StatCard
                  detail="Individual line records in period"
                  label="Sales lines"
                  value={summary.sales_line_count}
                />
              </StaggerItem>
              <StaggerItem>
                <StatCard
                  detail={`Latest sales date: ${summary.latest_business_date ?? 'No sales'}`}
                  label="Avg line value"
                  value={formatMoney(summary.currency, averageLineValue)}
                />
              </StaggerItem>
            </StaggerContainer>
          )}

          {error && (
            <ErrorState message={error} onRetry={handleRetry} title="Could not load sales data" />
          )}

          {activeTab === 'overview' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs font-medium text-bm-muted">
                  View breakdown by day, month, or year ({current.startDate} to {current.endDate}).
                  {summary && salesLines.length < summary.sales_line_count
                    ? ` Showing latest ${salesLines.length} of ${summary.sales_line_count} sales lines.`
                    : ''}
                </p>
                <Tabs
                  label="Sales breakdown period"
                  onChange={setBreakdownView}
                  options={[
                    { id: 'daily', label: 'Daily' },
                    { id: 'monthly', label: 'Monthly' },
                    { id: 'yearly', label: 'Yearly' },
                  ]}
                  value={breakdownView}
                />
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                {breakdownView === 'daily' && (
                  <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card lg:col-span-2">
                    <h2 className="text-base font-semibold text-bm-text">Daily sales breakdown</h2>
                    <p className="mt-1 text-xs text-bm-muted">
                      Real recorded daily totals for {restaurant.name}.
                    </p>
                    {dailyTotals.length === 0 ? (
                      <p className="mt-4 text-sm text-bm-muted">No daily sales recorded in this period.</p>
                    ) : (
                      <ul className="mt-4 divide-y divide-slate-100 text-sm">
                        {dailyTotals.slice(0, 31).map((row) => (
                          <li className="flex items-center justify-between py-2.5" key={row.date}>
                            <span className="font-medium text-bm-text">{row.date}</span>
                            <span className="text-xs text-bm-muted">
                              {row.count} lines · {formatDecimal(String(row.units))} units
                            </span>
                            <span className="font-semibold text-bm-text">
                              {formatMoney(restaurant.currency, row.revenue.toFixed(2))}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                )}

                {breakdownView === 'monthly' && (
                  <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card lg:col-span-2">
                    <h2 className="text-base font-semibold text-bm-text">Monthly sales trends</h2>
                    <p className="mt-1 text-xs text-bm-muted">
                      Aggregated monthly revenue from PostgreSQL sales lines.
                    </p>
                    {monthlyTotals.length === 0 ? (
                      <p className="mt-4 text-sm text-bm-muted">No monthly sales recorded in this period.</p>
                    ) : (
                      <ul className="mt-4 divide-y divide-slate-100 text-sm">
                        {monthlyTotals.map((row) => (
                          <li className="flex items-center justify-between py-2.5" key={row.month}>
                            <span className="font-medium text-bm-text">{row.month}</span>
                            <span className="text-xs text-bm-muted">
                              {row.count} lines · {formatDecimal(String(row.units))} units
                            </span>
                            <span className="font-semibold text-bm-text">
                              {formatMoney(restaurant.currency, row.revenue.toFixed(2))}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                )}

                {breakdownView === 'yearly' && (
                  <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card lg:col-span-2">
                    <h2 className="text-base font-semibold text-bm-text">Yearly sales summary</h2>
                    <p className="mt-1 text-xs text-bm-muted">
                      Aggregated yearly revenue from PostgreSQL sales lines.
                    </p>
                    {yearlyTotals.length === 0 ? (
                      <p className="mt-4 text-sm text-bm-muted">No yearly sales recorded in this period.</p>
                    ) : (
                      <ul className="mt-4 divide-y divide-slate-100 text-sm">
                        {yearlyTotals.map((row) => (
                          <li className="flex items-center justify-between py-2.5" key={row.year}>
                            <span className="font-medium text-bm-text">{row.year}</span>
                            <span className="text-xs text-bm-muted">
                              {row.count} lines · {formatDecimal(String(row.units))} units
                            </span>
                            <span className="font-semibold text-bm-text">
                              {formatMoney(restaurant.currency, row.revenue.toFixed(2))}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                )}
              </div>
            </div>
          )}

      {canManage && (
        <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
          <h3 className="text-base font-semibold text-bm-text">Record a sale</h3>
          <p className="mt-1 text-xs text-bm-muted">
            Revenue is calculated deterministically by the server from quantity multiplied by unit price.
          </p>

          <form className="mt-4 space-y-4" onSubmit={handleSubmit}>
            {formError && (
              <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-bm-critical" role="alert">
                {formError}
              </p>
            )}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <FormInput
                disabled={saving}
                label="Business date *"
                onChange={(event) => setBusinessDate(event.target.value)}
                type="date"
                value={businessDate}
              />
              <FormSelect
                disabled={saving}
                label="Branch (optional)"
                onChange={(event) =>
                  setEntryBranchSelection({
                    syncKey: branchScopeKey,
                    value: event.target.value,
                  })
                }
                value={entryBranchId}
              >
                <option value="">Restaurant-wide / unassigned</option>
                {activeBranches.map((branch) => (
                  <option key={branch.id} value={branch.id}>
                    {branch.name}
                  </option>
                ))}
              </FormSelect>
              <FormInput
                disabled={saving}
                label="Menu item *"
                maxLength={160}
                onChange={(event) => setItemName(event.target.value)}
                placeholder="Espresso"
                value={itemName}
              />
              <FormInput
                disabled={saving}
                label="Quantity *"
                onChange={(event) => setQuantity(event.target.value)}
                placeholder="1"
                value={quantity}
              />
              <FormInput
                disabled={saving}
                label={`Unit price (${restaurant.currency}) *`}
                onChange={(event) => setUnitPrice(event.target.value)}
                placeholder="4.50"
                value={unitPrice}
              />
            </div>
            <div className="flex justify-end">
              <PrimaryButton disabled={saving} type="submit">
                <Plus aria-hidden="true" size={16} />
                {saving ? 'Saving...' : 'Save sale'}
              </PrimaryButton>
            </div>
          </form>
        </section>
      )}

      <section className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="w-full sm:max-w-xs">
            <SearchBar
              label="Search sales lines"
              onChange={(value) => {
                setSearchQuery(value)
                setPage(1)
              }}
              placeholder="Search item or branch..."
              value={searchQuery}
            />
          </div>
          <FilterDropdown
            label="Branch filter"
            onChange={(value) => {
              setBranchFilterSelection({ syncKey: branchScopeKey, value })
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
        </div>

        {loading && salesLines.length === 0 ? (
          <TableSkeleton columns={6} label="Loading sales history..." rows={5} />
        ) : error ? null : salesLines.length === 0 ? (
          <EmptyState
            action={
              <Link
                className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-bm-blue-800"
                to="/data"
              >
                Import sales
              </Link>
            }
            description="No sales lines have been recorded for the selected date range and branch filter. Import historical sales or enter a sale above."
            icon={CircleDollarSign}
            title="No recorded sales"
          />
        ) : filteredLines.length === 0 ? (
          <EmptyState
            action={
              <SecondaryButton onClick={() => setSearchQuery('')}>Clear search</SecondaryButton>
            }
            description="No sales lines match your search."
            title="No matching sales lines"
          />
        ) : (
          <>
            <DataTable
              columns={columns}
              getRowKey={(line) => line.id}
              rows={pagedLines}
            />
            <Pagination
              onPageChange={setPage}
              page={currentPage}
              pageSize={PAGE_SIZE}
              totalItems={filteredLines.length}
            />
          </>
        )}
      </section>

      <Modal
        description="Update quantity, price, date, or branch for this sales line."
        onClose={() => setEditingSale(null)}
        open={editingSale !== null}
        title="Edit sale line"
      >
        <form className="space-y-4" onSubmit={handleSaveEdit}>
          {editError && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700" role="alert">
              {editError}
            </div>
          )}
          <FormInput
            label="Business date"
            onChange={(e) => setEditDate(e.target.value)}
            required
            type="date"
            value={editDate}
          />
          <FormSelect
            label="Branch"
            onChange={(e) => setEditBranchId(e.target.value)}
            value={editBranchId}
          >
            <option value="">Unassigned</option>
            {activeBranches.map((branch) => (
              <option key={branch.id} value={branch.id}>
                {branch.name}
              </option>
            ))}
          </FormSelect>
          <FormInput
            label="Item name"
            onChange={(e) => setEditItemName(e.target.value)}
            required
            value={editItemName}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <FormInput
              label="Quantity"
              min="0.0001"
              onChange={(e) => setEditQuantity(e.target.value)}
              required
              step="any"
              type="number"
              value={editQuantity}
            />
            <FormInput
              label={`Unit price (${restaurant.currency})`}
              min="0"
              onChange={(e) => setEditUnitPrice(e.target.value)}
              required
              step="any"
              type="number"
              value={editUnitPrice}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <SecondaryButton onClick={() => setEditingSale(null)} type="button">
              Cancel
            </SecondaryButton>
            <PrimaryButton disabled={editSaving} type="submit">
              {editSaving ? 'Saving...' : 'Save changes'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <Modal
        description="Voiding preserves this record in the audit trail while removing it from active sales totals."
        onClose={() => setVoidingSale(null)}
        open={voidingSale !== null}
        title="Confirm void sale"
      >
        <form className="space-y-4" onSubmit={handleConfirmVoid}>
          {voidError && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700" role="alert">
              {voidError}
            </div>
          )}
          <p className="text-sm text-bm-muted">
            Are you sure you want to void{' '}
            <span className="font-semibold text-bm-text">{voidingSale?.item_name}</span> (
            {voidingSale ? formatMoney(restaurant.currency, voidingSale.total_amount) : ''})?
          </p>
          <FormInput
            label="Void reason (optional)"
            onChange={(e) => setVoidReason(e.target.value)}
            placeholder="Duplicate entry, pricing correction, etc."
            value={voidReason}
          />
          <div className="flex justify-end gap-2 pt-2">
            <SecondaryButton onClick={() => setVoidingSale(null)} type="button">
              Cancel
            </SecondaryButton>
            <PrimaryButton disabled={voidBusy} type="submit">
              {voidBusy ? 'Voiding...' : 'Confirm void'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>
        </>
      )}
    </div>
  )
}

export default SalesPage
