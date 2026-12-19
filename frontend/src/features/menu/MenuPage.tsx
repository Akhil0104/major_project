import { Eye, FolderTree, Pencil, Plus, RefreshCw, Utensils } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import {
  createIngredient,
  getIngredientPlan,
  getIngredients,
  getMenuProfitability,
} from '../../api/intelligenceApi'
import { getMenuCategories, updateMenuCategory } from '../../api/menuCategoryApi'
import { createMenuItemRecord, getMenuItems } from '../../api/menuItemApi'
import type {
  Ingredient,
  IngredientPlan,
  MenuCategory,
  MenuItem,
  MenuProfitability,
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
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
} from '../../components/ui'
import { TableSkeleton } from '../../components/Skeletons'
import { recentDateRange } from '../shared/dateRange'
import { formatRestaurantTimestamp } from '../workspace/restaurantValidation'
import { useWorkspace } from '../workspace/useWorkspace'
import CategoryFormModal from './components/CategoryFormModal'
import MenuItemFormModal from './components/MenuItemFormModal'
import { formatPercent, getQuadrantMeta } from './menuEngineering'

type RecipeDraft = { ingredient_id: string; quantity: string }

const PAGE_SIZE = 10

function MenuPage() {
  const { restaurant, selectedBranch } = useWorkspace()
  const canManageMenu = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [menuItems, setMenuItems] = useState<MenuItem[]>([])
  const [categories, setCategories] = useState<MenuCategory[]>([])
  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [profitability, setProfitability] = useState<MenuProfitability | null>(null)
  const [plan, setPlan] = useState<IngredientPlan | null>(null)

  const [catalogLoading, setCatalogLoading] = useState(true)
  const [catalogError, setCatalogError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const [searchQuery, setSearchQuery] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [page, setPage] = useState(1)
  const [modalMode, setModalMode] = useState<'create' | 'edit' | null>(null)
  const [editingItem, setEditingItem] = useState<MenuItem | null>(null)
  const [categoryModalMode, setCategoryModalMode] = useState<'create' | 'edit' | null>(null)
  const [editingCategory, setEditingCategory] = useState<MenuCategory | null>(null)
  const [togglingCategoryId, setTogglingCategoryId] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  const [ingredientName, setIngredientName] = useState('')
  const [ingredientUnit, setIngredientUnit] = useState('')
  const [ingredientCost, setIngredientCost] = useState('')
  const [stock, setStock] = useState('')
  const [menuName, setMenuName] = useState('')
  const [sellingPrice, setSellingPrice] = useState('')
  const [quickCategoryId, setQuickCategoryId] = useState('')
  const [recipe, setRecipe] = useState<RecipeDraft[]>([])
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const { startDate, endDate } = recentDateRange(30)

  const refreshPageData = useCallback(async () => {
    setCatalogLoading(true)
    setCatalogError(null)
    try {
      const [itemsList, categoryList, availableIngredients, menuData] = await Promise.all([
        getMenuItems(restaurant.id),
        getMenuCategories(restaurant.id),
        getIngredients(restaurant.id),
        getMenuProfitability(restaurant.id, startDate, endDate),
      ])
      setMenuItems(itemsList)
      setCategories(categoryList)
      setIngredients(availableIngredients)
      setProfitability(menuData)
      setCatalogError(null)
    } catch (requestError) {
      setCatalogError(getApiErrorMessage(requestError))
    } finally {
      setCatalogLoading(false)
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
      .then(([itemsList, categoryList, availableIngredients, menuData]) => {
        if (active) {
          setMenuItems(itemsList)
          setCategories(categoryList)
          setIngredients(availableIngredients)
          setProfitability(menuData)
          setCatalogError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setCatalogError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setCatalogLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, startDate, endDate, reloadToken])

  function handleRetry() {
    setCatalogLoading(true)
    setCatalogError(null)
    setReloadToken((value) => value + 1)
  }

  const activeCategories = useMemo(
    () => categories.filter((category) => category.is_active),
    [categories],
  )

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

  const filteredMenuItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return menuItems.filter((item) => {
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
  }, [menuItems, searchQuery, categoryFilter])

  const pageCount = Math.max(1, Math.ceil(filteredMenuItems.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const pagedMenuItems = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredMenuItems.slice(start, start + PAGE_SIZE)
  }, [filteredMenuItems, currentPage])

  function clearCatalogFilters() {
    setSearchQuery('')
    setCategoryFilter('all')
    setPage(1)
  }

  async function handleModalSaved(saved: MenuItem) {
    const wasEdit = modalMode === 'edit'
    await refreshPageData()
    setToast(wasEdit ? `Updated menu item "${saved.name}".` : `Created menu item "${saved.name}".`)
  }

  async function handleCategorySaved(saved: MenuCategory) {
    const wasEdit = categoryModalMode === 'edit'
    await refreshPageData()
    setToast(wasEdit ? `Updated category "${saved.name}".` : `Created category "${saved.name}".`)
  }

  async function handleToggleCategoryActive(category: MenuCategory) {
    if (!canManageMenu || togglingCategoryId) return
    setTogglingCategoryId(category.id)
    try {
      const updated = await updateMenuCategory(restaurant.id, category.id, {
        is_active: !category.is_active,
      })
      await refreshPageData()
      setToast(
        updated.is_active
          ? `Activated category "${updated.name}".`
          : `Deactivated category "${updated.name}".`,
      )
    } catch (requestError) {
      setCatalogError(getApiErrorMessage(requestError))
    } finally {
      setTogglingCategoryId(null)
    }
  }

  async function handleIngredientSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await createIngredient(restaurant.id, {
        name: ingredientName,
        unit: ingredientUnit,
        unit_cost: ingredientCost,
        current_stock: stock,
      })
      setIngredientName('')
      setIngredientUnit('')
      setIngredientCost('')
      setStock('')
      setMessage('Ingredient and starting stock saved.')
      await refreshPageData()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function handleMenuSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await createMenuItemRecord(restaurant.id, {
        name: menuName,
        selling_price: sellingPrice,
        category_id: quickCategoryId || null,
        recipe: recipe.map((line) => ({
          ingredient_id: line.ingredient_id,
          quantity: line.quantity,
        })),
      })
      setMenuName('')
      setSellingPrice('')
      setQuickCategoryId('')
      setRecipe([])
      setMessage('Menu item and recipe saved.')
      await refreshPageData()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function loadPlan() {
    setBusy(true)
    setError(null)
    try {
      setPlan(await getIngredientPlan(restaurant.id))
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
      setPlan(null)
    } finally {
      setBusy(false)
    }
  }

  const catalogColumns: Array<DataTableColumn<MenuItem>> = [
    {
      key: 'name',
      header: 'Menu item',
      render: (item) => (
        <div className="flex items-center gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
            <Utensils aria-hidden="true" size={17} />
          </span>
          <Link
            className="font-semibold text-bm-text transition hover:text-bm-blue-700"
            to={`/menu-items/${item.id}`}
          >
            {item.name}
          </Link>
        </div>
      ),
    },
    {
      key: 'category',
      header: 'Category',
      render: (item) =>
        item.category_name ? (
          <StatusBadge tone="info">{item.category_name}</StatusBadge>
        ) : (
          <StatusBadge tone="neutral">Uncategorized</StatusBadge>
        ),
    },
    {
      key: 'selling_price',
      header: 'Selling price',
      render: (item) => (
        <span className="font-medium text-bm-text">
          {restaurant.currency} {item.selling_price}
        </span>
      ),
    },
    {
      key: 'availability',
      header: 'Status',
      render: (item) => {
        const cat = categories.find((c) => c.id === item.category_id)
        const isActive = cat ? cat.is_active : true
        return (
          <StatusBadge tone={isActive ? 'success' : 'neutral'}>
            {isActive ? 'Active' : 'Inactive category'}
          </StatusBadge>
        )
      },
    },
    {
      key: 'updated_at',
      header: 'Last updated',
      render: (item) => (
        <span className="text-xs text-bm-muted">
          {formatRestaurantTimestamp(item.updated_at ?? item.created_at)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (item) => (
        <div className="flex flex-wrap items-center gap-2">
          <Link
            className="inline-flex min-h-8 items-center gap-1.5 rounded-lg border border-bm-border bg-white px-3 py-1 text-xs font-semibold text-bm-text transition hover:bg-bm-canvas"
            to={`/menu-items/${item.id}`}
          >
            <Eye aria-hidden="true" size={14} />
            Details
          </Link>
          {canManageMenu && (
            <SecondaryButton
              aria-label={`Edit ${item.name}`}
              className="min-h-8 px-3 py-1 text-xs"
              onClick={() => {
                setEditingItem(item)
                setModalMode('edit')
              }}
            >
              <Pencil aria-hidden="true" size={13} />
              Edit
            </SecondaryButton>
          )}
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-8">
      <PageHeader
        actions={
          <>
            {canManageMenu && (
              <SecondaryButton
                onClick={() => {
                  setEditingCategory(null)
                  setCategoryModalMode('create')
                }}
              >
                <FolderTree aria-hidden="true" size={16} />
                Add category
              </SecondaryButton>
            )}
            <SecondaryButton
              disabled={catalogLoading}
              onClick={() => void refreshPageData()}
            >
              <RefreshCw
                aria-hidden="true"
                className={catalogLoading ? 'animate-spin' : ''}
                size={15}
              />
              {catalogLoading ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
            {canManageMenu && (
              <PrimaryButton
                onClick={() => {
                  setEditingItem(null)
                  setModalMode('create')
                }}
              >
                <Plus aria-hidden="true" size={16} />
                Add menu item
              </PrimaryButton>
            )}
          </>
        }
        description="Manage restaurant menu items, categories, pricing, descriptions, and availability."
        eyebrow={`${restaurant.name} · Menu operations`}
        title="Menu Management"
      />

      {selectedBranch && (
        <div className="rounded-xl border border-bm-border bg-bm-blue-100/40 px-4 py-2.5 text-xs text-bm-muted">
          Menu items and categories are shared across all branches of{' '}
          <span className="font-semibold text-bm-text">{restaurant.name}</span>.
        </div>
      )}

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {!canManageMenu && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
          Your role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can add or edit menu items and ingredients.
        </div>
      )}

      <section aria-label="Menu categories" className="rounded-2xl border border-bm-border bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-bm-text">Menu categories</h2>
            <p className="text-xs text-bm-muted">
              Categories for <span className="font-medium text-bm-text">{restaurant.name}</span>. Select a category to filter items below.
            </p>
          </div>
          {canManageMenu && (
            <SecondaryButton
              className="min-h-8 px-3 py-1 text-xs"
              onClick={() => {
                setEditingCategory(null)
                setCategoryModalMode('create')
              }}
            >
              <Plus aria-hidden="true" size={14} />
              New category
            </SecondaryButton>
          )}
        </div>
        {categories.length === 0 ? (
          <p className="text-sm text-bm-muted">No categories configured for {restaurant.name} yet.</p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {categories.map((category) => (
              <div
                className={`flex items-center justify-between gap-2 rounded-xl border p-3 transition ${
                  categoryFilter === category.id
                    ? 'border-bm-blue-600 bg-bm-blue-100/30'
                    : 'border-bm-border bg-slate-50/60'
                }`}
                key={category.id}
              >
                <button
                  className="min-w-0 flex-1 text-left"
                  onClick={() => {
                    setCategoryFilter((current) => (current === category.id ? 'all' : category.id))
                    setPage(1)
                  }}
                  type="button"
                >
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-semibold text-bm-text">
                      {category.name}
                    </span>
                    <StatusBadge tone={category.is_active ? 'success' : 'neutral'}>
                      {category.is_active ? 'Active' : 'Inactive'}
                    </StatusBadge>
                  </div>
                  <p className="mt-0.5 text-xs text-bm-muted">Order #{category.display_order}</p>
                </button>
                {canManageMenu && (
                  <div className="flex shrink-0 items-center gap-1">
                    <SecondaryButton
                      aria-label={`Edit category ${category.name}`}
                      className="min-h-7 px-2 py-1 text-xs"
                      onClick={() => {
                        setEditingCategory(category)
                        setCategoryModalMode('edit')
                      }}
                    >
                      Edit
                    </SecondaryButton>
                    <SecondaryButton
                      className="min-h-7 px-2 py-1 text-xs"
                      disabled={togglingCategoryId === category.id}
                      onClick={() => void handleToggleCategoryActive(category)}
                    >
                      {category.is_active ? 'Deactivate' : 'Activate'}
                    </SecondaryButton>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="space-y-4">
        <div className="bm-operation-toolbar flex flex-wrap items-end justify-between gap-3 p-4">
          <div className="w-full sm:max-w-xs">
            <SearchBar
              label="Search menu items"
              onChange={(value) => {
                setSearchQuery(value)
                setPage(1)
              }}
              placeholder="Search by item or category..."
              value={searchQuery}
            />
          </div>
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

        {catalogLoading && menuItems.length === 0 ? (
          <TableSkeleton columns={5} label="Loading menu items..." rows={5} />
        ) : catalogError ? (
          <ErrorState
            message={catalogError}
            onRetry={handleRetry}
            title="Could not load menu items"
          />
        ) : menuItems.length === 0 ? (
          <EmptyState
            action={
              canManageMenu ? (
                <PrimaryButton
                  onClick={() => {
                    setEditingItem(null)
                    setModalMode('create')
                  }}
                >
                  <Plus aria-hidden="true" size={16} />
                  Create menu item
                </PrimaryButton>
              ) : undefined
            }
            description={`No menu items have been configured for ${restaurant.name} yet.`}
            icon={Utensils}
            title="No menu items yet"
          />
        ) : filteredMenuItems.length === 0 ? (
          <EmptyState
            action={<SecondaryButton onClick={clearCatalogFilters}>Clear filters</SecondaryButton>}
            description="No menu items match your current search or category filter."
            title="No matching menu items"
          />
        ) : (
          <>
            <DataTable
              columns={catalogColumns}
              getRowKey={(item) => item.id}
              rows={pagedMenuItems}
            />
            <Pagination
              onPageChange={setPage}
              page={currentPage}
              pageSize={PAGE_SIZE}
              totalItems={filteredMenuItems.length}
            />
          </>
        )}
      </section>

      {error && (
        <p className="rounded-lg bg-red-50 p-4 text-sm text-red-800" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="rounded-lg bg-emerald-50 p-4 text-sm text-emerald-900" role="status">
          {message}
        </p>
      )}

      {canManageMenu && (
        <div className="grid gap-5 xl:grid-cols-2">
          <form
            className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
            onSubmit={handleIngredientSubmit}
          >
            <div>
              <h3 className="font-semibold text-slate-900">Add ingredient and stock</h3>
              <p className="mt-1 text-xs text-slate-500">Enter cost and stock in the same unit.</p>
            </div>
            <label className="block text-sm font-medium text-slate-700">
              Ingredient name
              <input
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2"
                onChange={(event) => setIngredientName(event.target.value)}
                required
                value={ingredientName}
              />
            </label>
            <div className="grid grid-cols-3 gap-3">
              <label className="text-sm font-medium text-slate-700">
                Unit
                <input
                  className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2"
                  onChange={(event) => setIngredientUnit(event.target.value)}
                  required
                  value={ingredientUnit}
                />
              </label>
              <label className="text-sm font-medium text-slate-700">
                Cost / unit
                <input
                  className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2"
                  min="0"
                  onChange={(event) => setIngredientCost(event.target.value)}
                  required
                  step="0.0001"
                  type="number"
                  value={ingredientCost}
                />
              </label>
              <label className="text-sm font-medium text-slate-700">
                Current stock
                <input
                  className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2"
                  min="0"
                  onChange={(event) => setStock(event.target.value)}
                  required
                  step="0.0001"
                  type="number"
                  value={stock}
                />
              </label>
            </div>
            <button
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
              disabled={busy}
              type="submit"
            >
              Save ingredient
            </button>
          </form>

          <form
            className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
            onSubmit={handleMenuSubmit}
          >
            <div>
              <h3 className="font-semibold text-slate-900">Add menu item and recipe</h3>
              <p className="mt-1 text-xs text-slate-500">
                Recipe quantities use each ingredient&apos;s saved unit.
              </p>
            </div>
            <label className="block text-sm font-medium text-slate-700">
              Menu item name
              <input
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2"
                onChange={(event) => setMenuName(event.target.value)}
                required
                value={menuName}
              />
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block text-sm font-medium text-slate-700">
                Selling price ({restaurant.currency})
                <input
                  className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2"
                  min="0"
                  onChange={(event) => setSellingPrice(event.target.value)}
                  required
                  step="0.0001"
                  type="number"
                  value={sellingPrice}
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Category (optional)
                <select
                  className="mt-2 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
                  onChange={(event) => setQuickCategoryId(event.target.value)}
                  value={quickCategoryId}
                >
                  <option value="">Uncategorized</option>
                  {activeCategories.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {recipe.map((line, index) => (
              <div className="grid grid-cols-[minmax(0,1fr)_8rem_auto] gap-2" key={index}>
                <select
                  aria-label={`Recipe ingredient ${index + 1}`}
                  className="min-w-0 rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  onChange={(event) =>
                    setRecipe((current) =>
                      current.map((entry, entryIndex) =>
                        entryIndex === index
                          ? { ...entry, ingredient_id: event.target.value }
                          : entry,
                      ),
                    )
                  }
                  required
                  value={line.ingredient_id}
                >
                  <option value="">Select ingredient</option>
                  {ingredients.map((ingredient) => (
                    <option key={ingredient.id} value={ingredient.id}>
                      {ingredient.name} ({ingredient.unit})
                    </option>
                  ))}
                </select>
                <input
                  aria-label={`Recipe quantity ${index + 1}`}
                  className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  min="0.0001"
                  onChange={(event) =>
                    setRecipe((current) =>
                      current.map((entry, entryIndex) =>
                        entryIndex === index ? { ...entry, quantity: event.target.value } : entry,
                      ),
                    )
                  }
                  required
                  step="0.0001"
                  type="number"
                  value={line.quantity}
                />
                <button
                  aria-label={`Remove recipe ingredient ${index + 1}`}
                  className="rounded-lg px-2 text-slate-500 hover:bg-slate-100"
                  onClick={() =>
                    setRecipe((current) => current.filter((_, entryIndex) => entryIndex !== index))
                  }
                  type="button"
                >
                  Remove
                </button>
              </div>
            ))}
            <div className="flex flex-wrap gap-3">
              <button
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                onClick={() =>
                  setRecipe((current) => [...current, { ingredient_id: '', quantity: '1' }])
                }
                type="button"
              >
                Add recipe ingredient
              </button>
              <button
                className="rounded-lg bg-emerald-800 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-900 disabled:opacity-60"
                disabled={busy}
                type="submit"
              >
                Save menu item
              </button>
            </div>
          </form>
        </div>
      )}

      <section>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-slate-900">Menu item performance</h3>
            <p className="mt-1 text-xs text-slate-500">
              {startDate} through {endDate}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              to="/menu-profitability"
            >
              Menu engineering matrix
            </Link>
            <button
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-white disabled:opacity-60"
              disabled={busy}
              onClick={() => void loadPlan()}
              type="button"
            >
              Build ingredient plan
            </button>
          </div>
        </div>
        <p className="mt-3 text-xs text-slate-500">{profitability?.cost_basis}</p>
        <div className="mt-4 overflow-x-auto rounded-2xl border border-slate-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Menu item</th>
                <th className="px-4 py-3 font-medium">Quadrant</th>
                <th className="px-4 py-3 font-medium">Price</th>
                <th className="px-4 py-3 font-medium">Ingredient cost</th>
                <th className="px-4 py-3 font-medium">Food cost %</th>
                <th className="px-4 py-3 font-medium">Contribution / unit</th>
                <th className="px-4 py-3 font-medium">Units sold</th>
                <th className="px-4 py-3 font-medium">Contribution total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {profitability?.items.map((item) => {
                const quadrant = getQuadrantMeta(item.menu_engineering_quadrant)
                return (
                  <tr key={item.menu_item_id}>
                    <td className="px-4 py-3 font-medium text-slate-800">
                      <Link
                        className="transition hover:text-bm-blue-700 hover:underline"
                        to={`/menu-items/${item.menu_item_id}`}
                      >
                        {item.name}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge tone={quadrant.tone}>{quadrant.label}</StatusBadge>
                    </td>
                    <td className="px-4 py-3">
                      {restaurant.currency} {item.selling_price}
                    </td>
                    <td className="px-4 py-3">
                      {item.ingredient_cost_per_unit === null
                        ? 'Missing recipe'
                        : item.ingredient_cost_per_unit}
                    </td>
                    <td className="px-4 py-3">
                      {item.food_cost_percentage !== null &&
                      item.food_cost_percentage !== undefined
                        ? formatPercent(item.food_cost_percentage)
                        : 'Unavailable'}
                    </td>
                    <td className="px-4 py-3">{item.contribution_per_unit ?? 'Unavailable'}</td>
                    <td className="px-4 py-3">{item.units_sold}</td>
                    <td className="px-4 py-3">{item.estimated_contribution ?? 'Unavailable'}</td>
                  </tr>
                )
              })}
              {profitability?.items.length === 0 && (
                <tr>
                  <td className="px-4 py-8 text-slate-500" colSpan={8}>
                    No menu items have been configured.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {plan && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6">
          <h3 className="font-semibold text-slate-900">
            Ingredient plan · {plan.horizon_days} days
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            Suggestions subtract current stock from forecasted recipe requirements; they are not
            purchase orders.
          </p>
          {plan.menu_items_without_recipe.length > 0 && (
            <p className="mt-3 text-sm text-amber-800">
              No recipe mapping for: {plan.menu_items_without_recipe.join(', ')}
            </p>
          )}
          <ul className="mt-4 divide-y divide-slate-100">
            {plan.items.map((item) => (
              <li
                className="flex flex-wrap justify-between gap-2 py-3 text-sm"
                key={item.ingredient_id}
              >
                <span className="font-medium text-slate-800">{item.name}</span>
                <span className="text-slate-600">
                  Need {item.forecast_requirement} {item.unit}; stock {item.current_stock}; suggest{' '}
                  {item.suggested_purchase_quantity}
                </span>
              </li>
            ))}
            {plan.items.length === 0 && (
              <li className="py-3 text-sm text-slate-500">
                No forecasted items have recipe mappings.
              </li>
            )}
          </ul>
        </section>
      )}

      <MenuItemFormModal
        categories={categories}
        currency={restaurant.currency}
        ingredients={ingredients}
        initialItem={editingItem}
        mode={modalMode === 'edit' ? 'edit' : 'create'}
        onClose={() => setModalMode(null)}
        onSaved={handleModalSaved}
        open={modalMode !== null}
        restaurantId={restaurant.id}
        restaurantName={restaurant.name}
      />

      <CategoryFormModal
        initialCategory={editingCategory}
        mode={categoryModalMode === 'edit' ? 'edit' : 'create'}
        onClose={() => setCategoryModalMode(null)}
        onSaved={handleCategorySaved}
        open={categoryModalMode !== null}
        restaurantId={restaurant.id}
        restaurantName={restaurant.name}
      />
    </div>
  )
}

export default MenuPage
