import {
  BarChart3,
  CircleDollarSign,
  RefreshCw,
  ShoppingBag,
  TrendingUp,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { getApiErrorMessage } from '../../api/client'
import { getSalesAnalytics } from '../../api/salesApi'
import type { AnalyticsGranularity, SalesAnalytics } from '../../api/types'
import {
  EmptyState,
  ErrorState,
  FilterDropdown,
  FormInput,
  PageHeader,
  SecondaryButton,
  StatCard,
  StatusBadge,
  type DateRangePreset,
  DateRangeSelector,
} from '../../components/ui'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { ChartSkeleton, KpiCardSkeleton } from '../../components/Skeletons'
import { formatDecimal, formatMoney, formatPercent } from '../menu/menuEngineering'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'
import { AiBusinessReportSection } from './AiBusinessReportSection'
import { IngredientPlanningSection } from './IngredientPlanningSection'
import MenuProfitabilityPage from '../menu/MenuProfitabilityPage'
import DemandForecastPage from '../demand/DemandForecastPage'
import ReportsPage from '../reports/ReportsPage'

export type AnalyticsTab =
  | 'overview'
  | 'profitability'
  | 'forecasting'
  | 'ingredients'
  | 'reports'

const ANALYTICS_TABS: Array<{ id: AnalyticsTab; label: string }> = [
  { id: 'overview', label: 'Business Overview' },
  { id: 'profitability', label: 'Menu Profitability' },
  { id: 'forecasting', label: 'Demand Forecasting' },
  { id: 'ingredients', label: 'Ingredient Planning' },
  { id: 'reports', label: 'Reports' },
]

function formatDeltaLabel(pct: string | null, previousRangeLabel: string) {
  if (pct === null) return `No prior sales in ${previousRangeLabel}`
  const numeric = Number(pct)
  const sign = numeric > 0 ? '+' : ''
  return `${sign}${numeric.toFixed(1)}% vs ${previousRangeLabel}`
}

function sourceLabel(source: 'order' | 'import' | 'manual') {
  if (source === 'order') return 'Completed Orders'
  if (source === 'import') return 'CSV Imports'
  return 'Manual Entries'
}

function AnalyticsPage({ initialTab = 'overview' }: { initialTab?: AnalyticsTab } = {}) {
  const { restaurant, branches, selectedBranchId, dateRangePreset } = useWorkspace()
  const [activeTab, setActiveTab] = useState<AnalyticsTab>(initialTab)

  const [preset, setPreset] = useState<DateRangePreset>(dateRangePreset)
  const [useCustomDates, setUseCustomDates] = useState(false)
  const presetRange = useMemo(() => dashboardDateRanges(preset).current, [preset])
  const [customStart, setCustomStart] = useState(presetRange.startDate)
  const [customEnd, setCustomEnd] = useState(presetRange.endDate)

  const startDate = useCustomDates ? customStart : presetRange.startDate
  const endDate = useCustomDates ? customEnd : presetRange.endDate

  const [granularity, setGranularity] = useState<AnalyticsGranularity>('daily')
  const [branchSelection, setBranchSelection] = useState<{ syncKey: string; value: string }>({
    syncKey: selectedBranchId,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchSelection.syncKey === selectedBranchId
      ? branchSelection.value
      : selectedBranchId || 'all'
  const activeBranchParam = branchFilter !== 'all' ? branchFilter : undefined

  const [analytics, setAnalytics] = useState<SalesAnalytics | null>(null)
  const [loading, setLoading] = useState(initialTab === 'overview')
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await getSalesAnalytics(restaurant.id, startDate, endDate, {
        branch_id: activeBranchParam,
        granularity,
      })
      setAnalytics(result)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, startDate, endDate, activeBranchParam, granularity])

  useEffect(() => {
    if (activeTab !== 'overview') {
      return
    }
    let active = true
    getSalesAnalytics(restaurant.id, startDate, endDate, {
      branch_id: activeBranchParam,
      granularity,
    })
      .then((result) => {
        if (active) {
          setAnalytics(result)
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
  }, [activeTab, restaurant.id, startDate, endDate, activeBranchParam, granularity, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  const trendData = useMemo(
    () =>
      (analytics?.time_series ?? []).map((point) => ({
        label: point.label,
        revenue: Number(point.revenue),
        units: Number(point.units_sold),
      })),
    [analytics],
  )

  const branchChartData = useMemo(
    () =>
      (analytics?.branch_comparison ?? []).map((entry) => ({
        name: entry.branch_name,
        revenue: Number(entry.revenue),
      })),
    [analytics],
  )

  const categoryChartData = useMemo(
    () =>
      (analytics?.category_breakdown ?? []).slice(0, 6).map((entry) => ({
        name: entry.category_name,
        revenue: Number(entry.revenue),
      })),
    [analytics],
  )

  const prevWindowLabel = analytics
    ? `${analytics.comparison.previous_start_date}..${analytics.comparison.previous_end_date}`
    : 'prior period'

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <SecondaryButton disabled={loading} onClick={() => void refreshData()}>
            <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={15} />
            {loading ? 'Refreshing...' : 'Refresh'}
          </SecondaryButton>
        }
        description={`Unified business overview, menu profitability, demand forecasting, ingredient planning, and reports (${startDate} through ${endDate}).`}
        eyebrow={`${restaurant.name} · Business intelligence`}
        title="Sales analytics"
      />

      <div
        aria-label="Analytics sections"
        className="flex flex-wrap gap-2 border-b border-bm-border pb-3"
        role="tablist"
      >
        {ANALYTICS_TABS.map((tab) => (
          <button
            aria-selected={activeTab === tab.id}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition ${
              activeTab === tab.id
                ? 'bg-bm-navy-900 text-white shadow-sm'
                : 'border border-bm-border bg-white text-bm-muted hover:text-bm-text'
            }`}
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            role="tab"
            type="button"
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'profitability' && <MenuProfitabilityPage embedded />}
      {activeTab === 'forecasting' && <DemandForecastPage />}
      {activeTab === 'ingredients' && <IngredientPlanningSection />}
      {activeTab === 'reports' && <ReportsPage embedded />}

      {activeTab === 'overview' && (
        <>

      <section className="rounded-2xl border border-bm-border bg-white p-4 shadow-bm-card sm:p-5">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <p className="mb-1 text-xs font-medium text-bm-muted">Quick range</p>
            <DateRangeSelector
              onChange={(nextPreset) => {
                setPreset(nextPreset)
                setUseCustomDates(false)
              }}
              value={preset}
            />
          </div>
          <div className="w-40">
            <FormInput
              label="Start date"
              onChange={(event) => {
                setCustomStart(event.target.value)
                setUseCustomDates(true)
              }}
              type="date"
              value={startDate}
            />
          </div>
          <div className="w-40">
            <FormInput
              label="End date"
              onChange={(event) => {
                setCustomEnd(event.target.value)
                setUseCustomDates(true)
              }}
              type="date"
              value={endDate}
            />
          </div>
          <FilterDropdown
            label="Granularity"
            onChange={(value) => setGranularity(value as AnalyticsGranularity)}
            options={[
              { value: 'daily', label: 'Daily' },
              { value: 'weekly', label: 'Weekly' },
              { value: 'monthly', label: 'Monthly' },
            ]}
            value={granularity}
          />
          <FilterDropdown
            label="Branch"
            onChange={(value) => setBranchSelection({ syncKey: selectedBranchId, value })}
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
      </section>

      {loading && !analytics ? (
        <div aria-label="Calculating sales analytics..." className="space-y-6" role="status">
          <span className="sr-only">Calculating sales analytics...</span>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
          </div>
          <div className="grid gap-6 xl:grid-cols-2">
            <ChartSkeleton heightClass="h-64" />
            <ChartSkeleton heightClass="h-48" />
          </div>
        </div>
      ) : error ? (
        <ErrorState message={error} onRetry={handleRetry} title="Could not load sales analytics" />
      ) : !analytics ? null : (
        <>
          <StaggerContainer className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StaggerItem>
              <StatCard
                detail={formatDeltaLabel(analytics.comparison.revenue_change_pct, prevWindowLabel)}
                icon={<CircleDollarSign aria-hidden="true" size={18} />}
                label="Total revenue"
                tone="success"
                value={formatMoney(analytics.currency, analytics.total_revenue)}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                detail={formatDeltaLabel(analytics.comparison.units_change_pct, prevWindowLabel)}
                icon={<TrendingUp aria-hidden="true" size={18} />}
                label="Units sold"
                value={formatDecimal(analytics.total_units_sold)}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                detail={formatDeltaLabel(analytics.comparison.orders_change_pct, prevWindowLabel)}
                icon={<ShoppingBag aria-hidden="true" size={18} />}
                label="Completed orders"
                value={analytics.completed_orders.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                detail={`Across ${analytics.total_sales_line_count} recorded sales lines`}
                icon={<BarChart3 aria-hidden="true" size={18} />}
                label="Average order value"
                value={
                  analytics.average_order_value !== null
                    ? formatMoney(analytics.currency, analytics.average_order_value)
                    : 'Unavailable'
                }
              />
            </StaggerItem>
          </StaggerContainer>

          <div className="grid gap-6 xl:grid-cols-2">
            <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-bm-text">Revenue trend</h2>
                  <p className="text-xs text-bm-muted">
                    Aggregated across all recorded sales lines ({granularity}).
                  </p>
                </div>
                <StatusBadge tone="info">{analytics.time_series.length} periods</StatusBadge>
              </div>
              {analytics.total_sales_line_count === 0 ? (
                <EmptyState
                  action={
                    <Link
                      className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-bm-blue-800"
                      to="/data"
                    >
                      Import sales data
                    </Link>
                  }
                  description="Sales analytics charts require recorded sales lines or completed orders in the selected date range."
                  icon={BarChart3}
                  secondaryAction={
                    <Link
                      className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-bm-border bg-white px-4 py-2 text-sm font-semibold text-bm-text transition hover:bg-slate-50"
                      to="/orders"
                    >
                      View orders
                    </Link>
                  }
                  title="No sales recorded in selected range"
                />
              ) : (
                <div aria-label="Sales revenue trend chart" className="h-64 w-full" role="img">
                  <ResponsiveContainer height="100%" width="100%">
                    <LineChart data={trendData} margin={{ top: 10, right: 12, bottom: 4, left: 8 }}>
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} />
                      <YAxis tick={{ fill: '#64748b', fontSize: 11 }} width={56} />
                      <Tooltip
                        formatter={(value) => [
                          formatMoney(analytics.currency, String(value ?? 0)),
                          'Revenue',
                        ]}
                      />
                      <Line
                        animationDuration={450}
                        dataKey="revenue"
                        dot={{ r: 3, fill: '#2563eb' }}
                        stroke="#2563eb"
                        strokeWidth={2.5}
                        type="monotone"
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-bm-text">Branch performance</h2>
                  <p className="text-xs text-bm-muted">
                    Revenue comparison across active/inactive branches and historical unassigned lines.
                  </p>
                </div>
              </div>
              {branchChartData.length === 0 ? (
                <EmptyState
                  description="Add branches to compare branch-level sales performance."
                  title="No branches found"
                />
              ) : (
                <>
                  <div aria-label="Branch revenue comparison chart" className="h-48 w-full" role="img">
                    <ResponsiveContainer height="100%" width="100%">
                      <BarChart
                        data={branchChartData}
                        layout="vertical"
                        margin={{ top: 4, right: 16, bottom: 4, left: 8 }}
                      >
                        <CartesianGrid horizontal={false} stroke="#e8edf4" strokeDasharray="3 3" />
                        <XAxis tick={{ fill: '#64748b', fontSize: 11 }} type="number" />
                        <YAxis
                          dataKey="name"
                          tick={{ fill: '#475569', fontSize: 11 }}
                          type="category"
                          width={120}
                        />
                        <Tooltip
                          formatter={(value) => [
                            formatMoney(analytics.currency, String(value ?? 0)),
                            'Revenue',
                          ]}
                        />
                        <Bar dataKey="revenue" fill="#2563eb" radius={[0, 5, 5, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="mt-4 overflow-x-auto rounded-lg border border-bm-border">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-bm-border bg-slate-50 uppercase text-bm-muted">
                        <tr>
                          <th className="px-3 py-2 font-semibold">Branch</th>
                          <th className="px-3 py-2 font-semibold">Revenue</th>
                          <th className="px-3 py-2 font-semibold">Share</th>
                          <th className="px-3 py-2 font-semibold">Orders</th>
                          <th className="px-3 py-2 font-semibold">AOV</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-bm-border">
                        {analytics.branch_comparison.map((row) => (
                          <tr key={row.branch_id ?? 'unassigned'}>
                            <td className="px-3 py-2 font-medium text-bm-text">
                              {row.branch_name}
                            </td>
                            <td className="px-3 py-2 font-semibold text-bm-text">
                              {formatMoney(analytics.currency, row.revenue)}
                            </td>
                            <td className="px-3 py-2 text-bm-muted">
                              {formatPercent(row.revenue_share_pct)}
                            </td>
                            <td className="px-3 py-2 text-bm-muted">{row.completed_orders}</td>
                            <td className="px-3 py-2 text-bm-muted">
                              {row.average_order_value !== null
                                ? formatMoney(analytics.currency, row.average_order_value)
                                : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </section>

            <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
              <h2 className="text-base font-semibold text-bm-text">Sales by source</h2>
              <p className="mt-1 text-xs text-bm-muted">
                Reconciles completed order lines, CSV imports, and manual entries.
              </p>
              <div className="mt-4 space-y-3">
                {analytics.source_breakdown.map((entry) => (
                  <div
                    className="flex items-center justify-between rounded-xl border border-bm-border px-4 py-3"
                    key={entry.source}
                  >
                    <div>
                      <p className="text-sm font-semibold text-bm-text">
                        {sourceLabel(entry.source)}
                      </p>
                      <p className="text-xs text-bm-muted">
                        {entry.sales_line_count} lines · {formatDecimal(entry.units_sold)} units
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-semibold text-bm-text">
                        {formatMoney(analytics.currency, entry.revenue)}
                      </p>
                      <p className="text-xs text-bm-muted">
                        {formatPercent(entry.revenue_share_pct)} share
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
              <h2 className="text-base font-semibold text-bm-text">Category performance</h2>
              <p className="mt-1 text-xs text-bm-muted">
                Items matched to configured menu categories plus unlinked imported/manual lines.
              </p>
              {categoryChartData.length === 0 ? (
                <div className="mt-4">
                  <EmptyState
                    description="Record sales to inspect category revenue distribution."
                    title="No category sales in period"
                  />
                </div>
              ) : (
                <div className="mt-4 space-y-4">
                  <div aria-label="Category revenue chart" className="h-44 w-full" role="img">
                    <ResponsiveContainer height="100%" width="100%">
                      <BarChart
                        data={categoryChartData}
                        margin={{ top: 4, right: 12, bottom: 4, left: 8 }}
                      >
                        <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="name" tick={{ fill: '#64748b', fontSize: 11 }} />
                        <YAxis tick={{ fill: '#64748b', fontSize: 11 }} width={52} />
                        <Tooltip
                          formatter={(value) => [
                            formatMoney(analytics.currency, String(value ?? 0)),
                            'Revenue',
                          ]}
                        />
                        <Bar dataKey="revenue" fill="#0f766e" radius={[5, 5, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <ul className="divide-y divide-bm-border text-sm">
                    {analytics.category_breakdown.map((cat) => (
                      <li
                        className="flex items-center justify-between py-2"
                        key={cat.category_id ?? cat.category_name}
                      >
                        <span className="font-medium text-bm-text">{cat.category_name}</span>
                        <span className="text-bm-muted">
                          {formatMoney(analytics.currency, cat.revenue)} (
                          {formatPercent(cat.revenue_share_pct)})
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
              <h2 className="text-base font-semibold text-bm-text">Top-selling items</h2>
              <p className="mt-1 text-xs text-bm-muted">
                Ranked highest by units sold across all recorded sales.
              </p>
              {analytics.top_items.length === 0 ? (
                <p className="mt-4 text-sm text-bm-muted">No item sales in this period.</p>
              ) : (
                <div className="mt-4 overflow-x-auto rounded-lg border border-bm-border">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase text-bm-muted">
                      <tr>
                        <th className="px-3 py-2 font-semibold">Item</th>
                        <th className="px-3 py-2 font-semibold">Category</th>
                        <th className="px-3 py-2 font-semibold">Units</th>
                        <th className="px-3 py-2 font-semibold">Revenue</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-bm-border">
                      {analytics.top_items.map((item) => (
                        <tr key={item.item_name}>
                          <td className="px-3 py-2 font-medium text-bm-text">{item.item_name}</td>
                          <td className="px-3 py-2 text-xs text-bm-muted">
                            {item.category_name ?? 'Unlinked'}
                          </td>
                          <td className="px-3 py-2 text-bm-text">
                            {formatDecimal(item.units_sold)}
                          </td>
                          <td className="px-3 py-2 font-semibold text-bm-text">
                            {formatMoney(analytics.currency, item.revenue)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
              <h2 className="text-base font-semibold text-bm-text">Low-selling items</h2>
              <p className="mt-1 text-xs text-bm-muted">
                Includes zero-volume configured menu items to highlight slow movers.
              </p>
              {analytics.low_items.length === 0 ? (
                <p className="mt-4 text-sm text-bm-muted">No menu or sales items available.</p>
              ) : (
                <div className="mt-4 overflow-x-auto rounded-lg border border-bm-border">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase text-bm-muted">
                      <tr>
                        <th className="px-3 py-2 font-semibold">Item</th>
                        <th className="px-3 py-2 font-semibold">Category</th>
                        <th className="px-3 py-2 font-semibold">Units</th>
                        <th className="px-3 py-2 font-semibold">Revenue</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-bm-border">
                      {analytics.low_items.map((item) => (
                        <tr key={`low-${item.item_name}`}>
                          <td className="px-3 py-2 font-medium text-bm-text">{item.item_name}</td>
                          <td className="px-3 py-2 text-xs text-bm-muted">
                            {item.category_name ?? 'Unlinked'}
                          </td>
                          <td className="px-3 py-2 text-bm-text">
                            {formatDecimal(item.units_sold)}
                          </td>
                          <td className="px-3 py-2 font-semibold text-bm-text">
                            {formatMoney(analytics.currency, item.revenue)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </>
      )}

      <AiBusinessReportSection
        branchId={activeBranchParam}
        endDate={endDate}
        granularity={granularity}
        restaurantId={restaurant.id}
        startDate={startDate}
      />
        </>
      )}
    </div>
  )
}

export default AnalyticsPage
