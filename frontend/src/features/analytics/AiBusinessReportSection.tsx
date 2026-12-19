import { Download, Loader2, Sparkles } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { getApiErrorMessage } from '../../api/client'
import {
  exportAiReportXlsx,
  generateAiReport,
  getAnalyticsCharts,
  type AiReportResponse,
  type StructuredChart,
} from '../../api/excelAnalyticsApi'
import { PrimaryButton, SecondaryButton, StatusBadge } from '../../components/ui'

const QUICK_QUESTIONS = [
  'Why did sales decrease?',
  'Which product generates the highest revenue?',
  'Which branch performs best?',
  'Which expenses increased?',
  'Which items are running low?',
  'What actions could improve profitability?',
]

const CHART_COLORS = ['#1d4ed8', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6']

function StructuredChartCard({ chart }: { chart: StructuredChart }) {
  const rows = chart.labels.map((label, idx) => {
    const entry: Record<string, string | number> = { label }
    chart.datasets.forEach((ds) => {
      entry[ds.label] = ds.data[idx] ?? 0
    })
    return entry
  })

  return (
    <div className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-bm-text">{chart.title}</h3>
        <StatusBadge tone="neutral">{chart.chart_type}</StatusBadge>
      </div>
      {rows.length === 0 ? (
        <p className="py-10 text-center text-xs text-bm-muted">No verified data points in range.</p>
      ) : (
        <div className="h-56 w-full">
          <ResponsiveContainer height="100%" width="100%">
            {chart.chart_type === 'line' ? (
              <LineChart data={rows}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                {chart.datasets.map((ds, i) => (
                  <Line
                    dataKey={ds.label}
                    dot={false}
                    key={ds.label}
                    stroke={CHART_COLORS[i % CHART_COLORS.length]}
                    strokeWidth={2}
                    type="monotone"
                  />
                ))}
              </LineChart>
            ) : chart.chart_type === 'donut' ? (
              <PieChart>
                <Pie
                  data={rows}
                  dataKey={chart.datasets[0]?.label ?? 'value'}
                  innerRadius={45}
                  nameKey="label"
                  outerRadius={78}
                >
                  {rows.map((row, idx) => (
                    <Cell
                      fill={CHART_COLORS[idx % CHART_COLORS.length]}
                      key={String(row.label)}
                    />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            ) : (
              <BarChart data={rows}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                {chart.datasets.map((ds, i) => (
                  <Bar
                    dataKey={ds.label}
                    fill={CHART_COLORS[i % CHART_COLORS.length]}
                    key={ds.label}
                    radius={[4, 4, 0, 0]}
                  />
                ))}
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}

export function AiBusinessReportSection({
  restaurantId,
  branchId,
  startDate,
  endDate,
  granularity,
}: {
  restaurantId: string
  branchId?: string
  startDate: string
  endDate: string
  granularity: 'daily' | 'weekly' | 'monthly' | 'yearly'
}) {
  const [charts, setCharts] = useState<StructuredChart[]>([])
  const [question, setQuestion] = useState('What actions could improve profitability?')
  const [report, setReport] = useState<AiReportResponse | null>(null)
  const [loadingReport, setLoadingReport] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [reportError, setReportError] = useState<string | null>(null)
  const [exportMessage, setExportMessage] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    getAnalyticsCharts(restaurantId, {
      start_date: startDate,
      end_date: endDate,
      branch_id: branchId,
      granularity,
    })
      .then((res) => {
        if (active) setCharts(res.charts)
      })
      .catch(() => {
        if (active) setCharts([])
      })
    return () => {
      active = false
    }
  }, [restaurantId, branchId, startDate, endDate, granularity])

  async function handleRunReport(event?: FormEvent, overrideQuestion?: string) {
    if (event) event.preventDefault()
    const q = (overrideQuestion ?? question).trim()
    if (!q) return
    setLoadingReport(true)
    setReportError(null)
    try {
      const data = await generateAiReport(restaurantId, {
        question: q,
        start_date: startDate,
        end_date: endDate,
        branch_id: branchId,
        granularity,
      })
      setReport(data)
    } catch (err) {
      setReportError(getApiErrorMessage(err))
    } finally {
      setLoadingReport(false)
    }
  }

  async function handleDownloadExcel() {
    setExporting(true)
    setReportError(null)
    setExportMessage(null)
    try {
      const blob = await exportAiReportXlsx(restaurantId, {
        question: question.trim() || 'Business performance summary',
        start_date: startDate,
        end_date: endDate,
        branch_id: branchId,
        granularity,
      })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'bizmind_ai_report.xlsx'
      link.click()
      URL.revokeObjectURL(url)
      setExportMessage('Excel report downloaded.')
    } catch (err) {
      setReportError(getApiErrorMessage(err))
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="space-y-6">
      {charts.length > 0 && (
        <section className="space-y-3">
          <div>
            <h2 className="text-base font-semibold text-bm-text">
              Cross-domain PostgreSQL visualizations
            </h2>
            <p className="text-xs text-bm-muted">
              Deterministic charts across sales, expenses, inventory, suppliers, customers, and forecasts.
            </p>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            {charts.map((chart) => (
              <StructuredChartCard chart={chart} key={chart.id} />
            ))}
          </div>
        </section>
      )}

      <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Sparkles aria-hidden="true" className="text-bm-primary" size={18} />
            <div>
              <h2 className="text-base font-semibold text-bm-text">
                AI Business Report (Qwen3 &amp; PostgreSQL Grounded)
              </h2>
              <p className="text-xs text-bm-muted">
                Ask business questions backed by verified SQL metrics and export to Excel.
              </p>
            </div>
          </div>
          <SecondaryButton
            aria-busy={exporting}
            disabled={exporting}
            onClick={() => void handleDownloadExcel()}
            type="button"
          >
            <Download aria-hidden="true" size={15} />
            {exporting ? 'Exporting...' : 'Download Excel report'}
          </SecondaryButton>
        </div>

        {exportMessage && (
          <p
            aria-live="polite"
            className="bm-export-feedback mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-900"
            role="status"
          >
            {exportMessage}
          </p>
        )}

        <div className="mt-4 flex flex-wrap gap-2">
          {QUICK_QUESTIONS.map((q) => (
            <button
              className="rounded-full border border-bm-border bg-slate-50 px-3 py-1 text-xs font-medium text-bm-text hover:bg-bm-blue-100/50"
              key={q}
              onClick={() => {
                setQuestion(q)
                void handleRunReport(undefined, q)
              }}
              type="button"
            >
              {q}
            </button>
          ))}
        </div>

        <form className="mt-4 flex flex-wrap gap-3" onSubmit={(e) => void handleRunReport(e)}>
          <input
            aria-label="AI business question"
            className="min-w-[260px] flex-1 rounded-xl border border-bm-border px-3.5 py-2 text-sm text-bm-text"
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about revenue, branches, expenses, low stock, or profitability..."
            value={question}
          />
          <PrimaryButton disabled={loadingReport} type="submit">
            {loadingReport ? (
              <>
                <Loader2 aria-hidden="true" className="animate-spin" size={15} />
                Generating...
              </>
            ) : (
              'Generate AI report'
            )}
          </PrimaryButton>
        </form>

        {reportError && (
          <p aria-live="assertive" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700" role="alert">
            {reportError}
          </p>
        )}

        {report && (
          <div className="bm-report-enter mt-5 space-y-4 border-t border-bm-border pt-4 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone={report.llm_used ? 'success' : 'info'}>
                {report.llm_used ? `Qwen3 (${report.model_name})` : 'Deterministic SQL report'}
              </StatusBadge>
              <span className="text-xs text-bm-muted">
                {report.start_date} to {report.end_date} · {report.currency}
              </span>
            </div>

            <div className="rounded-xl bg-slate-50 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                Executive summary
              </h3>
              <p className="mt-1 whitespace-pre-line text-bm-text">{report.executive_summary}</p>
            </div>

            <div className="grid gap-2 sm:grid-cols-3">
              {report.key_metrics.map((m) => (
                <div className="rounded-xl border border-bm-border px-3 py-2" key={m.label}>
                  <p className="text-xs text-bm-muted">{m.label}</p>
                  <p className="font-semibold text-bm-text">{m.value}</p>
                </div>
              ))}
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Evidence-based observations
                </h3>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-bm-text">
                  {report.observations.map((obs) => (
                    <li key={obs}>{obs}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Recommended actions
                </h3>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-bm-text">
                  {report.recommended_actions.map((act) => (
                    <li key={act}>{act}</li>
                  ))}
                </ul>
              </div>
            </div>

            {report.uncertainty_notes.length > 0 && (
              <p className="text-xs text-bm-muted">
                Note: {report.uncertainty_notes.join(' ')}
              </p>
            )}
          </div>
        )}
      </section>
    </div>
  )
}
