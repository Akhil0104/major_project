import { Award, CircleDollarSign, RefreshCw, TrendingUp } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { getApiErrorMessage } from '../../api/client'
import { getMenuProfitability } from '../../api/intelligenceApi'
import { getMenuCategories } from '../../api/menuCategoryApi'
import type {
  MenuCategory,
  MenuEngineeringQuadrant,
  MenuProfitability,
  MenuProfitabilityItem,
} from '../../api/types'
import {
  DataTable,
  DateRangeSelector,
  EmptyState,
  ErrorState,
  FilterDropdown,
  PageHeader,
  SearchBar,
  SecondaryButton,
  StatCard,
  StatusBadge,
  type DataTableColumn,
  type DateRangePreset,
} from '../../components/ui'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { ChartSkeleton, KpiCardSkeleton } from '../../components/Skeletons'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'
import {
  QUADRANT_META,
  formatDecimal,
  formatMoney,
  formatPercent,
  getQuadrantMeta,
} from './menuEngineering'

type SortField =
  | 'rank'
  | 'estimated_contribution'
  | 'contribution_per_unit'
  | 'units_sold'
  | 'food_cost_percentage'

const ENGINEERING_QUADRANTS: MenuEngineeringQuadrant[] = [
  'star',
  'plowhorse',
  'puzzle',
  'dog',
]

function MenuProfitabilityPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { restaurant, branches, selectedBranchId, dateRangePreset, setDateRangePreset } =
    useWorkspace()
  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const preset = setDateRangePreset ? dateRangePreset : localPreset
  const setPreset = setDateRangePreset ?? setLocalPreset
  const { current } = useMemo(() => dashboardDateRanges(preset), [preset])

  const branchScopeKey = `${restaurant.id}:${selectedBranchId ?? ''}`
  const [branchSelection, setBranchSelection] = useState<{ syncKey: string; value: string }>({
    syncKey: branchScopeKey,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchSelection.syncKey === branchScopeKey
      ? branchSelection.value
      : selectedBranchId || 'all'
  const activeBranchId = branchFilter !== 'all' ? branchFilter : undefined

  const [profitability, setProfitability] = useState<MenuProfitability | null>(null)
  const [categories, setCategories] = useState<MenuCategory[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const [searchQuery, setSearchQuery] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [quadrantFilter, setQuadrantFilter] = useState('all')
  const [sortBy, setSortBy] = useState<SortField>('rank')

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [profData, categoryList] = await Promise.all([
        activeBranchId
          ? getMenuProfitability(restaurant.id, current.startDate, current.endDate, {
              branch_id: activeBranchId,
            })
          : getMenuProfitability(restaurant.id, current.startDate, current.endDate),
        getMenuCategories(restaurant.id).catch(() => [] as MenuCategory[]),
      ])
      setProfitability(profData)
      setCategories(categoryList)
      setError(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, current.startDate, current.endDate, activeBranchId])

  useEffect(() => {
    let active = true
    Promise.all([
      activeBranchId
        ? getMenuProfitability(restaurant.id, current.startDate, current.endDate, {
            branch_id: activeBranchId,
          })
        : getMenuProfitability(restaurant.id, current.startDate, current.endDate),
      getMenuCategories(restaurant.id).catch(() => [] as MenuCategory[]),
    ])
      .then(([profData, categoryList]) => {
        if (active) {
          setProfitability(profData)
          setCategories(categoryList)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setProfitability(null)
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, current.startDate, current.endDate, activeBranchId, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  const categoryFilterOptions = useMemo(
    () => [
      { value: 'all', label: 'All categories' },
      { value: 'uncategorized', label: 'Uncategorized' },
      ...categories.map((category) => ({
        value: category.id,
        label: category.is_active ? category.name : `${category.name} (inactive)`,
      })),
    ],
    [categories],
  )

  const filteredItems = useMemo(() => {
    const base = profitability?.items ?? []
    const query = searchQuery.trim().toLowerCase()

    const matching = base.filter((item) => {
      if (categoryFilter === 'uncategorized' && item.category_id !== null) return false
      if (
        categoryFilter !== 'all' &&
        categoryFilter !== 'uncategorized' &&
        item.category_id !== categoryFilter
      ) {
        return false
      }
      if (quadrantFilter !== 'all' && item.menu_engineering_quadrant !== quadrantFilter) {
        return false
      }
      if (!query) return true
      return (
        item.name.toLowerCase().includes(query) ||
        (item.category_name ?? 'uncategorized').toLowerCase().includes(query)
      )
    })

    return [...matching].sort((left, right) => {
      if (sortBy === 'rank') {
        const lRank = left.profitability_rank ?? Number.MAX_SAFE_INTEGER
        const rRank = right.profitability_rank ?? Number.MAX_SAFE_INTEGER
        if (lRank !== rRank) return lRank - rRank
        return left.name.localeCompare(right.name)
      }
      if (sortBy === 'estimated_contribution') {
        const lVal = left.estimated_contribution !== null ? Number(left.estimated_contribution) : -Infinity
        const rVal = right.estimated_contribution !== null ? Number(right.estimated_contribution) : -Infinity
        return rVal - lVal
      }
      if (sortBy === 'contribution_per_unit') {
        const lVal = left.contribution_per_unit !== null ? Number(left.contribution_per_unit) : -Infinity
        const rVal = right.contribution_per_unit !== null ? Number(right.contribution_per_unit) : -Infinity
        return rVal - lVal
      }
      if (sortBy === 'units_sold') {
        return Number(right.units_sold) - Number(left.units_sold)
      }
      const lPct = left.food_cost_percentage !== null ? Number(left.food_cost_percentage) : Infinity
      const rPct = right.food_cost_percentage !== null ? Number(right.food_cost_percentage) : Infinity
      return lPct - rPct
    })
  }, [profitability, searchQuery, categoryFilter, quadrantFilter, sortBy])

  const chartData = useMemo(() => {
    return (profitability?.items ?? [])
      .filter((item) => item.recipe_complete && item.estimated_contribution !== null)
      .sort(
        (left, right) =>
          Number(right.estimated_contribution ?? 0) - Number(left.estimated_contribution ?? 0),
      )
      .slice(0, 6)
      .reverse()
      .map((item) => ({
        name: item.name,
        contribution: Number(item.estimated_contribution ?? 0),
        unitsSold: Number(item.units_sold ?? 0),
        quadrantLabel: item.menu_engineering_quadrant
          ? getQuadrantMeta(item.menu_engineering_quadrant).label
          : 'Unclassified',
        marginPerUnit: item.contribution_per_unit ?? '0',
      }))
  }, [profitability])

  const columns: Array<DataTableColumn<MenuProfitabilityItem>> = [
    {
      key: 'rank',
      header: 'Rank',
      render: (item) =>
        item.profitability_rank !== null && item.profitability_rank !== undefined ? (
          <span className="font-mono text-xs font-semibold text-bm-text">
            #{item.profitability_rank}
          </span>
        ) : (
          <span className="text-xs text-bm-muted">—</span>
        ),
    },
    {
      key: 'name',
      header: 'Menu item',
      render: (item) => (
        <div className="space-y-0.5">
          <Link
            className="font-semibold text-bm-text transition hover:text-bm-blue-700"
            to={`/menu-items/${item.menu_item_id}`}
          >
            {item.name}
          </Link>
          <p className="text-xs text-bm-muted">{item.category_name ?? 'Uncategorized'}</p>
        </div>
      ),
    },
    {
      key: 'quadrant',
      header: 'Quadrant',
      render: (item) => {
        const meta = getQuadrantMeta(item.menu_engineering_quadrant)
        return <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
      },
    },
    {
      key: 'price',
      header: 'Price',
      render: (item) => formatMoney(restaurant.currency, item.selling_price),
    },
    {
      key: 'cost_per_unit',
      header: 'Cost / serving',
      render: (item) =>
        item.ingredient_cost_per_unit !== null ? (
          <div>
            <span className="font-medium text-bm-text">
              {formatMoney(restaurant.currency, item.ingredient_cost_per_unit)}
            </span>
            {item.yield_quantity && Number(item.yield_quantity) !== 1 && (
              <p className="text-[11px] text-bm-muted">
                Batch: {formatMoney(restaurant.currency, item.total_recipe_cost)} ÷{' '}
                {formatDecimal(item.yield_quantity)} {item.yield_unit}
              </p>
            )}
          </div>
        ) : (
          <Link
            className="text-xs font-semibold text-bm-warning hover:underline"
            to={`/menu-items/${item.menu_item_id}`}
          >
            Missing recipe
          </Link>
        ),
    },
    {
      key: 'food_cost_pct',
      header: 'Food cost %',
      render: (item) =>
        item.food_cost_percentage !== null
          ? formatPercent(item.food_cost_percentage)
          : 'Unavailable',
    },
    {
      key: 'contribution_unit',
      header: 'Contrib / unit',
      render: (item) =>
        item.contribution_per_unit !== null
          ? formatMoney(restaurant.currency, item.contribution_per_unit)
          : 'Unavailable',
    },
    {
      key: 'units_sold',
      header: 'Units sold',
      render: (item) => formatDecimal(item.units_sold),
    },
    {
      key: 'estimated_contribution',
      header: 'Est. contribution',
      render: (item) =>
        item.estimated_contribution !== null ? (
          <span className="font-semibold text-bm-text">
            {formatMoney(restaurant.currency, item.estimated_contribution)}
          </span>
        ) : (
          <span className="text-xs text-bm-muted">Unavailable</span>
        ),
    },
  ]

  const uncostedCount = profitability?.quadrant_counts?.uncosted ?? 0

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          actions={
            <>
              <DateRangeSelector onChange={setPreset} value={preset} />
              <SecondaryButton disabled={loading} onClick={() => void refreshData()}>
                <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={15} />
                {loading ? 'Refreshing...' : 'Refresh'}
              </SecondaryButton>
            </>
          }
          description={`Recipe-costed item pricing, contribution margins, and Menu Engineering classification (${current.startDate} through ${current.endDate}).`}
          eyebrow={`${restaurant.name} · Business intelligence`}
          title="Menu Profitability"
        />
      )}

      {profitability && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-xs leading-5 text-bm-muted">
          <span className="font-semibold text-bm-text">Cost & margin note:</span>{' '}
          {profitability.cost_basis} Contribution margins reflect selling price minus direct recipe ingredient cost and exclude labor and fixed overhead.
        </div>
      )}

      {loading && !profitability ? (
        <div
          aria-label="Calculating menu profitability and engineering quadrants..."
          className="space-y-6"
          role="status"
        >
          <span className="sr-only">
            Calculating menu profitability and engineering quadrants...
          </span>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
          </div>
          <ChartSkeleton heightClass="h-64" />
        </div>
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={handleRetry}
          title="Could not load menu profitability"
        />
      ) : !profitability || profitability.items.length === 0 ? (
        <EmptyState
          action={
            restaurant.role === 'analyst' ? undefined : (
              <Link
                className="inline-flex items-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-bm-navy-900"
                to="/menu"
              >
                Go to Menu Management
              </Link>
            )
          }
          description="Create menu items, link recipe ingredients, and record sales to analyze menu profitability."
          icon={CircleDollarSign}
          title="No menu items to analyze"
        />
      ) : (
        <>
          <StaggerContainer className="bm-bento-grid grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StaggerItem>
              <StatCard
                detail={`${formatDecimal(profitability.total_units_sold ?? '0')} total units sold`}
                icon={<CircleDollarSign aria-hidden="true" size={18} />}
                label="Menu sales revenue"
                value={formatMoney(restaurant.currency, profitability.total_sales_revenue ?? '0')}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                detail="Weighted average food contribution margin across costed items"
                icon={<TrendingUp aria-hidden="true" size={18} />}
                label="Avg contribution / unit"
                value={
                  profitability.average_contribution_per_unit !== null &&
                  profitability.average_contribution_per_unit !== undefined
                    ? formatMoney(restaurant.currency, profitability.average_contribution_per_unit)
                    : 'Unavailable'
                }
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                detail="70% average popularity threshold for Menu Engineering"
                icon={<Award aria-hidden="true" size={18} />}
                label="Popularity benchmark"
                value={
                  profitability.popularity_threshold_units !== null &&
                  profitability.popularity_threshold_units !== undefined
                    ? `${formatDecimal(profitability.popularity_threshold_units)} units`
                    : 'Unavailable'
                }
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                detail="Menu items missing linked recipe ingredients"
                label="Uncosted items"
                tone={uncostedCount > 0 ? 'warning' : 'success'}
                value={uncostedCount}
              />
            </StaggerItem>
          </StaggerContainer>

          <section aria-labelledby="menu-engineering-heading" className="space-y-4">
            <div>
              <h3 className="text-lg font-semibold text-bm-text" id="menu-engineering-heading">
                Menu Engineering matrix
              </h3>
              <p className="mt-1 text-sm text-bm-muted">
                Items with complete recipes are classified by contribution margin vs. popularity. Select a quadrant card to filter the ranking table below.
              </p>
            </div>
            <div className="bm-bento-grid grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {ENGINEERING_QUADRANTS.map((quadrant) => {
                const meta = QUADRANT_META[quadrant]
                const count = profitability.quadrant_counts?.[quadrant] ?? 0
                const selected = quadrantFilter === quadrant
                return (
                  <button
                    key={quadrant}
                    className={`bm-bento-card rounded-xl border p-4 text-left transition ${
                      selected
                        ? 'border-bm-blue-600 bg-bm-blue-100/30 ring-2 ring-bm-blue-100'
                        : 'border-bm-border bg-white shadow-bm-card hover:border-bm-blue-200'
                    }`}
                    onClick={() =>
                      setQuadrantFilter((currentFilter) =>
                        currentFilter === quadrant ? 'all' : quadrant,
                      )
                    }
                    type="button"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <StatusBadge tone={meta.tone}>{meta.pluralLabel}</StatusBadge>
                      <span className="text-2xl font-semibold text-bm-text">{count}</span>
                    </div>
                    <p className="mt-2.5 text-xs leading-5 text-bm-muted">{meta.guidance}</p>
                  </button>
                )
              })}
            </div>
          </section>

          {chartData.length > 0 && (
            <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
              <div className="mb-4">
                <h3 className="text-base font-semibold text-bm-text">
                  Top contributors ({restaurant.currency})
                </h3>
                <p className="mt-1 text-xs text-bm-muted">
                  Estimated period food contribution (sales revenue minus recipe ingredient cost).
                </p>
              </div>
              <div aria-label="Menu profitability contribution chart" className="h-64 w-full" role="img">
                <ResponsiveContainer height="100%" width="100%">
                  <BarChart data={chartData} layout="vertical" margin={{ top: 4, right: 20, bottom: 4, left: 8 }}>
                    <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" horizontal={false} />
                    <XAxis
                      axisLine={false}
                      tick={{ fill: '#64748b', fontSize: 11 }}
                      tickLine={false}
                      type="number"
                    />
                    <YAxis
                      axisLine={false}
                      dataKey="name"
                      tick={{ fill: '#475569', fontSize: 11 }}
                      tickLine={false}
                      type="category"
                      width={130}
                    />
                    <Tooltip
                      contentStyle={{ border: '1px solid #e2e8f0', borderRadius: 12, fontSize: 12 }}
                      formatter={(value, _name, item) => {
                        const row = item?.payload as
                          | { quadrantLabel?: string; unitsSold?: number; marginPerUnit?: string }
                          | undefined
                        const metaText = row
                          ? ` (${row.quadrantLabel ?? ''} · ${row.unitsSold ?? 0} sold · ${formatMoney(restaurant.currency, row.marginPerUnit ?? '0')}/unit)`
                          : ''
                        return [
                          `${formatMoney(restaurant.currency, String(value ?? 0))}${metaText}`,
                          'Est. contribution',
                        ]
                      }}
                    />
                    <Bar
                      animationDuration={450}
                      dataKey="contribution"
                      fill="#2563eb"
                      radius={[0, 6, 6, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}

          <section className="space-y-4">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div className="w-full sm:max-w-xs">
                <SearchBar
                  label="Search menu profitability"
                  onChange={setSearchQuery}
                  placeholder="Search item or category..."
                  value={searchQuery}
                />
              </div>
              <div className="flex flex-wrap items-end gap-3">
                {(branches ?? []).length > 0 && (
                  <FilterDropdown
                    label="Branch"
                    onChange={(value) =>
                      setBranchSelection({ syncKey: branchScopeKey, value })
                    }
                    options={[
                      { value: 'all', label: 'All branches' },
                      ...(branches ?? []).map((branch) => ({
                        value: branch.id,
                        label: branch.is_active ? branch.name : `${branch.name} (inactive)`,
                      })),
                    ]}
                    value={branchFilter}
                  />
                )}
                <FilterDropdown
                  label="Category"
                  onChange={setCategoryFilter}
                  options={categoryFilterOptions}
                  value={categoryFilter}
                />
                <FilterDropdown
                  label="Quadrant"
                  onChange={setQuadrantFilter}
                  options={[
                    { value: 'all', label: 'All quadrants' },
                    { value: 'star', label: 'Stars' },
                    { value: 'plowhorse', label: 'Plowhorses' },
                    { value: 'puzzle', label: 'Puzzles' },
                    { value: 'dog', label: 'Dogs' },
                    { value: 'uncosted', label: 'Uncosted' },
                    { value: 'unclassified', label: 'Unclassified' },
                  ]}
                  value={quadrantFilter}
                />
                <FilterDropdown
                  label="Sort by"
                  onChange={(value) => setSortBy(value as SortField)}
                  options={[
                    { value: 'rank', label: 'Profitability rank' },
                    { value: 'estimated_contribution', label: 'Est. contribution (high → low)' },
                    { value: 'contribution_per_unit', label: 'Contribution / unit' },
                    { value: 'units_sold', label: 'Units sold' },
                    { value: 'food_cost_percentage', label: 'Lowest food cost %' },
                  ]}
                  value={sortBy}
                />
              </div>
            </div>

            {filteredItems.length === 0 ? (
              <EmptyState
                action={
                  <SecondaryButton
                    onClick={() => {
                      setSearchQuery('')
                      setCategoryFilter('all')
                      setQuadrantFilter('all')
                    }}
                  >
                    Clear filters
                  </SecondaryButton>
                }
                description="No menu items match the selected profitability filters."
                title="No matching menu items"
              />
            ) : (
              <DataTable
                columns={columns}
                getRowKey={(item) => item.menu_item_id}
                rows={filteredItems}
              />
            )}
          </section>
        </>
      )}
    </div>
  )
}

export default MenuProfitabilityPage
