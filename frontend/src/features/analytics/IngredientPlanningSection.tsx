import { useEffect, useMemo, useState } from 'react'
import { getApiErrorMessage } from '../../api/client'
import { getIngredientPlan, getIngredients } from '../../api/intelligenceApi'
import { getBranchInventory } from '../../api/inventoryApi'
import type { BranchStockItem, Ingredient, IngredientPlan } from '../../api/types'
import { EmptyState, ErrorState, StatCard, StatusBadge } from '../../components/ui'
import { TableSkeleton } from '../../components/Skeletons'
import { formatDecimal } from '../menu/menuEngineering'
import { useWorkspace } from '../workspace/useWorkspace'

export function IngredientPlanningSection() {
  const { restaurant, branches, selectedBranchId } = useWorkspace()
  const activeBranchId = useMemo(
    () => branches.find((b) => b.id === selectedBranchId && b.is_active)?.id ?? undefined,
    [branches, selectedBranchId],
  )

  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [branchStock, setBranchStock] = useState<BranchStockItem[]>([])
  const [plan, setPlan] = useState<IngredientPlan | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    Promise.all([
      getIngredients(restaurant.id),
      getIngredientPlan(restaurant.id, activeBranchId).catch(() => null),
      activeBranchId
        ? getBranchInventory(restaurant.id, { branch_id: activeBranchId })
            .then((res) => res.items)
            .catch(() => [] as BranchStockItem[])
        : Promise.resolve([] as BranchStockItem[]),
    ])
      .then(([ingredientList, latestPlan, stockList]) => {
        if (!active) return
        setIngredients(Array.isArray(ingredientList) ? ingredientList : [])
        setPlan(latestPlan)
        setBranchStock(Array.isArray(stockList) ? stockList : [])
        setError(null)
      })
      .catch((requestError) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, activeBranchId])

  const lowStockItems = useMemo(() => {
    if (branchStock.length > 0) {
      return branchStock.filter((row) => row.is_low_stock)
    }
    return []
  }, [branchStock])

  if (loading) {
    return <TableSkeleton columns={4} label="Loading ingredient planning..." rows={4} />
  }

  if (error) {
    return <ErrorState message={error} title="Could not load ingredient planning" />
  }

  if (ingredients.length === 0 && !plan) {
    return (
      <EmptyState
        description={`No ingredient stock or consumption records exist for ${restaurant.name} yet. Add ingredients and historical sales/inventory data to enable planning.`}
        title="Insufficient ingredient data"
      />
    )
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          detail={`Tracked in ${restaurant.name}`}
          label="Tracked ingredients"
          value={ingredients.length}
        />
        <StatCard
          detail={activeBranchId ? 'Below branch reorder threshold' : 'Select a branch for branch-level alerts'}
          label="Low-stock alerts"
          tone={lowStockItems.length > 0 ? 'warning' : 'success'}
          value={lowStockItems.length}
        />
        <StatCard
          detail={plan ? `${plan.horizon_days}-day forecast horizon` : 'Run a demand forecast first'}
          label="Reorder suggestions"
          value={
            plan
              ? plan.items.filter((item) => Number(item.suggested_purchase_quantity) > 0).length
              : 0
          }
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
          <h2 className="text-base font-semibold text-bm-text">Current stock &amp; low-stock watch</h2>
          <p className="mt-1 text-xs text-bm-muted">
            Real PostgreSQL stock balances for {restaurant.name}.
          </p>
          {ingredients.length === 0 ? (
            <p className="mt-4 text-sm text-bm-muted">No ingredients recorded yet.</p>
          ) : (
            <ul className="mt-4 divide-y divide-slate-100 text-sm">
              {ingredients.slice(0, 15).map((item) => {
                const branchRow = branchStock.find((row) => row.ingredient_id === item.id)
                const stockQty = branchRow ? branchRow.current_stock : item.current_stock
                return (
                  <li className="flex items-center justify-between gap-3 py-2.5" key={item.id}>
                    <span className="font-medium text-bm-text">{item.name}</span>
                    <div className="flex items-center gap-2">
                      {branchRow?.is_low_stock && <StatusBadge tone="warning">Low stock</StatusBadge>}
                      <span className="text-xs font-semibold text-bm-text">
                        {formatDecimal(stockQty)} {item.unit}
                      </span>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </section>

        <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
          <h2 className="text-base font-semibold text-bm-text">Forecasted consumption &amp; reorder plan</h2>
          <p className="mt-1 text-xs text-bm-muted">
            Derived strictly from saved demand forecasts and recipe mappings.
          </p>
          {!plan || plan.items.length === 0 ? (
            <p className="mt-4 text-sm text-bm-muted">
              Insufficient forecast or recipe consumption data. Run a forecast in the Demand Forecasting tab to compute reorder suggestions.
            </p>
          ) : (
            <ul className="mt-4 divide-y divide-slate-100 text-sm">
              {plan.items.map((item) => (
                <li className="flex flex-wrap items-center justify-between gap-2 py-2.5" key={item.ingredient_id}>
                  <span className="font-medium text-bm-text">{item.name}</span>
                  <span className="text-xs text-bm-muted">
                    Need {formatDecimal(item.forecast_requirement)} {item.unit} · Stock{' '}
                    {formatDecimal(item.current_stock)} {item.unit}
                  </span>
                  <StatusBadge
                    tone={Number(item.suggested_purchase_quantity) > 0 ? 'warning' : 'success'}
                  >
                    Reorder {formatDecimal(item.suggested_purchase_quantity)} {item.unit}
                  </StatusBadge>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
