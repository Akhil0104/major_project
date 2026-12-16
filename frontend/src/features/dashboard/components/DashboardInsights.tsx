import { useState, type ReactNode } from 'react'
import { AlertTriangle, BrainCircuit, LoaderCircle, Sprout, Trash2 } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../../api/client'
import { askCopilot } from '../../../api/intelligenceApi'
import type {
  CopilotResponse,
  IngredientPlan,
  MenuProfitability,
  SalesSummary,
  WasteSummary,
} from '../../../api/types'
import { PrimaryButton } from '../../../components/ui'
import { useWorkspace } from '../../workspace/useWorkspace'
import type { DateRange } from '../../shared/dateRange'

function InsightCard({
  icon: Icon,
  title,
  children,
}: {
  icon: LucideIcon
  title: string
  children: ReactNode
}) {
  return (
    <article className="rounded-xl border border-bm-border bg-white p-4">
      <div className="flex items-center gap-2">
        <Icon aria-hidden="true" className="text-bm-blue-700" size={17} />
        <h4 className="text-sm font-semibold text-bm-text">{title}</h4>
      </div>
      <div className="mt-2 text-sm leading-6 text-bm-muted">{children}</div>
    </article>
  )
}

export default function DashboardInsights({
  dateRange,
  sales,
  salesError,
  waste,
  wasteError,
  plan,
  planError,
  planUnavailable,
  profitability,
  loading,
}: {
  dateRange: DateRange
  sales: SalesSummary | null
  salesError: string | null
  waste: WasteSummary | null
  wasteError: string | null
  plan: IngredientPlan | null
  planError: string | null
  planUnavailable: boolean
  profitability: MenuProfitability | null
  loading: boolean
}) {
  const { restaurant } = useWorkspace()
  const [copilotResult, setCopilotResult] = useState<CopilotResponse | null>(null)
  const [copilotError, setCopilotError] = useState<string | null>(null)
  const [generating, setGenerating] = useState(false)

  async function generateSalesObservation() {
    setGenerating(true)
    setCopilotError(null)
    try {
      const result = await askCopilot(restaurant.id, {
        question:
          'Summarize the verified sales results for this date range. State only observations supported by the supplied sales evidence, and mention when the evidence is insufficient.',
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
        history: [],
      })
      setCopilotResult(result)
    } catch (requestError) {
      setCopilotError(getApiErrorMessage(requestError))
    } finally {
      setGenerating(false)
    }
  }

  const wasteRecordCount = waste?.items.reduce((total, item) => total + item.record_count, 0) ?? 0
  const frequentWaste = waste?.items
    .slice()
    .sort((left, right) => right.record_count - left.record_count)[0]
  const forecastNeeds = plan?.items.filter((item) => Number(item.suggested_purchase_quantity) > 0) ?? []
  const soldItemsMissingRecipes =
    profitability?.items.filter(
      (item) => !item.recipe_complete && Number(item.units_sold) > 0,
    ).length ?? 0

  return (
    <section aria-labelledby="dashboard-insights-heading" className="space-y-4">
      <div>
        <h3 className="text-lg font-semibold tracking-tight text-bm-text" id="dashboard-insights-heading">
          AI intelligence
        </h3>
        <p className="mt-1 text-sm text-bm-muted">
          Copilot uses verified sales evidence. Operational observations below come from their
          corresponding BizMind records.
        </p>
      </div>

      <div className="rounded-2xl bg-gradient-to-br from-bm-navy-950 via-bm-navy-900 to-bm-blue-900 p-5 text-white shadow-bm-card sm:p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex gap-3">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white/10 text-blue-100">
              <BrainCircuit aria-hidden="true" size={21} />
            </span>
            <div>
              <h4 className="font-semibold">Sales intelligence copilot</h4>
              <p className="mt-1 max-w-2xl text-sm leading-6 text-blue-100/80">
                Ask the configured copilot to summarize this period's recorded sales. It does not
                receive waste, inventory, order, or purchase data.
              </p>
            </div>
          </div>
          <PrimaryButton
            className="shrink-0 border border-white/15 bg-white text-bm-navy-950 hover:bg-blue-50"
            disabled={generating}
            onClick={() => void generateSalesObservation()}
            type="button"
          >
            {generating ? (
              <>
                <LoaderCircle aria-hidden="true" className="animate-spin" size={16} />
                Generating...
              </>
            ) : (
              'Generate sales observation'
            )}
          </PrimaryButton>
        </div>
        {copilotError && (
          <p className="mt-4 rounded-lg border border-red-200/30 bg-red-950/30 px-3 py-2.5 text-sm text-red-100" role="alert">
            {copilotError}
          </p>
        )}
        {copilotResult && (
          <div className="mt-4 rounded-xl border border-white/10 bg-white/[0.07] p-4">
            <p className="whitespace-pre-wrap text-sm leading-6 text-white">{copilotResult.answer}</p>
            <p className="mt-3 border-t border-white/10 pt-3 text-xs text-blue-100/70">
              Source: {copilotResult.source.sales_line_count.toLocaleString()} recorded sales lines
              {' · '}
              {copilotResult.source.start_date} to {copilotResult.source.end_date}
              {' · '}
              {copilotResult.source.currency}
            </p>
          </div>
        )}
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <InsightCard icon={AlertTriangle} title="Anomaly monitoring">
          No anomaly-detection endpoint is available, so BizMind is not claiming that the business
          is anomaly-free.
        </InsightCard>

        <InsightCard icon={Trash2} title="Waste observation">
          {wasteError ? (
            <span className="text-bm-critical">{wasteError}</span>
          ) : loading ? (
            'Loading recorded waste data.'
          ) : !waste ? (
            'Waste data is loading.'
          ) : wasteRecordCount === 0 ? (
            'No waste records were recorded in this period. This does not confirm that no waste occurred.'
          ) : (
            <>
              {wasteRecordCount.toLocaleString()} waste records are grouped in this period.
              {frequentWaste && (
                <span className="block">
                  Most frequently recorded: {frequentWaste.item_name} (
                  {frequentWaste.record_count.toLocaleString()} records).
                </span>
              )}
            </>
          )}
        </InsightCard>

        <InsightCard icon={Sprout} title="Demand and ingredient planning">
          {planError ? (
            <span className="text-bm-critical">{planError}</span>
          ) : loading ? (
            'Loading saved demand planning data.'
          ) : planUnavailable ? (
            <>
              No saved data-sufficient forecast is available.
              <Link className="ml-1 font-semibold text-bm-blue-700 hover:underline" to="/forecasts">
                Run a forecast
              </Link>
              .
            </>
          ) : !plan ? (
            'Demand planning data is loading.'
          ) : forecastNeeds.length === 0 ? (
            `The saved ${plan.horizon_days}-day forecast does not currently indicate a purchase quantity for configured ingredients.`
          ) : (
            <>
              The saved {plan.horizon_days}-day forecast indicates a need for{' '}
              {forecastNeeds.slice(0, 2).map((item, index) => (
                <span key={item.ingredient_id}>
                  {index > 0 ? ' and ' : ''}
                  {item.name} ({item.suggested_purchase_quantity} {item.unit})
                </span>
              ))}
              {forecastNeeds.length > 2 ? ` and ${forecastNeeds.length - 2} more` : ''}.
            </>
          )}
        </InsightCard>

        <InsightCard icon={BrainCircuit} title="Evidence-based next steps">
          {salesError ? (
            <span className="text-bm-critical">Sales data unavailable: {salesError}</span>
          ) : loading ? (
            'Loading verified business data before suggesting next steps.'
          ) : sales && sales.sales_line_count === 0 ? (
            <>
              Add recorded sales before reviewing business performance.{' '}
              <Link className="font-semibold text-bm-blue-700 hover:underline" to="/sales">
                Record sales
              </Link>
              .
            </>
          ) : soldItemsMissingRecipes > 0 ? (
            <>
              {soldItemsMissingRecipes} sold menu item(s) lack recipe cost details. Complete recipes
              before relying on food-cost estimates.{' '}
              <Link className="font-semibold text-bm-blue-700 hover:underline" to="/menu">
                Review menu
              </Link>
              .
            </>
          ) : !profitability ? (
            'Menu cost coverage could not be evaluated, so recipe-related actions are unavailable.'
          ) : planError ? (
            'Demand-plan data is unavailable, so forecast-based follow-ups are limited.'
          ) : planUnavailable ? (
            <>
              Create a data-sufficient forecast to evaluate future ingredient needs.{' '}
              <Link className="font-semibold text-bm-blue-700 hover:underline" to="/forecasts">
                Run a forecast
              </Link>
              .
            </>
          ) : forecastNeeds.length > 0 ? (
            <>
              Review forecast-driven ingredient quantities before purchasing.{' '}
              <Link className="font-semibold text-bm-blue-700 hover:underline" to="/ingredient-planner">
                Open ingredient planner
              </Link>
              .
            </>
          ) : (
            'No additional action is suggested from the available dashboard data.'
          )}
        </InsightCard>
      </div>
    </section>
  )
}
