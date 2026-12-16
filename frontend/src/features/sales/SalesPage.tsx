import { CircleDollarSign, Plus, RefreshCw, TrendingUp } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { createSale, getSales, getSalesSummary } from '../../api/salesApi'
import type { SaleRecord, SalesSummary } from '../../api/types'
import {
  DataTable,
  DateRangeSelector,
  EmptyState,
  ErrorState,
  FilterDropdown,
  FormInput,
  FormSelect,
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

const PAGE_SIZE = 10

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

function SalesPage() {
  const { restaurant, branches, selectedBranchId } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [preset, setPreset] = useState<DateRangePreset>('30d')
  const { current } = useMemo(() => dashboardDateRanges(preset), [preset])

  const [branchFilterSelection, setBranchFilterSelection] = useState<{
    syncKey: string
    value: string
  }>({
    syncKey: selectedBranchId,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchFilterSelection.syncKey === selectedBranchId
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
    syncKey: selectedBranchId,
    value: defaultEntryBranchId,
  })
  const entryBranchId =
    entryBranchSelection.syncKey === selectedBranchId
      ? entryBranchSelection.value
      : defaultEntryBranchId

  const [itemName, setItemName] = useState('')
  const [quantity, setQuantity] = useState('1')
  const [unitPrice, setUnitPrice] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [toast, setToast] = useState<string | null>(null)

  const activeBranchParam = branchFilter !== 'all' ? branchFilter : undefined

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [records, summaryData] = await Promise.all([
        getSales(restaurant.id, {
          start_date: current.startDate,
          end_date: current.endDate,
          branch_id: activeBranchParam,
          limit: 500,
        }),
        getSalesSummary(
          restaurant.id,
          current.startDate,
          current.endDate,
          activeBranchParam,
        ),
      ])
      setSalesLines(records)
      setSummary(summaryData)
      setError(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, current.startDate, current.endDate, activeBranchParam])

  useEffect(() => {
    let active = true
    Promise.all([
      getSales(restaurant.id, {
        start_date: current.startDate,
        end_date: current.endDate,
        branch_id: activeBranchParam,
        limit: 500,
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
          setSalesLines(records)
          setSummary(summaryData)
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
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <>
            <Link
              className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-bm-border bg-white px-4 py-2 text-sm font-semibold text-bm-text shadow-sm transition hover:bg-bm-canvas"
              to="/data"
            >
              CSV Sales Import
            </Link>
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
          </>
        }
        description={`Branch-aware sales lines and revenue totals (${current.startDate} through ${current.endDate}). Completed branch orders also post sales lines automatically.`}
        eyebrow={`${restaurant.name} · Sales ledger`}
        title="Sales"
      />

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {!canManage && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
          Your role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can record or import sales.
        </div>
      )}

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
              detail="Most recent business date with sales"
              label="Latest sales date"
              value={summary.latest_business_date ?? 'No sales'}
            />
          </StaggerItem>
        </StaggerContainer>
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
                    syncKey: selectedBranchId,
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
              setBranchFilterSelection({ syncKey: selectedBranchId, value })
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
        ) : error ? (
          <ErrorState message={error} onRetry={handleRetry} title="Could not load sales lines" />
        ) : salesLines.length === 0 ? (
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
    </div>
  )
}

export default SalesPage
