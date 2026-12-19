import { Download, FileSpreadsheet, RefreshCw } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { exportSalesReportCsv, getSales, getSalesAnalytics } from '../../api/salesApi'
import type {
  AnalyticsGranularity,
  SaleRecord,
  SalesAnalytics,
  SalesReportType,
} from '../../api/types'
import {
  DateRangeSelector,
  EmptyState,
  ErrorState,
  FilterDropdown,
  FormInput,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
  ToastNotification,
  type DateRangePreset,
} from '../../components/ui'
import { TableSkeleton } from '../../components/Skeletons'
import { formatDecimal, formatMoney, formatPercent } from '../menu/menuEngineering'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'

const REPORT_TYPE_OPTIONS: Array<{ value: SalesReportType; label: string; description: string }> = [
  {
    value: 'daily_summary',
    label: 'Time-series sales summary',
    description: 'Revenue, units sold, line counts, and completed orders grouped by period.',
  },
  {
    value: 'branch_comparison',
    label: 'Branch performance comparison',
    description: 'Side-by-side revenue, revenue share, completed orders, and AOV per branch.',
  },
  {
    value: 'item_performance',
    label: 'Menu item sales ranking',
    description: 'Units sold, revenue, and share ranked across recorded item sales.',
  },
  {
    value: 'category_performance',
    label: 'Category sales summary',
    description: 'Category-level unit volume and revenue distribution across the period.',
  },
  {
    value: 'sales_lines',
    label: 'Detailed sales ledger lines',
    description: 'Line-by-line sales transactions across orders, CSV imports, and manual entries.',
  },
]

function ReportsPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { restaurant, branches, selectedBranchId, dateRangePreset, setDateRangePreset } =
    useWorkspace()

  const [reportType, setReportType] = useState<SalesReportType>('daily_summary')
  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const preset = setDateRangePreset ? dateRangePreset : localPreset
  const setPreset = setDateRangePreset ?? setLocalPreset
  const [useCustomDates, setUseCustomDates] = useState(false)
  const presetRange = useMemo(() => dashboardDateRanges(preset).current, [preset])
  const [customStart, setCustomStart] = useState(presetRange.startDate)
  const [customEnd, setCustomEnd] = useState(presetRange.endDate)

  const startDate = useCustomDates ? customStart : presetRange.startDate
  const endDate = useCustomDates ? customEnd : presetRange.endDate

  const [granularity, setGranularity] = useState<AnalyticsGranularity>('daily')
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

  const [analytics, setAnalytics] = useState<SalesAnalytics | null>(null)
  const [salesLines, setSalesLines] = useState<SaleRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const loadReportData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      if (reportType === 'sales_lines') {
        const rows = await getSales(restaurant.id, {
          start_date: startDate,
          end_date: endDate,
          branch_id: activeBranchParam,
          limit: 500,
        })
        setSalesLines(rows)
        setAnalytics(null)
      } else {
        const result = await getSalesAnalytics(restaurant.id, startDate, endDate, {
          branch_id: activeBranchParam,
          granularity,
          item_limit: 50,
        })
        setAnalytics(result)
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, reportType, startDate, endDate, activeBranchParam, granularity])

  useEffect(() => {
    let active = true
    const run =
      reportType === 'sales_lines'
        ? getSales(restaurant.id, {
            start_date: startDate,
            end_date: endDate,
            branch_id: activeBranchParam,
            limit: 500,
          }).then((rows) => {
            if (active) {
              setSalesLines(rows)
              setAnalytics(null)
              setError(null)
            }
          })
        : getSalesAnalytics(restaurant.id, startDate, endDate, {
            branch_id: activeBranchParam,
            granularity,
            item_limit: 50,
          }).then((result) => {
            if (active) {
              setAnalytics(result)
              setError(null)
            }
          })

    run
      .catch((requestError: unknown) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, reportType, startDate, endDate, activeBranchParam, granularity, reloadToken])

  async function handleExport() {
    setExportError(null)
    setExporting(true)
    try {
      const filename = await exportSalesReportCsv(restaurant.id, {
        report_type: reportType,
        start_date: startDate,
        end_date: endDate,
        branch_id: activeBranchParam,
        granularity,
      })
      setToast(`Exported ${filename}.`)
    } catch (requestError) {
      setExportError(getApiErrorMessage(requestError))
    } finally {
      setExporting(false)
    }
  }

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  const activeMeta =
    REPORT_TYPE_OPTIONS.find((item) => item.value === reportType) ?? REPORT_TYPE_OPTIONS[0]

  return (
    <div className="space-y-6">
      {!embedded ? (
        <PageHeader
          actions={
            <>
              <SecondaryButton disabled={loading} onClick={() => void loadReportData()}>
                <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={15} />
                {loading ? 'Refreshing...' : 'Refresh'}
              </SecondaryButton>
              <PrimaryButton disabled={exporting || loading} onClick={() => void handleExport()}>
                <Download aria-hidden="true" size={16} />
                {exporting ? 'Exporting CSV...' : 'Export CSV'}
              </PrimaryButton>
            </>
          }
          description={`Generate date-filtered and branch-scoped reports from verified restaurant records (${startDate} through ${endDate}).`}
          eyebrow={`${restaurant.name} · Business intelligence`}
          title="Sales reports"
        />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-bm-text">Sales reports</h2>
            <p className="text-xs text-bm-muted">
              Date-filtered and branch-scoped reports from verified restaurant records ({startDate} through {endDate}).
            </p>
          </div>
          <div className="flex items-center gap-2">
            <SecondaryButton disabled={loading} onClick={() => void loadReportData()}>
              <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={15} />
              {loading ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
            <PrimaryButton disabled={exporting || loading} onClick={() => void handleExport()}>
              <Download aria-hidden="true" size={16} />
              {exporting ? 'Exporting CSV...' : 'Export CSV'}
            </PrimaryButton>
          </div>
        </div>
      )}

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}
      {exportError && (
        <p aria-live="assertive" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-bm-critical" role="alert">
          {exportError}
        </p>
      )}

      <section className="bm-secondary-toolbar rounded-2xl border border-bm-border bg-white p-4 shadow-bm-card sm:p-5">
        <div className="flex flex-wrap items-end gap-3">
          <FilterDropdown
            label="Report type"
            onChange={(value) => setReportType(value as SalesReportType)}
            options={REPORT_TYPE_OPTIONS.map((item) => ({ value: item.value, label: item.label }))}
            value={reportType}
          />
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
          {reportType === 'daily_summary' && (
            <FilterDropdown
              label="Granularity"
              onChange={(value) => setGranularity(value as AnalyticsGranularity)}
              options={[
                { value: 'daily', label: 'Daily' },
                { value: 'weekly', label: 'Weekly' },
                { value: 'monthly', label: 'Monthly' },
                { value: 'yearly', label: 'Yearly' },
              ]}
              value={granularity}
            />
          )}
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
        </div>
        <p className="mt-3 text-xs text-bm-muted">{activeMeta.description}</p>
      </section>

      {loading ? (
        <TableSkeleton columns={6} label="Preparing report preview..." rows={5} />
      ) : error ? (
        <ErrorState message={error} onRetry={handleRetry} title="Could not generate report" />
      ) : (
        <section className="bm-secondary-card rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FileSpreadsheet aria-hidden="true" className="text-bm-blue-700" size={18} />
              <h2 className="text-base font-semibold text-bm-text">{activeMeta.label}</h2>
            </div>
            <StatusBadge tone="neutral">{restaurant.currency}</StatusBadge>
          </div>

          {reportType === 'sales_lines' ? (
            salesLines.length === 0 ? (
              <EmptyState
                action={
                  <Link
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-bm-blue-800"
                    to="/data"
                  >
                    Import sales data
                  </Link>
                }
                description="No recorded sales lines match the selected report filters."
                icon={FileSpreadsheet}
                secondaryAction={
                  <SecondaryButton onClick={handleRetry} type="button">
                    Refresh report
                  </SecondaryButton>
                }
                title="No sales lines to export"
              />
            ) : (
              <div className="overflow-x-auto rounded-lg border border-bm-border">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase text-bm-muted">
                    <tr>
                      <th className="px-4 py-2.5 font-semibold">Date</th>
                      <th className="px-4 py-2.5 font-semibold">Branch</th>
                      <th className="px-4 py-2.5 font-semibold">Source</th>
                      <th className="px-4 py-2.5 font-semibold">Item</th>
                      <th className="px-4 py-2.5 font-semibold">Qty</th>
                      <th className="px-4 py-2.5 font-semibold">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-bm-border">
                    {salesLines.map((line) => (
                      <tr key={line.id}>
                        <td className="px-4 py-2.5 text-bm-muted">{line.business_date}</td>
                        <td className="px-4 py-2.5 text-bm-text">
                          {line.branch_name ?? 'Unassigned'}
                        </td>
                        <td className="px-4 py-2.5">
                          <StatusBadge tone="neutral">
                            {(line.source ?? 'manual').toUpperCase()}
                          </StatusBadge>
                        </td>
                        <td className="px-4 py-2.5 font-medium text-bm-text">{line.item_name}</td>
                        <td className="px-4 py-2.5 text-bm-text">
                          {formatDecimal(line.quantity)}
                        </td>
                        <td className="px-4 py-2.5 font-semibold text-bm-text">
                          {formatMoney(restaurant.currency, line.total_amount)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          ) : !analytics ? null : reportType === 'daily_summary' ? (
            <div className="overflow-x-auto rounded-lg border border-bm-border">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase text-bm-muted">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold">Period</th>
                    <th className="px-4 py-2.5 font-semibold">Revenue</th>
                    <th className="px-4 py-2.5 font-semibold">Units sold</th>
                    <th className="px-4 py-2.5 font-semibold">Sales lines</th>
                    <th className="px-4 py-2.5 font-semibold">Completed orders</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-bm-border">
                  {analytics.time_series.map((point) => (
                    <tr key={point.period_start}>
                      <td className="px-4 py-2.5 font-medium text-bm-text">{point.label}</td>
                      <td className="px-4 py-2.5 font-semibold text-bm-text">
                        {formatMoney(analytics.currency, point.revenue)}
                      </td>
                      <td className="px-4 py-2.5 text-bm-text">
                        {formatDecimal(point.units_sold)}
                      </td>
                      <td className="px-4 py-2.5 text-bm-muted">{point.sales_line_count}</td>
                      <td className="px-4 py-2.5 text-bm-muted">{point.completed_orders}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : reportType === 'branch_comparison' ? (
            <div className="overflow-x-auto rounded-lg border border-bm-border">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase text-bm-muted">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold">Branch</th>
                    <th className="px-4 py-2.5 font-semibold">Revenue</th>
                    <th className="px-4 py-2.5 font-semibold">Share</th>
                    <th className="px-4 py-2.5 font-semibold">Units</th>
                    <th className="px-4 py-2.5 font-semibold">Completed orders</th>
                    <th className="px-4 py-2.5 font-semibold">AOV</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-bm-border">
                  {analytics.branch_comparison.map((row) => (
                    <tr key={row.branch_id ?? 'unassigned'}>
                      <td className="px-4 py-2.5 font-medium text-bm-text">{row.branch_name}</td>
                      <td className="px-4 py-2.5 font-semibold text-bm-text">
                        {formatMoney(analytics.currency, row.revenue)}
                      </td>
                      <td className="px-4 py-2.5 text-bm-muted">
                        {formatPercent(row.revenue_share_pct)}
                      </td>
                      <td className="px-4 py-2.5 text-bm-text">
                        {formatDecimal(row.units_sold)}
                      </td>
                      <td className="px-4 py-2.5 text-bm-muted">{row.completed_orders}</td>
                      <td className="px-4 py-2.5 text-bm-muted">
                        {row.average_order_value !== null
                          ? formatMoney(analytics.currency, row.average_order_value)
                          : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : reportType === 'item_performance' ? (
            analytics.top_items.length === 0 ? (
              <EmptyState
                description="No item sales recorded in the selected date range."
                title="No item sales to report"
              />
            ) : (
              <div className="overflow-x-auto rounded-lg border border-bm-border">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase text-bm-muted">
                    <tr>
                      <th className="px-4 py-2.5 font-semibold">Item</th>
                      <th className="px-4 py-2.5 font-semibold">Category</th>
                      <th className="px-4 py-2.5 font-semibold">Units sold</th>
                      <th className="px-4 py-2.5 font-semibold">Revenue</th>
                      <th className="px-4 py-2.5 font-semibold">Share</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-bm-border">
                    {analytics.top_items.map((item) => (
                      <tr key={item.item_name}>
                        <td className="px-4 py-2.5 font-medium text-bm-text">{item.item_name}</td>
                        <td className="px-4 py-2.5 text-bm-muted">
                          {item.category_name ?? 'Unlinked'}
                        </td>
                        <td className="px-4 py-2.5 text-bm-text">
                          {formatDecimal(item.units_sold)}
                        </td>
                        <td className="px-4 py-2.5 font-semibold text-bm-text">
                          {formatMoney(analytics.currency, item.revenue)}
                        </td>
                        <td className="px-4 py-2.5 text-bm-muted">
                          {formatPercent(item.revenue_share_pct)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          ) : analytics.category_breakdown.length === 0 ? (
            <EmptyState
              description="No category sales recorded in the selected date range."
              title="No category sales to report"
            />
          ) : (
            <div className="overflow-x-auto rounded-lg border border-bm-border">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase text-bm-muted">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold">Category</th>
                    <th className="px-4 py-2.5 font-semibold">Units sold</th>
                    <th className="px-4 py-2.5 font-semibold">Revenue</th>
                    <th className="px-4 py-2.5 font-semibold">Share</th>
                    <th className="px-4 py-2.5 font-semibold">Sales lines</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-bm-border">
                  {analytics.category_breakdown.map((cat) => (
                    <tr key={cat.category_id ?? cat.category_name}>
                      <td className="px-4 py-2.5 font-medium text-bm-text">{cat.category_name}</td>
                      <td className="px-4 py-2.5 text-bm-text">{formatDecimal(cat.units_sold)}</td>
                      <td className="px-4 py-2.5 font-semibold text-bm-text">
                        {formatMoney(analytics.currency, cat.revenue)}
                      </td>
                      <td className="px-4 py-2.5 text-bm-muted">
                        {formatPercent(cat.revenue_share_pct)}
                      </td>
                      <td className="px-4 py-2.5 text-bm-muted">{cat.sales_line_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  )
}

export default ReportsPage
