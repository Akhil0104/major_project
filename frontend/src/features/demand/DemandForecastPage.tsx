import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import {
  getIngredientPlan,
  getLatestForecast,
  runDemandForecast,
} from '../../api/intelligenceApi'
import type { ForecastResponse, IngredientPlan } from '../../api/types'
import { FilterDropdown, PrimaryButton, SecondaryButton, StatusBadge } from '../../components/ui'
import { formatDecimal } from '../menu/menuEngineering'
import { useWorkspace } from '../workspace/useWorkspace'

function DemandForecastPage() {
  const { restaurant, branches, selectedBranchId } = useWorkspace()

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

  const [horizonDays, setHorizonDays] = useState<'7' | '14'>('7')
  const [method, setMethod] = useState<'daily_average' | 'day_of_week'>('daily_average')
  const [forecast, setForecast] = useState<ForecastResponse | null>(null)
  const [plan, setPlan] = useState<IngredientPlan | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [running, setRunning] = useState(false)

  useEffect(() => {
    let active = true
    Promise.all([
      getLatestForecast(restaurant.id, activeBranchParam).catch(() => null),
      getIngredientPlan(restaurant.id, activeBranchParam).catch(() => null),
    ]).then(([latestRun, latestPlan]) => {
      if (active) {
        setForecast(latestRun)
        setPlan(latestPlan)
      }
    })
    return () => {
      active = false
    }
  }, [restaurant.id, activeBranchParam])

  async function handleForecast() {
    setError(null)
    setRunning(true)
    try {
      const result = await runDemandForecast(restaurant.id, {
        horizon_days: Number(horizonDays),
        branch_id: activeBranchParam,
        method,
      })
      setForecast(result)
      if (result.status === 'ready') {
        const updatedPlan = await getIngredientPlan(restaurant.id, activeBranchParam).catch(
          () => null,
        )
        setPlan(updatedPlan)
      } else {
        setPlan(null)
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setRunning(false)
    }
  }

  return (
    <section className="space-y-6">
      <div>
        <p className="text-sm font-medium text-emerald-800">{restaurant.name}</p>
        <div className="mt-1 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
              Demand forecast & preparation planning
            </h2>
            <p className="mt-2 text-sm text-slate-500">
              Deterministic daily-average and day-of-week baselines with holdout accuracy and
              recipe-based ingredient requirements.
            </p>
          </div>
          <PrimaryButton disabled={running} onClick={() => void handleForecast()} type="button">
            {running ? 'Evaluating history...' : `Run ${horizonDays}-day forecast`}
          </PrimaryButton>
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-slate-200 bg-white p-4">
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
          label="Horizon"
          onChange={(value) => setHorizonDays(value as '7' | '14')}
          options={[
            { value: '7', label: '7 days' },
            { value: '14', label: '14 days' },
          ]}
          value={horizonDays}
        />
        <FilterDropdown
          label="Model"
          onChange={(value) => setMethod(value as 'daily_average' | 'day_of_week')}
          options={[
            { value: 'daily_average', label: 'Daily average baseline' },
            { value: 'day_of_week', label: 'Day-of-week baseline' },
          ]}
          value={method}
        />
      </div>

      {error && (
        <p className="rounded-lg bg-red-50 p-4 text-sm text-red-800" role="alert">
          {error}
        </p>
      )}

      {forecast && (
        <section className="bm-bento-card rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="text-sm font-semibold text-slate-900">
                {forecast.status === 'ready' ? 'Baseline forecast ready' : 'More history required'}
              </p>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">
                {forecast.explanation}
              </p>
            </div>
            <StatusBadge tone="info">{forecast.model_version}</StatusBadge>
          </div>

          <dl className="bm-bento-grid mt-5 grid gap-4 border-y border-slate-100 py-4 text-sm sm:grid-cols-5">
            <div>
              <dt className="text-slate-500">History window</dt>
              <dd className="mt-1 font-medium text-slate-800">
                {forecast.history_start} to {forecast.history_end}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Recorded sales dates</dt>
              <dd className="mt-1 font-medium text-slate-800">
                {forecast.coverage_days} / {forecast.minimum_coverage_days} minimum
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Forecast horizon</dt>
              <dd className="mt-1 font-medium text-slate-800">{forecast.horizon_days} days</dd>
            </div>
            <div>
              <dt className="text-slate-500">7-day holdout MAE</dt>
              <dd className="mt-1 font-medium text-slate-800">
                {forecast.mae ? formatDecimal(forecast.mae) : '—'}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">7-day holdout RMSE</dt>
              <dd className="mt-1 font-medium text-slate-800">
                {forecast.rmse ? formatDecimal(forecast.rmse) : '—'}
              </dd>
            </div>
          </dl>

          {forecast.points.length > 0 && (() => {
            const totals = new Map<string, number>()
            for (const p of forecast.points) {
              totals.set(p.item_name, (totals.get(p.item_name) ?? 0) + Number(p.expected_quantity))
            }
            const ranked = [...totals.entries()].sort((a, b) => b[1] - a[1])
            const topItem = ranked[0]
            const lowItem = ranked[ranked.length - 1]
            return (
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {topItem && (
                  <div className="rounded-xl bg-emerald-50/70 px-4 py-3 text-xs">
                    <span className="font-semibold text-emerald-900">Highest forecasted demand</span>
                    <p className="mt-0.5 text-sm font-semibold text-slate-900">
                      {topItem[0]} · {topItem[1].toFixed(1)} projected units
                    </p>
                  </div>
                )}
                {lowItem && ranked.length > 1 && (
                  <div className="rounded-xl bg-slate-50 px-4 py-3 text-xs">
                    <span className="font-semibold text-slate-700">Lowest forecasted demand</span>
                    <p className="mt-0.5 text-sm font-semibold text-slate-900">
                      {lowItem[0]} · {lowItem[1].toFixed(1)} projected units
                    </p>
                  </div>
                )}
              </div>
            )
          })()}

          {forecast.points.length > 0 && (
            <div className="mt-5 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase tracking-wide text-slate-400">
                  <tr>
                    <th className="pb-3 pr-4 font-medium">Date</th>
                    <th className="pb-3 pr-4 font-medium">Menu item</th>
                    <th className="pb-3 pr-4 font-medium">Expected quantity</th>
                    <th className="pb-3 font-medium">Observed range</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {forecast.points.map((point) => (
                    <tr key={`${point.forecast_date}-${point.item_name}`}>
                      <td className="py-3 pr-4">{point.forecast_date}</td>
                      <td className="py-3 pr-4 font-medium">{point.item_name}</td>
                      <td className="py-3 pr-4">{point.expected_quantity}</td>
                      <td className="py-3">
                        {point.observed_minimum} – {point.observed_maximum}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {plan && (
        <section className="bm-bento-card rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-semibold text-slate-900">
                Ingredient preparation & reorder plan
              </h3>
              <p className="text-xs text-slate-500">
                Compares recipe-derived {plan.horizon_days}-day forecast requirements against{' '}
                {activeBranchParam ? 'branch stock balances' : 'restaurant-wide stock'}.
              </p>
            </div>
            <Link to="/purchases">
              <SecondaryButton type="button">Open purchases</SecondaryButton>
            </Link>
          </div>
          {plan.items.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">
              No recipe-linked ingredients matched the forecasted menu items.
            </p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase tracking-wide text-slate-400">
                  <tr>
                    <th className="pb-3 pr-4 font-medium">Ingredient</th>
                    <th className="pb-3 pr-4 font-medium">Required</th>
                    <th className="pb-3 pr-4 font-medium">Current stock</th>
                    <th className="pb-3 font-medium">Suggested purchase</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {plan.items.map((item) => (
                    <tr key={item.ingredient_id}>
                      <td className="py-3 pr-4 font-medium">{item.name}</td>
                      <td className="py-3 pr-4">
                        {formatDecimal(item.forecast_requirement)} {item.unit}
                      </td>
                      <td className="py-3 pr-4">
                        {formatDecimal(item.current_stock)} {item.unit}
                      </td>
                      <td className="py-3 font-semibold text-amber-800">
                        {formatDecimal(item.suggested_purchase_quantity)} {item.unit}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </section>
  )
}

export default DemandForecastPage
