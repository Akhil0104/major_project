import {
  ArrowLeft,
  Building2,
  CalendarClock,
  CircleDollarSign,
  ClipboardList,
  FolderTree,
  Pencil,
  Utensils,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getIngredients } from '../../api/intelligenceApi'
import { getMenuCategories } from '../../api/menuCategoryApi'
import { getMenuItem } from '../../api/menuItemApi'
import { getMenuItemRecipe } from '../../api/recipeApi'
import type { Ingredient, MenuCategory, MenuItem, RecipeDetail } from '../../api/types'
import {
  ErrorState,
  LoadingState,
  PageHeader,
  PrimaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
} from '../../components/ui'
import { formatRestaurantTimestamp } from '../workspace/restaurantValidation'
import { useWorkspace } from '../workspace/useWorkspace'
import MenuItemFormModal from './components/MenuItemFormModal'
import RecipeEditorPanel from './components/RecipeEditorPanel'

function MenuItemDetailPage() {
  const { menuItemId } = useParams<{ menuItemId: string }>()
  const { restaurant } = useWorkspace()
  const canManageMenu = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [detail, setDetail] = useState<MenuItem | null>(null)
  const [categories, setCategories] = useState<MenuCategory[]>([])
  const [recipe, setRecipe] = useState<RecipeDetail | null>(null)
  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [recipeLoading, setRecipeLoading] = useState(true)
  const [recipeError, setRecipeError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [recipeReloadToken, setRecipeReloadToken] = useState(0)
  const [editOpen, setEditOpen] = useState(false)
  const [toast, setToast] = useState<string | null>(null)

  useEffect(() => {
    if (!menuItemId) return
    let active = true
    Promise.all([
      getMenuItem(restaurant.id, menuItemId),
      getMenuCategories(restaurant.id).catch(() => [] as MenuCategory[]),
    ])
      .then(([itemRecord, categoryList]) => {
        if (active) {
          setDetail(itemRecord)
          setCategories(categoryList)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setDetail(null)
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [restaurant.id, menuItemId, reloadToken])

  useEffect(() => {
    if (!menuItemId) return
    let active = true
    Promise.all([
      getMenuItemRecipe(restaurant.id, menuItemId),
      getIngredients(restaurant.id).catch(() => [] as Ingredient[]),
    ])
      .then(([recipeRecord, ingredientList]) => {
        if (active) {
          setRecipe(recipeRecord)
          setIngredients(ingredientList)
          setRecipeError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setRecipe(null)
          setRecipeError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) {
          setRecipeLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [restaurant.id, menuItemId, reloadToken, recipeReloadToken])

  function handleRetry() {
    setLoading(true)
    setRecipeLoading(true)
    setError(null)
    setRecipeError(null)
    setReloadToken((value) => value + 1)
  }

  function handleRetryRecipe() {
    setRecipeLoading(true)
    setRecipeError(null)
    setRecipeReloadToken((value) => value + 1)
  }

  async function handleSaved(updated: MenuItem) {
    setDetail(updated)
    setRecipeReloadToken((value) => value + 1)
    setToast(`Updated menu item "${updated.name}".`)
  }

  function handleRecipeUpdated(updatedRecipe: RecipeDetail, notice: string) {
    setRecipe(updatedRecipe)
    setDetail((current) =>
      current
        ? { ...current, recipe_line_count: updatedRecipe.ingredients.length }
        : current,
    )
    setToast(notice)
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center gap-4">
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-bm-blue-700 transition hover:text-bm-navy-900"
          to="/menu"
        >
          <ArrowLeft aria-hidden="true" size={16} />
          Back to Menu Management
        </Link>
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-bm-muted transition hover:text-bm-blue-700"
          to={`/restaurants/${restaurant.id}`}
        >
          <Building2 aria-hidden="true" size={16} />
          Back to {restaurant.name}
        </Link>
      </div>

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {loading && Boolean(menuItemId) ? (
        <LoadingState label="Loading menu item details..." />
      ) : error || !detail ? (
        <ErrorState
          message={error ?? 'Menu item could not be loaded.'}
          onRetry={handleRetry}
          title="Unable to load menu item details"
        />
      ) : (
        <>
          <PageHeader
            actions={
              <>
                <Link
                  className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-bm-border bg-white px-4 py-2 text-sm font-semibold text-bm-text transition hover:bg-bm-canvas"
                  to="/menu-categories"
                >
                  <FolderTree aria-hidden="true" size={16} />
                  Manage categories
                </Link>
                {canManageMenu && (
                  <PrimaryButton onClick={() => setEditOpen(true)}>
                    <Pencil aria-hidden="true" size={16} />
                    Edit menu item
                  </PrimaryButton>
                )}
              </>
            }
            description={`Menu item configuration, pricing, and category assignment for ${restaurant.name}.`}
            eyebrow={`${restaurant.name} · Menu item details`}
            title={detail.name}
          />

          {!canManageMenu && (
            <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
              Your membership role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can edit menu items.
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              detail={`Currency: ${restaurant.currency}`}
              icon={<CircleDollarSign aria-hidden="true" size={18} />}
              label="Selling price"
              value={`${restaurant.currency} ${detail.selling_price}`}
            />
            <StatCard
              detail="Menu organization group"
              icon={<FolderTree aria-hidden="true" size={18} />}
              label="Category"
              value={detail.category_name ?? 'Uncategorized'}
            />
            <StatCard
              detail="Configured recipe ingredient lines"
              icon={<ClipboardList aria-hidden="true" size={18} />}
              label="Recipe ingredients"
              value={detail.recipe_line_count ?? 0}
            />
            <StatCard
              detail="Parent restaurant"
              icon={<Building2 aria-hidden="true" size={18} />}
              label="Restaurant"
              value={restaurant.name}
            />
          </div>

          <article className="rounded-xl border border-bm-border bg-white p-6 shadow-bm-card">
            <div className="flex items-center gap-3 border-b border-bm-border pb-4">
              <span className="flex size-10 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
                <Utensils aria-hidden="true" size={20} />
              </span>
              <div>
                <h3 className="text-base font-semibold text-bm-text">Menu item record</h3>
                <p className="text-xs text-bm-muted">
                  Stored and verified by the BizMind API
                </p>
              </div>
            </div>

            <dl className="mt-5 grid gap-5 sm:grid-cols-2">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Menu item ID
                </dt>
                <dd className="mt-1 break-all font-mono text-sm text-bm-text">{detail.id}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Category
                </dt>
                <dd className="mt-1">
                  {detail.category_name ? (
                    <StatusBadge tone="info">{detail.category_name}</StatusBadge>
                  ) : (
                    <StatusBadge tone="neutral">Uncategorized</StatusBadge>
                  )}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Created
                </dt>
                <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-bm-text">
                  <CalendarClock aria-hidden="true" className="text-bm-muted" size={15} />
                  {formatRestaurantTimestamp(detail.created_at)}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Last updated
                </dt>
                <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-bm-text">
                  <CalendarClock aria-hidden="true" className="text-bm-muted" size={15} />
                  {formatRestaurantTimestamp(detail.updated_at)}
                </dd>
              </div>
            </dl>
          </article>

          <RecipeEditorPanel
            canManage={canManageMenu}
            currency={restaurant.currency}
            error={recipeError}
            ingredients={ingredients}
            loading={recipeLoading}
            menuItemId={detail.id}
            onRecipeUpdated={handleRecipeUpdated}
            onRetry={handleRetryRecipe}
            recipe={recipe}
            restaurantId={restaurant.id}
          />

          <MenuItemFormModal
            categories={categories}
            currency={restaurant.currency}
            initialItem={detail}
            mode="edit"
            onClose={() => setEditOpen(false)}
            onSaved={handleSaved}
            open={editOpen}
            restaurantId={restaurant.id}
            restaurantName={restaurant.name}
          />
        </>
      )}
    </section>
  )
}

export default MenuItemDetailPage
