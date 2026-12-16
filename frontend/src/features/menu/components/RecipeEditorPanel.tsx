import { ClipboardList, Pencil, Plus, Scale, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../../api/client'
import {
  addRecipeIngredient,
  deleteRecipeIngredient,
  updateMenuItemRecipe,
  updateRecipeIngredient,
} from '../../../api/recipeApi'
import type { Ingredient, RecipeDetail, RecipeIngredientDetail } from '../../../api/types'
import {
  ConfirmationDialog,
  EmptyState,
  ErrorState,
  FormInput,
  FormSelect,
  LoadingState,
  PrimaryButton,
  SecondaryButton,
  StatCard,
  StatusBadge,
} from '../../../components/ui'
import {
  formatDecimal,
  formatMoney,
  formatPercent,
  isValidPositiveDecimal,
} from '../menuEngineering'

type RecipeEditorPanelProps = {
  restaurantId: string
  currency: string
  menuItemId: string
  canManage: boolean
  recipe: RecipeDetail | null
  ingredients: Ingredient[]
  loading: boolean
  error: string | null
  onRetry: () => void
  onRecipeUpdated: (updated: RecipeDetail, notice: string) => void
}

export default function RecipeEditorPanel({
  restaurantId,
  currency,
  menuItemId,
  canManage,
  recipe,
  ingredients,
  loading,
  error,
  onRetry,
  onRecipeUpdated,
}: RecipeEditorPanelProps) {
  const [editingHeader, setEditingHeader] = useState(false)
  const [yieldQuantity, setYieldQuantity] = useState('')
  const [yieldUnit, setYieldUnit] = useState('')
  const [instructions, setInstructions] = useState('')
  const [headerError, setHeaderError] = useState<string | null>(null)
  const [savingHeader, setSavingHeader] = useState(false)

  const [newIngredientId, setNewIngredientId] = useState('')
  const [newQuantity, setNewQuantity] = useState('')
  const [addError, setAddError] = useState<string | null>(null)
  const [addingLine, setAddingLine] = useState(false)

  const [editingLineId, setEditingLineId] = useState<string | null>(null)
  const [editingLineQuantity, setEditingLineQuantity] = useState('')
  const [lineError, setLineError] = useState<string | null>(null)
  const [savingLine, setSavingLine] = useState(false)

  const [pendingRemoval, setPendingRemoval] = useState<RecipeIngredientDetail | null>(null)

  if (loading) {
    return <LoadingState label="Loading recipe and cost breakdown..." />
  }

  if (error || !recipe) {
    return (
      <ErrorState
        message={error ?? 'Recipe details could not be loaded.'}
        onRetry={onRetry}
        title="Unable to load recipe details"
      />
    )
  }

  const linkedIds = new Set(recipe.ingredients.map((line) => line.ingredient_id))
  const availableIngredients = ingredients.filter((ingredient) => !linkedIds.has(ingredient.id))

  function startEditHeader() {
    if (!recipe) return
    setYieldQuantity(recipe.yield_quantity)
    setYieldUnit(recipe.yield_unit)
    setInstructions(recipe.instructions ?? '')
    setHeaderError(null)
    setEditingHeader(true)
  }

  async function handleHeaderSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!recipe) return
    setHeaderError(null)

    const trimmedYieldQty = yieldQuantity.trim()
    const trimmedYieldUnit = yieldUnit.trim()
    const trimmedInstructions = instructions.trim()

    if (!isValidPositiveDecimal(trimmedYieldQty)) {
      setHeaderError('Enter a yield quantity greater than 0 (up to 4 decimal places).')
      return
    }
    if (!trimmedYieldUnit) {
      setHeaderError('Enter a yield unit (for example, portion or tray).')
      return
    }
    if (trimmedYieldUnit.length > 32) {
      setHeaderError('Yield unit must be 32 characters or fewer.')
      return
    }
    if (trimmedInstructions.length > 2000) {
      setHeaderError('Instructions must be 2000 characters or fewer.')
      return
    }

    setSavingHeader(true)
    try {
      const updated = await updateMenuItemRecipe(restaurantId, menuItemId, {
        yield_quantity: trimmedYieldQty,
        yield_unit: trimmedYieldUnit,
        instructions: trimmedInstructions || null,
      })
      setEditingHeader(false)
      onRecipeUpdated(updated, 'Recipe yield and instructions updated.')
    } catch (requestError) {
      setHeaderError(getApiErrorMessage(requestError))
    } finally {
      setSavingHeader(false)
    }
  }

  async function handleAddIngredient(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setAddError(null)

    if (!newIngredientId) {
      setAddError('Select an ingredient to link to this recipe.')
      return
    }
    const trimmedQty = newQuantity.trim()
    if (!isValidPositiveDecimal(trimmedQty)) {
      setAddError('Enter a recipe quantity greater than 0 (up to 4 decimal places).')
      return
    }

    setAddingLine(true)
    try {
      const updated = await addRecipeIngredient(restaurantId, menuItemId, {
        ingredient_id: newIngredientId,
        quantity: trimmedQty,
      })
      setNewIngredientId('')
      setNewQuantity('')
      onRecipeUpdated(updated, 'Ingredient added to recipe.')
    } catch (requestError) {
      setAddError(getApiErrorMessage(requestError))
    } finally {
      setAddingLine(false)
    }
  }

  function startEditLine(line: RecipeIngredientDetail) {
    setEditingLineId(line.ingredient_id)
    setEditingLineQuantity(line.quantity)
    setLineError(null)
  }

  async function handleSaveLineQuantity(ingredientId: string) {
    setLineError(null)
    const trimmedQty = editingLineQuantity.trim()
    if (!isValidPositiveDecimal(trimmedQty)) {
      setLineError('Enter a recipe quantity greater than 0 (up to 4 decimal places).')
      return
    }

    setSavingLine(true)
    try {
      const updated = await updateRecipeIngredient(restaurantId, menuItemId, ingredientId, {
        quantity: trimmedQty,
      })
      setEditingLineId(null)
      onRecipeUpdated(updated, 'Recipe ingredient quantity updated.')
    } catch (requestError) {
      setLineError(getApiErrorMessage(requestError))
    } finally {
      setSavingLine(false)
    }
  }

  async function handleConfirmRemove() {
    if (!pendingRemoval) return
    const target = pendingRemoval
    setPendingRemoval(null)
    setSavingLine(true)
    setLineError(null)
    try {
      const updated = await deleteRecipeIngredient(restaurantId, menuItemId, target.ingredient_id)
      onRecipeUpdated(updated, `Removed "${target.ingredient_name}" from recipe.`)
    } catch (requestError) {
      setLineError(getApiErrorMessage(requestError))
    } finally {
      setSavingLine(false)
    }
  }

  const selectedAddIngredient = availableIngredients.find((item) => item.id === newIngredientId)

  return (
    <section aria-labelledby="recipe-section-heading" className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-lg font-semibold text-bm-text" id="recipe-section-heading">
            Recipe & unit economics
          </h3>
          <p className="mt-1 text-sm text-bm-muted">
            Deterministic recipe costing calculated from linked ingredient quantities and current unit costs, normalized by recipe yield.
          </p>
        </div>
        {canManage && !editingHeader && (
          <SecondaryButton onClick={startEditHeader}>
            <Pencil aria-hidden="true" size={14} />
            Edit recipe settings
          </SecondaryButton>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          detail={`Yield: ${formatDecimal(recipe.yield_quantity)} ${recipe.yield_unit}`}
          icon={<Scale aria-hidden="true" size={18} />}
          label="Total recipe cost"
          value={
            recipe.total_recipe_cost !== null
              ? formatMoney(currency, recipe.total_recipe_cost)
              : 'Uncosted'
          }
        />
        <StatCard
          detail="Total recipe cost ÷ yield quantity"
          icon={<ClipboardList aria-hidden="true" size={18} />}
          label="Cost per serving"
          value={
            recipe.cost_per_serving !== null
              ? formatMoney(currency, recipe.cost_per_serving)
              : 'Uncosted'
          }
        />
        <StatCard
          detail="Cost per serving ÷ selling price"
          label="Food cost %"
          tone={
            recipe.food_cost_percentage !== null && Number(recipe.food_cost_percentage) > 35
              ? 'warning'
              : 'default'
          }
          value={
            recipe.food_cost_percentage !== null
              ? formatPercent(recipe.food_cost_percentage)
              : 'Unavailable'
          }
        />
        <StatCard
          detail="Selling price − cost per serving"
          label="Contribution / unit"
          tone={
            recipe.contribution_per_unit !== null && Number(recipe.contribution_per_unit) < 0
              ? 'critical'
              : 'success'
          }
          value={
            recipe.contribution_per_unit !== null
              ? formatMoney(currency, recipe.contribution_per_unit)
              : 'Unavailable'
          }
        />
      </div>

      <article className="rounded-xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-bm-border pb-4">
          <div className="flex items-center gap-2">
            <h4 className="text-base font-semibold text-bm-text">Yield & preparation notes</h4>
            <StatusBadge tone={recipe.recipe_complete ? 'success' : 'warning'}>
              {recipe.recipe_complete ? 'Costed recipe' : 'Missing ingredients'}
            </StatusBadge>
          </div>
          <span className="text-xs text-bm-muted">
            Batch yield: {formatDecimal(recipe.yield_quantity)} {recipe.yield_unit}
          </span>
        </div>

        {editingHeader ? (
          <form className="mt-4 space-y-4" onSubmit={handleHeaderSubmit}>
            {headerError && (
              <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-bm-critical" role="alert">
                {headerError}
              </p>
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              <FormInput
                disabled={savingHeader}
                label="Yield quantity *"
                onChange={(event) => setYieldQuantity(event.target.value)}
                placeholder="1"
                value={yieldQuantity}
              />
              <FormInput
                disabled={savingHeader}
                label="Yield unit *"
                onChange={(event) => setYieldUnit(event.target.value)}
                placeholder="portion"
                value={yieldUnit}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-bm-text" htmlFor="recipe-instructions-input">
                Preparation instructions (optional)
              </label>
              <textarea
                className="mt-1.5 w-full rounded-lg border border-bm-border bg-white px-3 py-2 text-sm text-bm-text focus-visible:outline-bm-blue-600"
                disabled={savingHeader}
                id="recipe-instructions-input"
                onChange={(event) => setInstructions(event.target.value)}
                placeholder="Notes on batch preparation, plating, or portioning..."
                rows={3}
                value={instructions}
              />
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <SecondaryButton disabled={savingHeader} onClick={() => setEditingHeader(false)}>
                Cancel
              </SecondaryButton>
              <PrimaryButton disabled={savingHeader} type="submit">
                {savingHeader ? 'Saving...' : 'Save recipe settings'}
              </PrimaryButton>
            </div>
          </form>
        ) : (
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-bm-muted">Batch yield</p>
              <p className="mt-1 text-sm font-medium text-bm-text">
                {formatDecimal(recipe.yield_quantity)} {recipe.yield_unit}
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                Preparation instructions
              </p>
              <p className="mt-1 text-sm text-bm-text">
                {recipe.instructions ? recipe.instructions : 'No preparation instructions recorded.'}
              </p>
            </div>
          </div>
        )}
      </article>

      <article className="rounded-xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-bm-border pb-4">
          <div>
            <h4 className="text-base font-semibold text-bm-text">Recipe ingredient breakdown</h4>
            <p className="mt-1 text-xs text-bm-muted">
              Quantities use each ingredient&apos;s stored unit. Edit unit costs on the{' '}
              <Link className="font-semibold text-bm-blue-700 hover:underline" to="/ingredients">
                Ingredients page
              </Link>
              .
            </p>
          </div>
          <span className="text-xs font-medium text-bm-muted">
            {recipe.ingredients.length} {recipe.ingredients.length === 1 ? 'ingredient' : 'ingredients'}
          </span>
        </div>

        {lineError && (
          <p className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-bm-critical" role="alert">
            {lineError}
          </p>
        )}

        {recipe.ingredients.length === 0 ? (
          <div className="mt-4">
            <EmptyState
              description="Link one or more restaurant ingredients below to calculate total recipe cost, cost per serving, and contribution margin."
              icon={ClipboardList}
              title="No ingredients linked to this recipe"
            />
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto rounded-lg border border-bm-border">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase tracking-wide text-bm-muted">
                <tr>
                  <th className="px-4 py-3 font-semibold">Ingredient</th>
                  <th className="px-4 py-3 font-semibold">Quantity</th>
                  <th className="px-4 py-3 font-semibold">Unit cost</th>
                  <th className="px-4 py-3 font-semibold">Line cost</th>
                  <th className="px-4 py-3 font-semibold">Cost share</th>
                  {canManage && <th className="px-4 py-3 font-semibold">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-bm-border">
                {recipe.ingredients.map((line) => {
                  const isEditingThis = editingLineId === line.ingredient_id
                  const sharePct =
                    line.cost_share_ratio !== null
                      ? formatPercent(String(Number(line.cost_share_ratio) * 100))
                      : '0.00%'

                  return (
                    <tr key={line.ingredient_id}>
                      <td className="px-4 py-3 font-medium text-bm-text">
                        {line.ingredient_name}{' '}
                        <span className="text-xs font-normal text-bm-muted">({line.unit})</span>
                      </td>
                      <td className="px-4 py-3">
                        {isEditingThis ? (
                          <div className="flex items-center gap-2">
                            <input
                              aria-label={`Edit quantity for ${line.ingredient_name}`}
                              className="w-28 rounded-lg border border-bm-border px-2.5 py-1.5 text-sm text-bm-text focus-visible:outline-bm-blue-600"
                              disabled={savingLine}
                              onChange={(event) => setEditingLineQuantity(event.target.value)}
                              value={editingLineQuantity}
                            />
                            <span className="text-xs text-bm-muted">{line.unit}</span>
                          </div>
                        ) : (
                          `${formatDecimal(line.quantity)} ${line.unit}`
                        )}
                      </td>
                      <td className="px-4 py-3 text-bm-muted">
                        {formatMoney(currency, line.unit_cost)} / {line.unit}
                      </td>
                      <td className="px-4 py-3 font-medium text-bm-text">
                        {formatMoney(currency, line.line_cost)}
                      </td>
                      <td className="px-4 py-3 text-bm-muted">{sharePct}</td>
                      {canManage && (
                        <td className="px-4 py-3">
                          {isEditingThis ? (
                            <div className="flex flex-wrap items-center gap-2">
                              <PrimaryButton
                                className="min-h-8 px-3 py-1 text-xs"
                                disabled={savingLine}
                                onClick={() => void handleSaveLineQuantity(line.ingredient_id)}
                                type="button"
                              >
                                Save
                              </PrimaryButton>
                              <SecondaryButton
                                className="min-h-8 px-3 py-1 text-xs"
                                disabled={savingLine}
                                onClick={() => {
                                  setEditingLineId(null)
                                  setLineError(null)
                                }}
                              >
                                Cancel
                              </SecondaryButton>
                            </div>
                          ) : (
                            <div className="flex flex-wrap items-center gap-2">
                              <SecondaryButton
                                aria-label={`Edit ${line.ingredient_name} quantity`}
                                className="min-h-8 px-3 py-1 text-xs"
                                disabled={savingLine}
                                onClick={() => startEditLine(line)}
                              >
                                <Pencil aria-hidden="true" size={13} />
                                Edit
                              </SecondaryButton>
                              <SecondaryButton
                                aria-label={`Remove ${line.ingredient_name} from recipe`}
                                className="min-h-8 border-red-200 px-3 py-1 text-xs text-bm-critical hover:bg-red-50"
                                disabled={savingLine}
                                onClick={() => setPendingRemoval(line)}
                              >
                                <Trash2 aria-hidden="true" size={13} />
                                Remove
                              </SecondaryButton>
                            </div>
                          )}
                        </td>
                      )}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        {canManage && (
          <form className="mt-5 border-t border-bm-border pt-5" onSubmit={handleAddIngredient}>
            <h5 className="text-sm font-semibold text-bm-text">Link ingredient to recipe</h5>
            {availableIngredients.length === 0 ? (
              <p className="mt-2 text-xs text-bm-muted">
                All existing restaurant ingredients are already linked, or no ingredients have been created yet.{' '}
                <Link className="font-semibold text-bm-blue-700 hover:underline" to="/ingredients">
                  Add ingredients
                </Link>
                .
              </p>
            ) : (
              <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_180px_auto] sm:items-end">
                <FormSelect
                  disabled={addingLine}
                  label="Ingredient *"
                  onChange={(event) => setNewIngredientId(event.target.value)}
                  value={newIngredientId}
                >
                  <option value="">Select ingredient...</option>
                  {availableIngredients.map((ingredient) => (
                    <option key={ingredient.id} value={ingredient.id}>
                      {ingredient.name} ({ingredient.unit} · {formatMoney(currency, ingredient.unit_cost)})
                    </option>
                  ))}
                </FormSelect>
                <FormInput
                  disabled={addingLine}
                  label={`Quantity${selectedAddIngredient ? ` (${selectedAddIngredient.unit})` : ''} *`}
                  onChange={(event) => setNewQuantity(event.target.value)}
                  placeholder="0.25"
                  value={newQuantity}
                />
                <PrimaryButton disabled={addingLine} type="submit">
                  <Plus aria-hidden="true" size={16} />
                  {addingLine ? 'Adding...' : 'Add ingredient'}
                </PrimaryButton>
              </div>
            )}
            {addError && (
              <p className="mt-2 text-xs font-medium text-bm-critical" role="alert">
                {addError}
              </p>
            )}
          </form>
        )}
      </article>

      <ConfirmationDialog
        confirmLabel="Remove ingredient"
        destructive
        message={
          pendingRemoval
            ? `Remove "${pendingRemoval.ingredient_name}" from "${recipe.menu_item_name}"? Recipe cost and margin metrics will recalculate immediately.`
            : ''
        }
        onCancel={() => setPendingRemoval(null)}
        onConfirm={() => void handleConfirmRemove()}
        open={Boolean(pendingRemoval)}
        title="Remove ingredient from recipe?"
      />
    </section>
  )
}
