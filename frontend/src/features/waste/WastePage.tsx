import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../api/client'
import {
  createWasteObservation,
  createWasteRecord,
  getIngredients,
  getPreparationSuggestions,
  getWasteRecords,
  getWasteSummary,
} from '../../api/intelligenceApi'
import type {
  Ingredient,
  WasteCategory,
  WastePredictions,
  WasteRecordItem,
  WasteSummary,
} from '../../api/types'
import { formatMoney } from '../menu/menuEngineering'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'

function today() {
  return new Date().toISOString().slice(0, 10)
}

function WastePage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset } = useWorkspace()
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

  const [summary, setSummary] = useState<WasteSummary | null>(null)
  const [records, setRecords] = useState<WasteRecordItem[]>([])
  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [predictions, setPredictions] = useState<WastePredictions | null>(null)
  const [businessDate, setBusinessDate] = useState(today)
  const [entryBranchId, setEntryBranchId] = useState(selectedBranchId || '')
  const [ingredientId, setIngredientId] = useState('')
  const [itemName, setItemName] = useState('')
  const [quantity, setQuantity] = useState('')
  const [preparedQuantity, setPreparedQuantity] = useState('')
  const [discardedQuantity, setDiscardedQuantity] = useState('')
  const [unit, setUnit] = useState('')
  const [reason, setReason] = useState('')
  const [wasteCategory, setWasteCategory] = useState<WasteCategory>('over_preparation')
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [saving, setSaving] = useState(false)
  const { startDate, endDate } = useMemo(
    () => dashboardDateRanges(dateRangePreset ?? '30d').current,
    [dateRangePreset],
  )

  const refreshSummary = useCallback(async () => {
    const [sumData, recList] = await Promise.all([
      getWasteSummary(restaurant.id, startDate, endDate, activeBranchParam),
      getWasteRecords(restaurant.id, {
        branch_id: activeBranchParam,
        start_date: startDate,
        end_date: endDate,
      }).catch(() => [] as WasteRecordItem[]),
    ])
    setSummary(sumData)
    setRecords(recList)
  }, [restaurant.id, startDate, endDate, activeBranchParam])

  useEffect(() => {
    let active = true
    Promise.all([
      getWasteSummary(restaurant.id, startDate, endDate, activeBranchParam),
      getWasteRecords(restaurant.id, {
        branch_id: activeBranchParam,
        start_date: startDate,
        end_date: endDate,
      }).catch(() => [] as WasteRecordItem[]),
      getIngredients(restaurant.id).catch(() => [] as Ingredient[]),
    ])
      .then(([sumData, recList, ingList]) => {
        if (active) {
          setSummary(sumData)
          setRecords(recList)
          setIngredients(ingList)
        }
      })
      .catch((requestError: unknown) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
    return () => {
      active = false
    }
  }, [restaurant.id, startDate, endDate, activeBranchParam])

  function handleIngredientChange(nextId: string) {
    setIngredientId(nextId)
    const matched = ingredients.find((ing) => ing.id === nextId)
    if (matched) {
      setItemName(matched.name)
      setUnit(matched.unit)
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    setSaved(false)
    try {
      await createWasteRecord(restaurant.id, {
        business_date: businessDate,
        item_name: itemName,
        quantity,
        unit,
        reason,
        waste_category: wasteCategory,
        branch_id: entryBranchId || null,
        ingredient_id: ingredientId || null,
      })
      setSaved(true)
      setIngredientId('')
      setItemName('')
      setQuantity('')
      setReason('')
      await refreshSummary()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  async function handleObservationSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    setSaved(false)
    try {
      await createWasteObservation(restaurant.id, {
        business_date: businessDate,
        item_name: itemName,
        prepared_quantity: preparedQuantity,
        discarded_quantity: discardedQuantity,
      })
      setSaved(true)
      setItemName('')
      setPreparedQuantity('')
      setDiscardedQuantity('')
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  async function loadPredictions() {
    setSaving(true)
    setError(null)
    try {
      setPredictions(await getPreparationSuggestions(restaurant.id))
    } catch (requestError) {
      setPredictions(null)
      setError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
      <section>
        <p className="text-sm font-medium text-emerald-800">{restaurant.name}</p>
        <h2 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">Waste tracking</h2>
        <p className="mt-2 text-sm leading-6 text-slate-500">
          Record waste events and daily preparation observations. Suggestions require an evaluated
          sales forecast and at least 14 daily preparation observations per menu item.
        </p>
        <form className="mt-6 space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm" onSubmit={handleSubmit}>
          {!canManage && (
            <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
              Read-only access: only owners and managers can record waste entries.
            </p>
          )}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block text-sm font-medium text-slate-700">
              Branch (optional)
              <select
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5"
                disabled={!canManage}
                onChange={(event) => setEntryBranchId(event.target.value)}
                value={entryBranchId}
              >
                <option value="">Restaurant-wide (no stock deduction)</option>
                {activeBranches.map((branch) => (
                  <option key={branch.id} value={branch.id}>
                    {branch.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Linked ingredient (optional)
              <select
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5"
                disabled={!canManage}
                onChange={(event) => handleIngredientChange(event.target.value)}
                value={ingredientId}
              >
                <option value="">Manual / unlinked item</option>
                {ingredients.map((ing) => (
                  <option key={ing.id} value={ing.id}>
                    {ing.name} ({ing.unit})
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="block text-sm font-medium text-slate-700">
            Business date
            <input
              className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5"
              disabled={!canManage}
              onChange={(event) => setBusinessDate(event.target.value)}
              required
              type="date"
              value={businessDate}
            />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Item or ingredient
            <input
              className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5"
              maxLength={160}
              onChange={(event) => setItemName(event.target.value)}
              required
              value={itemName}
            />
          </label>
          <div className="grid grid-cols-2 gap-4">
            <label className="block text-sm font-medium text-slate-700">
              Quantity
              <input
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5"
                min="0.0001"
                onChange={(event) => setQuantity(event.target.value)}
                required
                step="0.0001"
                type="number"
                value={quantity}
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Unit
              <input
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5"
                maxLength={32}
                onChange={(event) => setUnit(event.target.value)}
                placeholder="kg, item, L"
                required
                value={unit}
              />
            </label>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block text-sm font-medium text-slate-700">
              Waste category
              <select
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5"
                disabled={!canManage}
                onChange={(event) => setWasteCategory(event.target.value as WasteCategory)}
                value={wasteCategory}
              >
                <option value="over_preparation">Over-preparation</option>
                <option value="expired">Expired</option>
                <option value="spoilage">Spoilage</option>
                <option value="preparation_mistakes">Preparation mistakes</option>
                <option value="damaged">Damaged</option>
                <option value="unsold">Unsold</option>
              </select>
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Reason
              <input
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5"
                maxLength={64}
                onChange={(event) => setReason(event.target.value)}
                placeholder="e.g. evening batch unsold"
                required
                value={reason}
              />
            </label>
          </div>
          {error && <p className="text-sm text-red-700" role="alert">{error}</p>}
          {saved && <p className="text-sm text-emerald-800" role="status">Waste record saved.</p>}
          <button
            className="rounded-lg bg-emerald-800 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 disabled:opacity-60"
            disabled={saving || !canManage}
            type="submit"
          >
            {saving ? 'Saving...' : 'Save waste record'}
          </button>
        </form>

        <form className="mt-5 space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm" onSubmit={handleObservationSubmit}>
          <div>
            <h3 className="font-semibold text-slate-900">Daily preparation observation</h3>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              For menu items, record portions prepared and discarded for the selected date. One observation per item per day.
            </p>
          </div>
          <label className="block text-sm font-medium text-slate-700">
            Menu item
            <input className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5" maxLength={160} onChange={(event) => setItemName(event.target.value)} required value={itemName} />
          </label>
          <div className="grid grid-cols-2 gap-4">
            <label className="block text-sm font-medium text-slate-700">
              Portions prepared
              <input className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5" min="0" onChange={(event) => setPreparedQuantity(event.target.value)} required step="0.0001" type="number" value={preparedQuantity} />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Portions discarded
              <input className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2.5" min="0" onChange={(event) => setDiscardedQuantity(event.target.value)} required step="0.0001" type="number" value={discardedQuantity} />
            </label>
          </div>
          <button className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60" disabled={saving} type="submit">
            Save daily observation
          </button>
        </form>
      </section>

      <section>
        <div className="bm-operation-toolbar flex flex-wrap items-end justify-between gap-3 p-4">
          <div>
            <h3 className="text-lg font-semibold text-slate-900">Observed waste · last 30 days</h3>
            {summary?.total_waste_cost !== undefined && summary.currency && (
              <p className="mt-1 text-sm font-medium text-slate-700">
                Estimated ingredient waste cost:{' '}
                <span className="font-semibold text-amber-800">
                  {formatMoney(summary.currency, summary.total_waste_cost)}
                </span>
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter waste by branch"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
              onChange={(event) =>
                setBranchSelection({ syncKey: branchScopeKey, value: event.target.value })
              }
              value={branchFilter}
            >
              <option value="all">All branches</option>
              {branches.map((branch) => (
                <option key={branch.id} value={branch.id}>
                  {branch.name}
                </option>
              ))}
            </select>
            <button className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-white disabled:opacity-60" disabled={saving} onClick={() => void loadPredictions()} type="button">
              {saving ? 'Evaluating...' : 'Build preparation suggestions'}
            </button>
          </div>
        </div>
        <p className="mt-2 text-sm text-slate-500">{startDate} through {endDate}</p>
        {summary?.by_category && summary.by_category.length > 0 && (
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            {summary.by_category.map((cat) => (
              <div className="rounded-xl border border-slate-200 bg-white px-4 py-3" key={cat.waste_category}>
                <p className="text-xs font-medium capitalize text-slate-500">
                  {cat.waste_category.replace(/_/g, ' ')}
                </p>
                <p className="mt-1 text-base font-semibold text-slate-900">
                  {summary.currency ? formatMoney(summary.currency, cat.waste_cost) : cat.waste_cost}
                </p>
                <p className="text-xs text-slate-500">
                  {cat.wasted_quantity} units · {cat.record_count} entries
                </p>
              </div>
            ))}
          </div>
        )}
        <div className="mt-5 overflow-x-auto rounded-2xl border border-slate-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
              <tr>
                <th className="px-5 py-3 font-medium">Item</th>
                <th className="px-5 py-3 font-medium">Observed quantity</th>
                <th className="px-5 py-3 font-medium">Records</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {summary?.items.map((item) => (
                <tr key={`${item.item_name}-${item.unit}`}>
                  <td className="px-5 py-4 font-medium text-slate-800">{item.item_name}</td>
                  <td className="px-5 py-4">{item.wasted_quantity} {item.unit}</td>
                  <td className="px-5 py-4">{item.record_count}</td>
                </tr>
              ))}
              {summary?.items.length === 0 && (
                <tr>
                  <td className="px-5 py-8 text-slate-500" colSpan={3}>
                    No waste records in this period.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {records.length > 0 && (
          <div className="mt-5 overflow-x-auto rounded-2xl border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-5 py-3 font-medium">Date</th>
                  <th className="px-5 py-3 font-medium">Branch</th>
                  <th className="px-5 py-3 font-medium">Item</th>
                  <th className="px-5 py-3 font-medium">Quantity</th>
                  <th className="px-5 py-3 font-medium">Reason</th>
                  <th className="px-5 py-3 font-medium">Est. cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.slice(0, 15).map((rec) => (
                  <tr key={rec.id}>
                    <td className="px-5 py-3 text-slate-600">{rec.business_date}</td>
                    <td className="px-5 py-3 text-slate-600">{rec.branch_name ?? 'Restaurant-wide'}</td>
                    <td className="px-5 py-3 font-medium text-slate-800">{rec.item_name}</td>
                    <td className="px-5 py-3">{rec.quantity} {rec.unit}</td>
                    <td className="px-5 py-3 text-slate-600">{rec.reason}</td>
                    <td className="px-5 py-3 font-medium text-slate-800">
                      {rec.estimated_cost !== null && summary?.currency
                        ? formatMoney(summary.currency, rec.estimated_cost)
                        : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {predictions && (
          <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5">
            <h3 className="font-semibold text-slate-900">Smart preparation suggestions</h3>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              Deterministic demand estimate adjusted by observed discarded-to-prepared ratio. Historical range is not a confidence interval.
            </p>
            <ul className="mt-3 divide-y divide-slate-100">
              {predictions.suggestions.map((suggestion) => (
                <li className="py-3 text-sm" key={`${suggestion.forecast_date}-${suggestion.item_name}`}>
                  <p className="font-medium text-slate-800">
                    {suggestion.forecast_date} · {suggestion.item_name}
                  </p>
                  {suggestion.status === 'ready' ? (
                    <p className="mt-1 text-slate-600">
                      Expected demand {suggestion.expected_demand}; prepare {suggestion.suggested_preparation_quantity}; estimated discards {suggestion.expected_discard_quantity}. Based on {suggestion.observation_days} recorded days.
                    </p>
                  ) : (
                    <p className="mt-1 text-amber-800">{suggestion.explanation}</p>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </section>
    </div>
  )
}

export default WastePage
