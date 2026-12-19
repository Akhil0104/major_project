import { Download } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'
import {
  getBiDashboard,
  type BiDashboardResponse,
  type BiGranularity,
} from '../../../api/biAnalyticsApi'
import { getApiErrorMessage } from '../../../api/client'
import { ChartSkeleton } from '../../../components/Skeletons'
import { EmptyState, ErrorState, SecondaryButton, StatCard, StatusBadge } from '../../../components/ui'
import type { DateRangePreset } from '../../../components/ui/filters'
import { dashboardDateRanges } from '../../shared/dateRange'

type DatePreset = DateRangePreset | 'custom'

const PALETTE = ['#2563eb', '#0d9488', '#d97706', '#7c3aed', '#e11d48', '#475569']
const QUADRANT_COLORS: Record<string, string> = {
  Star: '#16a34a',
  Plowhorse: '#2563eb',
  Puzzle: '#d97706',
  Dog: '#dc2626',
}

function isoDaysAgo(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() - days)
  return d.toISOString().slice(0, 10)
}

function formatMoney(currency: string, raw: string | number | null): string {
  if (raw === null || raw === undefined) return 'Unavailable'
  return `${currency} ${Number(raw).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

function ChartCard({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle?: string
  children: ReactNode
}) {
  return (
    <section className="min-w-0 rounded-2xl border border-bm-border bg-bm-surface p-5 shadow-bm-card">
      <div className="mb-3">
        <h4 className="text-sm font-semibold text-bm-text">{title}</h4>
        {subtitle && <p className="mt-0.5 text-xs text-bm-muted">{subtitle}</p>}
      </div>
      {children}
    </section>
  )
}

export default function BiDashboardSection({
  restaurantId,
  initialBranchId,
  dateRangePreset,
  onDateRangePresetChange,
}: {
  restaurantId: string
  initialBranchId?: string | null
  dateRangePreset?: DateRangePreset
  onDateRangePresetChange?: (next: DateRangePreset) => void
}) {
  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const [isCustomRange, setIsCustomRange] = useState(false)
  const activePreset: DateRangePreset = onDateRangePresetChange && dateRangePreset ? dateRangePreset : localPreset
  const preset: DatePreset = isCustomRange ? 'custom' : activePreset
  const presetRange = dashboardDateRanges(activePreset).current
  const [customStartDate, setCustomStartDate] = useState(() => isoDaysAgo(29))
  const [customEndDate, setCustomEndDate] = useState(() => isoDaysAgo(0))
  const startDate = isCustomRange ? customStartDate : presetRange.startDate
  const endDate = isCustomRange ? customEndDate : presetRange.endDate
  const [granularity, setGranularity] = useState<BiGranularity>('daily')
  const [scopeSelection, setScopeSelection] = useState<{
    scopeKey: string
    branchId: string
    categoryId: string
    itemName: string
  }>({
    scopeKey: `${restaurantId}:${initialBranchId ?? ''}`,
    branchId: initialBranchId ?? '',
    categoryId: '',
    itemName: '',
  })

  const currentScopeKey = `${restaurantId}:${initialBranchId ?? ''}`
  const branchId =
    scopeSelection.scopeKey === currentScopeKey
      ? scopeSelection.branchId
      : (initialBranchId ?? '')
  const categoryId = scopeSelection.scopeKey === currentScopeKey ? scopeSelection.categoryId : ''
  const itemName = scopeSelection.scopeKey === currentScopeKey ? scopeSelection.itemName : ''

  const [data, setData] = useState<BiDashboardResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  function handlePresetChange(next: DatePreset) {
    if (next === 'custom') {
      setCustomStartDate(presetRange.startDate)
      setCustomEndDate(presetRange.endDate)
      setIsCustomRange(true)
      return
    }
    setIsCustomRange(false)
    if (onDateRangePresetChange) {
      onDateRangePresetChange(next)
    } else {
      setLocalPreset(next)
    }
  }

  useEffect(() => {
    let active = true
    Promise.resolve()
      .then(() => {
        if (!active) return
        setLoading(true)
        setError(null)
        setData((prev) => (prev && prev.restaurant_id === restaurantId ? prev : null))
        return getBiDashboard(restaurantId, {
          start_date: startDate,
          end_date: endDate,
          granularity,
          branch_id: branchId || undefined,
          category_id: categoryId || undefined,
          item_name: itemName || undefined,
        })
      })
      .then((res) => {
        if (active && res) setData(res)
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurantId, startDate, endDate, granularity, branchId, categoryId, itemName])

  function exportCsv() {
    if (!data) return
    const rows = [
      ['Metric', 'Value'],
      ['Total Revenue', `${data.kpis.currency} ${data.kpis.total_revenue}`],
      ['Total Orders', String(data.kpis.total_orders)],
      ['Average Order Value', data.kpis.average_order_value ?? 'Unavailable'],
      ['Units Sold', data.kpis.units_sold],
      ['Gross Profit', data.kpis.gross_profit ?? 'Unavailable'],
      ['Inventory Value', data.kpis.inventory_value ?? 'Unavailable'],
      ['Waste Percentage', data.kpis.waste_percentage ?? 'Unavailable'],
      ['Forecasted Revenue', data.kpis.forecasted_revenue ?? 'Unavailable'],
    ]
    const csv = rows.map((r) => r.map((c) => `"${c.replace(/"/g, '""')}"`).join(',')).join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `bizmind_bi_${startDate}_${endDate}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <section aria-label="Business Intelligence Analytics" className="space-y-6">
      <div className="rounded-2xl border border-bm-border bg-bm-surface p-5 shadow-bm-card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-bm-text">
              Enterprise BI &amp; Forecasting Suite
            </h3>
            <p className="text-xs text-bm-muted">
              Live PostgreSQL aggregations &amp; ML predictions ({startDate} to {endDate})
            </p>
          </div>
          <SecondaryButton disabled={!data} onClick={exportCsv} type="button">
            <Download className="h-4 w-4" /> Export KPI CSV
          </SecondaryButton>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <label className="text-xs font-medium text-bm-muted">
            Date Preset
            <select
              aria-label="Date preset"
              className="mt-1 w-full rounded-xl border border-bm-border bg-bm-surface px-3 py-2 text-sm text-bm-text"
              onChange={(e) => handlePresetChange(e.target.value as DatePreset)}
              value={preset}
            >
              <option value="today">Today</option>
              <option value="7d">Last 7 days</option>
              <option value="month">This month</option>
              <option value="30d">Last 30 days</option>
              <option value="90d">Last 90 days</option>
              <option value="year">This year</option>
              <option value="365d">Last 12 months</option>
              <option value="custom">Custom range</option>
            </select>
          </label>

          {preset === 'custom' && (
            <>
              <label className="text-xs font-medium text-bm-muted">
                Start Date
                <input
                  aria-label="Start date"
                  className="mt-1 w-full rounded-xl border border-bm-border px-3 py-2 text-sm text-bm-text"
                  onChange={(e) => setCustomStartDate(e.target.value)}
                  type="date"
                  value={customStartDate}
                />
              </label>
              <label className="text-xs font-medium text-bm-muted">
                End Date
                <input
                  aria-label="End date"
                  className="mt-1 w-full rounded-xl border border-bm-border px-3 py-2 text-sm text-bm-text"
                  onChange={(e) => setCustomEndDate(e.target.value)}
                  type="date"
                  value={customEndDate}
                />
              </label>
            </>
          )}

          <label className="text-xs font-medium text-bm-muted">
            Granularity
            <select
              aria-label="Granularity"
              className="mt-1 w-full rounded-xl border border-bm-border bg-bm-surface px-3 py-2 text-sm text-bm-text"
              onChange={(e) => setGranularity(e.target.value as BiGranularity)}
              value={granularity}
            >
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
              <option value="yearly">Yearly</option>
            </select>
          </label>

          <label className="text-xs font-medium text-bm-muted">
            Branch
            <select
              aria-label="BI Branch filter"
              className="mt-1 w-full rounded-xl border border-bm-border bg-bm-surface px-3 py-2 text-sm text-bm-text"
              onChange={(e) =>
                setScopeSelection({
                  scopeKey: currentScopeKey,
                  branchId: e.target.value,
                  categoryId,
                  itemName,
                })
              }
              value={branchId}
            >
              <option value="">All branches</option>
              {data?.filter_options.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.label}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-medium text-bm-muted">
            Menu Category
            <select
              aria-label="Menu category filter"
              className="mt-1 w-full rounded-xl border border-bm-border bg-bm-surface px-3 py-2 text-sm text-bm-text"
              onChange={(e) =>
                setScopeSelection({
                  scopeKey: currentScopeKey,
                  branchId,
                  categoryId: e.target.value,
                  itemName,
                })
              }
              value={categoryId}
            >
              <option value="">All categories</option>
              {data?.filter_options.categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-medium text-bm-muted">
            Product
            <select
              aria-label="Product filter"
              className="mt-1 w-full rounded-xl border border-bm-border bg-bm-surface px-3 py-2 text-sm text-bm-text"
              onChange={(e) =>
                setScopeSelection({
                  scopeKey: currentScopeKey,
                  branchId,
                  categoryId,
                  itemName: e.target.value,
                })
              }
              value={itemName}
            >
              <option value="">All products</option>
              {data?.filter_options.products.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {loading && (
        <div className="grid gap-5 lg:grid-cols-2">
          <ChartSkeleton />
          <ChartSkeleton />
        </div>
      )}

      {!loading && error && <ErrorState message={error} title="BI Analytics unavailable" />}

      {!loading && data && data.restaurant_id === restaurantId && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              detail="Selected period"
              label="BI Total Revenue"
              value={formatMoney(data.kpis.currency, data.kpis.total_revenue)}
            />
            <StatCard
              detail="Completed orders"
              label="BI Total Orders"
              value={String(data.kpis.total_orders)}
            />
            <StatCard
              detail="Revenue / completed orders"
              label="Average Order Value"
              value={formatMoney(data.kpis.currency, data.kpis.average_order_value)}
            />
            <StatCard
              detail="Units sold in range"
              label="Units Sold"
              value={Number(data.kpis.units_sold).toLocaleString()}
            />
            <StatCard
              detail={
                data.kpis.gross_profit_margin !== null && data.kpis.gross_profit_margin !== undefined
                  ? `COGS: ${formatMoney(data.kpis.currency, data.kpis.cogs ?? '0')} · Margin: ${data.kpis.gross_profit_margin}%`
                  : 'Requires recipe cost data'
              }
              label="Gross Profit"
              value={formatMoney(data.kpis.currency, data.kpis.gross_profit)}
            />
            <StatCard
              detail={
                data.kpis.food_cost_status === 'healthy'
                  ? 'Healthy (< 28%)'
                  : data.kpis.food_cost_status === 'warning'
                    ? 'Monitor (28–35%)'
                    : data.kpis.food_cost_status === 'high'
                      ? 'High (> 35%)'
                      : 'COGS / Food Revenue'
              }
              label="Food Cost %"
              value={
                data.kpis.food_cost_percentage !== null &&
                data.kpis.food_cost_percentage !== undefined
                  ? `${data.kpis.food_cost_percentage}%`
                  : 'Unavailable'
              }
            />
            <StatCard
              detail="Current branch stock value"
              label="Inventory Value"
              value={formatMoney(data.kpis.currency, data.kpis.inventory_value)}
            />
            <StatCard
              detail="Waste cost / revenue"
              label="Waste Percentage"
              value={data.kpis.waste_percentage !== null ? `${data.kpis.waste_percentage}%` : 'Unavailable'}
            />
            <StatCard
              detail="Active ML sales forecast"
              label="Forecasted Revenue"
              value={formatMoney(data.kpis.currency, data.kpis.forecasted_revenue)}
            />
            <StatCard
              detail="Operational expenses in range"
              label="Total Expenses"
              value={formatMoney(data.kpis.currency, data.kpis.total_expenses ?? '0')}
            />
            <StatCard
              detail="Revenue minus expenses & waste"
              label="Net Profit"
              value={formatMoney(data.kpis.currency, data.kpis.net_profit ?? '0')}
            />
            <StatCard
              detail="Net profit / total revenue"
              label="Profit Margin"
              value={
                data.kpis.profit_margin !== null && data.kpis.profit_margin !== undefined
                  ? `${data.kpis.profit_margin}%`
                  : 'Unavailable'
              }
            />
            <StatCard
              detail={
                data.kpis.sales_growth_pct !== null && data.kpis.sales_growth_pct !== undefined
                  ? `${data.kpis.sales_growth_pct}% vs prior period`
                  : 'Prior period comparison'
              }
              label="Sales Growth"
              value={
                data.kpis.sales_growth_pct !== null && data.kpis.sales_growth_pct !== undefined
                  ? `${data.kpis.sales_growth_pct}%`
                  : 'Unavailable'
              }
            />
            <StatCard
              detail={
                data.kpis.customer_growth_pct !== null && data.kpis.customer_growth_pct !== undefined
                  ? `${data.kpis.customer_growth_pct}% growth vs prior`
                  : 'Registered customers'
              }
              label="Total Customers"
              value={String(data.kpis.total_customers ?? 0)}
            />
            <StatCard
              detail="Active menu catalog items"
              label="Total Products"
              value={String(data.kpis.total_products ?? 0)}
            />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            {/* 1. Revenue Trend */}
            <ChartCard subtitle={`Currency: ${data.kpis.currency} (${data.granularity})`} title="1. Revenue Trend">
              {data.revenue_trend.length === 0 ? (
                <EmptyState description="Upload or record sales to view revenue trends." title="No revenue data" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <LineChart data={data.revenue_trend.map((p) => ({ label: p.label, value: Number(p.value) }))}>
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v) => formatMoney(data.kpis.currency, Number(v))} />
                      <Line dataKey="value" name="Revenue" stroke="#2563eb" strokeWidth={2.5} type="monotone" />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 2. Order Volume */}
            <ChartCard subtitle="Completed order counts over time" title="2. Order Volume">
              {data.order_volume.length === 0 ? (
                <EmptyState description="Complete POS or online orders to view order volume." title="No completed orders" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart data={data.order_volume}>
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="order_count" fill="#0d9488" name="Orders" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 3. Sales by Category */}
            <ChartCard subtitle="Menu category revenue comparison" title="3. Sales by Category">
              {data.sales_by_category.length === 0 ? (
                <EmptyState description="Assign menu categories and record sales to compare categories." title="No category sales" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart
                      data={data.sales_by_category.map((c) => ({ category: c.category, revenue: Number(c.revenue) }))}
                      layout="vertical"
                    >
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" horizontal={false} />
                      <XAxis tick={{ fontSize: 11 }} type="number" />
                      <YAxis dataKey="category" tick={{ fontSize: 11 }} type="category" width={100} />
                      <Tooltip formatter={(v) => formatMoney(data.kpis.currency, Number(v))} />
                      <Bar dataKey="revenue" fill="#7c3aed" name="Revenue" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 4. Top Selling Items */}
            <ChartCard subtitle="Best-selling dishes by quantity and revenue" title="4. Top Selling Items">
              {data.top_selling_items.length === 0 ? (
                <EmptyState description="Upload sales data to rank top-selling items." title="No item sales" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart
                      data={data.top_selling_items.map((i) => ({
                        item_name: i.item_name,
                        quantity: Number(i.quantity),
                        revenue: Number(i.revenue),
                      }))}
                    >
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="item_name" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="quantity" fill="#2563eb" name="Quantity" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="revenue" fill="#d97706" name="Revenue" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 5. Payment Method Distribution */}
            <ChartCard subtitle="Cash, card, UPI, and other payment channels" title="5. Payment Method Distribution">
              {data.payment_distribution.length === 0 ? (
                <EmptyState
                  description="Upload POS order datasets with payment method columns to populate payment distribution."
                  title="No payment method data"
                />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <PieChart>
                      <Pie
                        data={data.payment_distribution.map((p) => ({ name: p.method, value: Number(p.amount) }))}
                        dataKey="value"
                        innerRadius={55}
                        nameKey="name"
                        outerRadius={85}
                      >
                        {data.payment_distribution.map((entry, idx) => (
                          <Cell fill={PALETTE[idx % PALETTE.length]} key={entry.method} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(v) => formatMoney(data.kpis.currency, Number(v))} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 6. Branch Performance */}
            <ChartCard subtitle="Revenue and order volume by branch" title="6. Branch Performance">
              {data.branch_performance.length === 0 ? (
                <EmptyState description="Create branches and record sales to compare branch performance." title="No branch data" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart
                      data={data.branch_performance.map((b) => ({
                        branch_name: b.branch_name,
                        revenue: Number(b.revenue),
                        orders: b.order_count,
                      }))}
                    >
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="branch_name" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="revenue" fill="#2563eb" name="Revenue" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="orders" fill="#0d9488" name="Orders" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 7. Sales Forecast */}
            <ChartCard subtitle="Actual sales vs ML predicted sales with confidence interval" title="7. Sales Forecast">
              {data.sales_forecast.length === 0 ? (
                <EmptyState
                  description="Train and activate a sales_forecast ML model to display predicted sales and intervals."
                  title="No forecast data"
                />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <ComposedChart
                      data={data.sales_forecast.map((f) => ({
                        date: f.target_date,
                        actual: f.actual_revenue !== null ? Number(f.actual_revenue) : null,
                        predicted: f.predicted_revenue !== null ? Number(f.predicted_revenue) : null,
                        upper: f.upper_bound !== null ? Number(f.upper_bound) : null,
                      }))}
                    >
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Area dataKey="upper" fill="#dbeafe" name="Upper Interval" stroke="none" />
                      <Line dataKey="actual" name="Actual Sales" stroke="#16a34a" strokeWidth={2} type="monotone" />
                      <Line
                        dataKey="predicted"
                        name="Predicted Sales"
                        stroke="#2563eb"
                        strokeDasharray="5 5"
                        strokeWidth={2}
                        type="monotone"
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 8. Inventory Status */}
            <ChartCard subtitle="Available, low-stock, and out-of-stock ingredients" title="8. Inventory Status">
              {data.inventory_status.length === 0 ? (
                <EmptyState description="Upload or configure branch inventory balances to track stock status." title="No inventory balances" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart data={data.inventory_status}>
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="status" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#0d9488" name="Ingredients" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 9. Ingredient Consumption */}
            <ChartCard subtitle="Consumed vs wasted ingredient quantities" title="9. Ingredient Consumption">
              {data.ingredient_consumption.length === 0 ? (
                <EmptyState
                  description="Upload daily inventory datasets to visualize ingredient consumption."
                  title="No consumption history"
                />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart
                      data={data.ingredient_consumption.map((i) => ({
                        name: i.ingredient_name,
                        consumed: Number(i.consumed_quantity),
                        wasted: Number(i.wasted_quantity),
                      }))}
                    >
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="consumed" fill="#2563eb" name="Consumed" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="wasted" fill="#e11d48" name="Wasted" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 10. Waste Analytics */}
            <ChartCard subtitle="Food waste quantity, cost over time, and category breakdown" title="10. Waste Analytics">
              {data.waste_trends.length === 0 ? (
                <EmptyState description="Record waste entries to analyze food waste trends." title="No waste records" />
              ) : (
                <div className="space-y-3">
                  <div className="h-56 w-full">
                    <ResponsiveContainer height="100%" width="100%">
                      <AreaChart
                        data={data.waste_trends.map((w) => ({
                          label: w.label,
                          cost: Number(w.waste_cost),
                        }))}
                      >
                        <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip formatter={(v) => formatMoney(data.kpis.currency, Number(v))} />
                        <Area dataKey="cost" fill="#fecdd3" name="Waste Cost" stroke="#e11d48" />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                  {data.waste_by_category && data.waste_by_category.length > 0 && (
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                      {data.waste_by_category.map((wc) => (
                        <div className="rounded-xl bg-slate-50 px-3 py-2 text-xs" key={wc.category}>
                          <span className="block font-medium capitalize text-bm-muted">
                            {wc.category.replace(/_/g, ' ')}
                          </span>
                          <span className="font-semibold text-bm-text">
                            {formatMoney(data.kpis.currency, wc.waste_cost)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </ChartCard>

            {/* 11. Menu Engineering */}
            <ChartCard subtitle="Popularity vs contribution margin (Stars, Plowhorses, Puzzles, Dogs)" title="11. Menu Engineering">
              {data.menu_engineering.length === 0 ? (
                <EmptyState
                  description="Requires >= 2 menu items with recipe ingredient costs and sales in the selected range."
                  title="Insufficient menu engineering data"
                />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <ScatterChart>
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" />
                      <XAxis dataKey="popularity" name="Popularity" tick={{ fontSize: 11 }} type="number" />
                      <YAxis dataKey="margin" name="Contribution Margin" tick={{ fontSize: 11 }} type="number" />
                      <ZAxis dataKey="revenue" range={[60, 260]} />
                      <Tooltip />
                      <Scatter
                        data={data.menu_engineering.map((m) => ({
                          name: m.item_name,
                          popularity: Number(m.popularity),
                          margin: Number(m.contribution_margin),
                          revenue: Number(m.revenue),
                          quadrant: m.quadrant,
                        }))}
                        name="Menu Items"
                      >
                        {data.menu_engineering.map((entry) => (
                          <Cell fill={QUADRANT_COLORS[entry.quadrant] ?? '#2563eb'} key={entry.item_name} />
                        ))}
                      </Scatter>
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 12. Peak Business Hours */}
            <ChartCard subtitle="Order intensity by weekday and hour" title="12. Peak Business Hours">
              {data.peak_hours.length === 0 ? (
                <EmptyState description="Completed orders with timestamps are required to show peak hours." title="No timestamped orders" />
              ) : (
                <div className="max-h-64 overflow-y-auto space-y-1.5">
                  {data.peak_hours.slice(0, 12).map((slot) => (
                    <div
                      className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-1.5 text-xs"
                      key={`${slot.weekday}-${slot.hour}`}
                    >
                      <span className="font-medium text-bm-text">
                        {slot.weekday_label} {String(slot.hour).padStart(2, '0')}:00
                      </span>
                      <span className="text-bm-muted">
                        {slot.order_count} orders · {formatMoney(data.kpis.currency, slot.revenue)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </ChartCard>

            {/* 13. Anomaly Detection */}
            <ChartCard subtitle="Detected revenue and inventory anomalies" title="13. Anomaly Detection">
              {data.anomalies.length === 0 ? (
                <EmptyState
                  description="Run revenue_anomaly or inventory_anomaly ML detection to surface operational anomalies."
                  title="No anomalies detected"
                />
              ) : (
                <div className="max-h-64 overflow-y-auto space-y-2">
                  {data.anomalies.map((a) => (
                    <div className="rounded-xl border border-bm-border p-3 text-xs" key={a.id}>
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-bm-text">{a.metric_name}</span>
                        <StatusBadge tone={a.severity === 'high' ? 'warning' : 'info'}>
                          {a.severity}
                        </StatusBadge>
                      </div>
                      <p className="mt-1 text-bm-muted">{a.explanation}</p>
                    </div>
                  ))}
                </div>
              )}
            </ChartCard>

            {/* 14. Expense Analysis */}
            <ChartCard subtitle="Expense categories and trend" title="14. Expense Analysis">
              {data.expense_categories.length === 0 ? (
                <EmptyState description="Upload or record operational expenses to view category breakdown." title="No expense data" />
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="h-56 w-full">
                    <ResponsiveContainer height="100%" width="100%">
                      <PieChart>
                        <Pie
                          data={data.expense_categories.map((e) => ({ name: e.category, value: Number(e.amount) }))}
                          dataKey="value"
                          innerRadius={40}
                          nameKey="name"
                          outerRadius={70}
                        >
                          {data.expense_categories.map((entry, idx) => (
                            <Cell fill={PALETTE[idx % PALETTE.length]} key={entry.category} />
                          ))}
                        </Pie>
                        <Tooltip formatter={(v) => formatMoney(data.kpis.currency, Number(v))} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="h-56 w-full">
                    <ResponsiveContainer height="100%" width="100%">
                      <LineChart data={data.expense_trends.map((e) => ({ label: e.label, value: Number(e.value) }))}>
                        <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                        <YAxis tick={{ fontSize: 10 }} />
                        <Tooltip formatter={(v) => formatMoney(data.kpis.currency, Number(v))} />
                        <Line dataKey="value" name="Expenses" stroke="#d97706" strokeWidth={2} type="monotone" />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
            </ChartCard>

            {/* 15. Profit & Loss */}
            <ChartCard subtitle="Revenue vs expenses & waste vs net profit" title="15. Profit & Loss">
              {(data.profit_and_loss ?? []).length === 0 ? (
                <EmptyState description="Record sales and expenses to compute period Profit & Loss." title="No P&L data" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart
                      data={(data.profit_and_loss ?? []).map((p) => ({
                        label: p.label,
                        revenue: Number(p.revenue),
                        expenses: Number(p.expenses),
                        net_profit: Number(p.net_profit),
                      }))}
                    >
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v) => formatMoney(data.kpis.currency, Number(v))} />
                      <Bar dataKey="revenue" fill="#2563eb" name="Revenue" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="expenses" fill="#d97706" name="Expenses & Waste" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="net_profit" fill="#16a34a" name="Net Profit" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 16. Customer Growth */}
            <ChartCard subtitle="New registered customers vs ordering customers" title="16. Customer Growth">
              {(data.customer_growth ?? []).length === 0 ? (
                <EmptyState description="Add customer records linked to orders to track customer growth." title="No customer growth data" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart data={data.customer_growth}>
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="new_customers" fill="#7c3aed" name="New Customers" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="ordering_customers" fill="#0d9488" name="Ordering Customers" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            {/* 17. Payment Status */}
            <ChartCard subtitle="Paid, failed, pending, and refunded transactions" title="17. Payment Status">
              {(data.payment_status_distribution ?? []).length === 0 ? (
                <EmptyState description="Record payment transactions to inspect payment status breakdown." title="No payment status data" />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer height="100%" width="100%">
                    <BarChart
                      data={(data.payment_status_distribution ?? []).map((p) => ({
                        status: p.status,
                        count: p.count,
                        amount: Number(p.amount),
                      }))}
                    >
                      <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="status" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#2563eb" name="Transactions" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>
          </div>
        </>
      )}
    </section>
  )
}
