import { ClipboardList, Eye, Plus, RefreshCw } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getIngredients, getMenuProfitability } from '../../api/intelligenceApi'
import { getMenuCategories } from '../../api/menuCategoryApi'
import { getMenuItems } from '../../api/menuItemApi'
import type {
  Ingredient,
  MenuCategory,
  MenuItem,
  MenuProfitability,
  MenuProfitabilityItem,
} from '../../api/types'
import {
  DataTable,
  EmptyState,
  ErrorState,
  FilterDropdown,
  PageHeader,
  Pagination,
  PrimaryButton,
  SearchBar,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
} from '../../components/ui'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { TableSkeleton } from '../../components/Skeletons'
import { recentDateRange } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'
import MenuItemFormModal from './components/MenuItemFormModal'
import { formatDecimal, formatMoney, formatPercent } from './menuEngineering'

const PAGE_SIZE = 10

type RecipeSummaryRow = MenuItem & {
  yield_quantity?: string
  yield_unit?: string
  total_recipe_cost?: string | null
  cost_per_serving: string | null
  food_cost_percentage: string | null
  contribution_per_unit: string | null
  recipe_complete: boolean
}

function RecipesPage() {
  const { restaurant } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'
  const { startDate, endDate } = recentDateRange(30)

  const [menuItems, setMenuItems] = useState<MenuItem[]>([])
  const [categories, setCategories] = useState<MenuCategory[]>([])
  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [profitability, setProfitability] = useState<MenuProfitability | null>(null)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<'all' | 'costed' | 'missing'>('all')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [page, setPage] = useState(1)
  const [createOpen, setCreateOpen] = useState(false)
  const [toast, setToast] = useState<string | null>(null)

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [itemsList, categoryList, ingredientList, profData] = await Promise.all([
        getMenuItems(restaurant.id),
        getMenuCategories(restaurant.id),
        getIngredients(restaurant.id),
        getMenuProfitability(restaurant.id, startDate, endDate),
      ])
      setMenuItems(itemsList)
      setCategories(categoryList)
      setIngredients(ingredientList)
      setProfitability(profData)
      setError(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, startDate, endDate])

  useEffect(() => {
    let active = true
    Promise.all([
      getMenuItems(restaurant.id),
      getMenuCategories(restaurant.id),
      getIngredients(restaurant.id),
      getMenuProfitability(restaurant.id, startDate, endDate),
    ])
      .then(([itemsList, categoryList, ingredientList, profData]) => {
        if (active) {
          setMenuItems(itemsList)
          setCategories(categoryList)
          setIngredients(ingredientList)
          setProfitability(profData)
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
  }, [restaurant.id, startDate, endDate, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  const rows: RecipeSummaryRow[] = useMemo(() => {
    const profById = new Map<string, MenuProfitabilityItem>()
    for (const item of profitability?.items ?? []) {
      profById.set(item.menu_item_id, item)
    }
    return menuItems.map((item) => {
      const metrics = profById.get(item.id)
      const lineCount = item.recipe_line_count ?? 0
      return {
        ...item,
        yield_quantity: metrics?.yield_quantity ?? '1.0000',
        yield_unit: metrics?.yield_unit ?? 'portion',
        total_recipe_cost: metrics?.total_recipe_cost ?? null,
        cost_per_serving: metrics?.ingredient_cost_per_unit ?? null,
        food_cost_percentage: metrics?.food_cost_percentage ?? null,
        contribution_per_unit: metrics?.contribution_per_unit ?? null,
        recipe_complete: metrics?.recipe_complete ?? lineCount > 0,
      }
    })
  }, [menuItems, profitability])

  const costedCount = useMemo(() => rows.filter((item) => item.recipe_complete).length, [rows])
  const missingCount = rows.length - costedCount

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

  const filteredRows = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return rows.filter((item) => {
      if (statusFilter === 'costed' && !item.recipe_complete) return false
      if (statusFilter === 'missing' && item.recipe_complete) return false
      if (categoryFilter === 'uncategorized' && item.category_id !== null) return false
      if (
        categoryFilter !== 'all' &&
        categoryFilter !== 'uncategorized' &&
        item.category_id !== categoryFilter
      ) {
        return false
      }
      if (!query) return true
      return (
        item.name.toLowerCase().includes(query) ||
        (item.category_name ?? 'uncategorized').toLowerCase().includes(query)
      )
    })
  }, [rows, searchQuery, statusFilter, categoryFilter])

  const pageCount = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const pagedRows = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredRows.slice(start, start + PAGE_SIZE)
  }, [filteredRows, currentPage])

  const columns: Array<DataTableColumn<RecipeSummaryRow>> = [
    {
      key: 'name',
      header: 'Menu item',
      render: (item) => (
        <div className="space-y-0.5">
          <Link
            className="font-semibold text-bm-text transition hover:text-bm-blue-700"
            to={`/menu-items/${item.id}`}
          >
            {item.name}
          </Link>
          <p className="text-xs text-bm-muted">{item.category_name ?? 'Uncategorized'}</p>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Recipe status',
      render: (item) =>
        item.recipe_complete ? (
          <StatusBadge tone="success">
            {item.recipe_line_count ?? 1}{' '}
            {(item.recipe_line_count ?? 1) === 1 ? 'ingredient' : 'ingredients'}
          </StatusBadge>
        ) : (
          <StatusBadge tone="warning">Missing recipe</StatusBadge>
        ),
    },
    {
      key: 'yield',
      header: 'Yield',
      render: (item) => (
        <span className="text-sm text-bm-text">
          {formatDecimal(item.yield_quantity)} {item.yield_unit}
        </span>
      ),
    },
    {
      key: 'cost_per_serving',
      header: 'Cost / serving',
      render: (item) =>
        item.cost_per_serving !== null ? (
          <span className="font-medium text-bm-text">
            {formatMoney(restaurant.currency, item.cost_per_serving)}
          </span>
        ) : (
          <span className="text-xs text-bm-muted">Uncosted</span>
        ),
    },
    {
      key: 'selling_price',
      header: 'Selling price',
      render: (item) => formatMoney(restaurant.currency, item.selling_price),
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
      key: 'actions',
      header: 'Actions',
      render: (item) => (
        <Link
          className="inline-flex min-h-8 items-center gap-1.5 rounded-lg border border-bm-border bg-white px-3 py-1 text-xs font-semibold text-bm-blue-700 transition hover:bg-bm-canvas"
          to={`/menu-items/${item.id}`}
        >
          <Eye aria-hidden="true" size={14} />
          {canManage ? 'Manage recipe' : 'View recipe'}
        </Link>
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
              to="/ingredients"
            >
              Manage ingredients
            </Link>
            <SecondaryButton disabled={loading} onClick={() => void refreshData()}>
              <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={15} />
              {loading ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
            {canManage && (
              <PrimaryButton onClick={() => setCreateOpen(true)}>
                <Plus aria-hidden="true" size={16} />
                Add menu item
              </PrimaryButton>
            )}
          </>
        }
        description="Review recipe completeness, batch yields, and serving costs across every menu item. Open an item to link, edit, or remove recipe ingredients."
        eyebrow={`${restaurant.name} · Recipe costing`}
        title="Recipes"
      />

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      <StaggerContainer className="grid gap-4 sm:grid-cols-3">
        <StaggerItem>
          <StatCard
            detail="Configured restaurant menu items"
            icon={<ClipboardList aria-hidden="true" size={18} />}
            label="Total menu items"
            value={rows.length}
          />
        </StaggerItem>
        <StaggerItem>
          <StatCard
            detail="Items with at least one linked ingredient"
            label="Costed recipes"
            tone="success"
            value={costedCount}
          />
        </StaggerItem>
        <StaggerItem>
          <StatCard
            detail="Items still requiring recipe ingredients"
            label="Missing recipes"
            tone={missingCount > 0 ? 'warning' : 'default'}
            value={missingCount}
          />
        </StaggerItem>
      </StaggerContainer>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="w-full sm:max-w-xs">
          <SearchBar
            label="Search recipes"
            onChange={(value) => {
              setSearchQuery(value)
              setPage(1)
            }}
            placeholder="Search menu item or category..."
            value={searchQuery}
          />
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <FilterDropdown
            label="Recipe status"
            onChange={(value) => {
              setStatusFilter(value as 'all' | 'costed' | 'missing')
              setPage(1)
            }}
            options={[
              { value: 'all', label: 'All items' },
              { value: 'costed', label: 'Costed recipes' },
              { value: 'missing', label: 'Missing recipes' },
            ]}
            value={statusFilter}
          />
          <FilterDropdown
            label="Category"
            onChange={(value) => {
              setCategoryFilter(value)
              setPage(1)
            }}
            options={categoryFilterOptions}
            value={categoryFilter}
          />
        </div>
      </div>

      {loading && rows.length === 0 ? (
        <TableSkeleton columns={5} label="Loading recipes..." rows={5} />
      ) : error ? (
        <ErrorState message={error} onRetry={handleRetry} title="Could not load recipes" />
      ) : rows.length === 0 ? (
        <EmptyState
          description="Create menu items and ingredients before configuring recipes."
          icon={ClipboardList}
          title="No menu items yet"
        />
      ) : filteredRows.length === 0 ? (
        <EmptyState
          action={
            <SecondaryButton
              onClick={() => {
                setSearchQuery('')
                setStatusFilter('all')
                setCategoryFilter('all')
                setPage(1)
              }}
            >
              Clear filters
            </SecondaryButton>
          }
          description="No recipes match your current search or filters."
          title="No matching recipes"
        />
      ) : (
        <>
          <DataTable columns={columns} getRowKey={(item) => item.id} rows={pagedRows} />
          <Pagination
            onPageChange={setPage}
            page={currentPage}
            pageSize={PAGE_SIZE}
            totalItems={filteredRows.length}
          />
        </>
      )}

      <MenuItemFormModal
        categories={categories}
        currency={restaurant.currency}
        ingredients={ingredients}
        mode="create"
        onClose={() => setCreateOpen(false)}
        onSaved={async (saved) => {
          setCreateOpen(false)
          await refreshData()
          setToast(`Created menu item "${saved.name}".`)
        }}
        open={createOpen}
        restaurantId={restaurant.id}
        restaurantName={restaurant.name}
      />
    </div>
  )
}

export default RecipesPage
