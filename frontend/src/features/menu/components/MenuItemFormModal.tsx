import { useId, useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../../api/client'
import { createMenuItemRecord, updateMenuItem } from '../../../api/menuItemApi'
import type {
  Ingredient,
  MenuCategory,
  MenuItem,
  MenuItemUpdateInput,
} from '../../../api/types'
import {
  FormInput,
  FormSelect,
  Modal,
  PrimaryButton,
  SecondaryButton,
} from '../../../components/ui'
import {
  validateMenuItemFields,
  type MenuItemFieldErrors,
} from '../menuItemValidation'

type RecipeDraft = { ingredient_id: string; quantity: string }

type MenuItemFormModalProps = {
  open: boolean
  mode: 'create' | 'edit'
  restaurantId: string
  restaurantName: string
  currency: string
  categories: MenuCategory[]
  ingredients?: Ingredient[]
  initialItem?: MenuItem | null
  onClose: () => void
  onSaved: (item: MenuItem) => Promise<void> | void
}

export default function MenuItemFormModal({
  open,
  mode,
  restaurantId,
  restaurantName,
  currency,
  categories,
  ingredients = [],
  initialItem,
  onClose,
  onSaved,
}: MenuItemFormModalProps) {
  if (!open) return null

  return (
    <MenuItemFormModalContent
      key={`${mode}-${restaurantId}-${initialItem?.id ?? 'new'}`}
      categories={categories}
      currency={currency}
      ingredients={ingredients}
      initialItem={initialItem}
      mode={mode}
      onClose={onClose}
      onSaved={onSaved}
      restaurantId={restaurantId}
      restaurantName={restaurantName}
    />
  )
}

function MenuItemFormModalContent({
  mode,
  restaurantId,
  restaurantName,
  currency,
  categories,
  ingredients = [],
  initialItem,
  onClose,
  onSaved,
}: Omit<MenuItemFormModalProps, 'open'>) {
  const formId = useId()
  const [name, setName] = useState(mode === 'edit' && initialItem ? initialItem.name : '')
  const [sellingPrice, setSellingPrice] = useState(
    mode === 'edit' && initialItem ? initialItem.selling_price : '',
  )
  const [categoryId, setCategoryId] = useState(
    mode === 'edit' && initialItem ? (initialItem.category_id ?? '') : '',
  )
  const [recipe, setRecipe] = useState<RecipeDraft[]>([])
  const [fieldErrors, setFieldErrors] = useState<MenuItemFieldErrors>({})
  const [apiError, setApiError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const selectableCategories = categories.filter(
    (category) =>
      category.is_active ||
      (mode === 'edit' && initialItem?.category_id === category.id),
  )

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return

    const trimmedName = name.trim()
    const trimmedPrice = sellingPrice.trim()
    const nextCategoryId = categoryId || null

    const errors = validateMenuItemFields({
      name: trimmedName,
      sellingPrice: trimmedPrice,
    })
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      setApiError(null)
      return
    }

    if (mode === 'edit') {
      if (!initialItem) return
      const patch: MenuItemUpdateInput = {}
      if (trimmedName !== initialItem.name) patch.name = trimmedName
      if (trimmedPrice !== initialItem.selling_price) patch.selling_price = trimmedPrice
      if (nextCategoryId !== initialItem.category_id) patch.category_id = nextCategoryId

      if (Object.keys(patch).length === 0) {
        setFieldErrors({})
        setApiError('Make at least one change before saving.')
        return
      }

      setSaving(true)
      setFieldErrors({})
      setApiError(null)
      try {
        const updated = await updateMenuItem(restaurantId, initialItem.id, patch)
        await onSaved(updated)
        onClose()
      } catch (requestError) {
        setApiError(getApiErrorMessage(requestError))
      } finally {
        setSaving(false)
      }
      return
    }

    const validRecipeLines = recipe.filter(
      (line) => line.ingredient_id && line.quantity.trim(),
    )

    setSaving(true)
    setFieldErrors({})
    setApiError(null)
    try {
      const created = await createMenuItemRecord(restaurantId, {
        name: trimmedName,
        selling_price: trimmedPrice,
        category_id: nextCategoryId,
        recipe: validRecipeLines.map((line) => ({
          ingredient_id: line.ingredient_id,
          quantity: line.quantity.trim(),
        })),
      })
      await onSaved(created)
      onClose()
    } catch (requestError) {
      setApiError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      description={
        mode === 'edit'
          ? `Update menu item details for ${restaurantName}.`
          : `Create a menu item for ${restaurantName}. Fields marked with * are required.`
      }
      footer={
        <>
          <SecondaryButton disabled={saving} onClick={onClose}>
            Cancel
          </SecondaryButton>
          <PrimaryButton disabled={saving} form={formId} type="submit">
            {saving
              ? 'Saving...'
              : mode === 'edit'
                ? 'Save changes'
                : 'Create menu item'}
          </PrimaryButton>
        </>
      }
      onClose={saving ? () => undefined : onClose}
      open
      title={mode === 'edit' ? 'Edit menu item' : 'Add menu item'}
    >
      <form className="space-y-4" id={formId} noValidate onSubmit={handleSubmit}>
        <FormInput
          disabled={saving}
          error={fieldErrors.name}
          helperText="Required. Unique within this restaurant."
          label="Item name *"
          maxLength={160}
          onChange={(event) => {
            setName(event.target.value)
            if (fieldErrors.name) {
              setFieldErrors((current) => ({ ...current, name: undefined }))
            }
          }}
          placeholder="Margherita Pizza"
          required
          value={name}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <FormInput
            disabled={saving}
            error={fieldErrors.sellingPrice}
            helperText={`Non-negative price in ${currency}.`}
            label={`Selling price (${currency}) *`}
            min="0"
            onChange={(event) => {
              setSellingPrice(event.target.value)
              if (fieldErrors.sellingPrice) {
                setFieldErrors((current) => ({ ...current, sellingPrice: undefined }))
              }
            }}
            placeholder="12.50"
            required
            step="0.0001"
            type="number"
            value={sellingPrice}
          />

          <FormSelect
            disabled={saving}
            helperText="Optional. Leave uncategorized or assign a category."
            label="Category (optional)"
            onChange={(event) => setCategoryId(event.target.value)}
            value={categoryId}
          >
            <option value="">Uncategorized</option>
            {selectableCategories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
                {category.is_active ? '' : ' (inactive)'}
              </option>
            ))}
          </FormSelect>
        </div>

        {mode === 'create' && ingredients.length > 0 && (
          <div className="space-y-2 border-t border-bm-border pt-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                Recipe lines (optional)
              </p>
              <SecondaryButton
                className="min-h-8 px-2.5 py-1 text-xs"
                disabled={saving}
                onClick={() =>
                  setRecipe((current) => [...current, { ingredient_id: '', quantity: '1' }])
                }
              >
                Add ingredient line
              </SecondaryButton>
            </div>
            {recipe.map((line, index) => (
              <div className="grid grid-cols-[minmax(0,1fr)_7rem_auto] gap-2" key={index}>
                <select
                  aria-label={`Modal recipe ingredient ${index + 1}`}
                  className="min-h-9 min-w-0 rounded-lg border border-bm-border bg-white px-2.5 text-xs text-bm-text"
                  disabled={saving}
                  onChange={(event) =>
                    setRecipe((current) =>
                      current.map((entry, entryIndex) =>
                        entryIndex === index
                          ? { ...entry, ingredient_id: event.target.value }
                          : entry,
                      ),
                    )
                  }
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
                  aria-label={`Modal recipe quantity ${index + 1}`}
                  className="min-h-9 rounded-lg border border-bm-border bg-white px-2.5 text-xs text-bm-text"
                  disabled={saving}
                  min="0.0001"
                  onChange={(event) =>
                    setRecipe((current) =>
                      current.map((entry, entryIndex) =>
                        entryIndex === index
                          ? { ...entry, quantity: event.target.value }
                          : entry,
                      ),
                    )
                  }
                  step="0.0001"
                  type="number"
                  value={line.quantity}
                />
                <SecondaryButton
                  className="min-h-9 px-2.5 py-1 text-xs"
                  disabled={saving}
                  onClick={() =>
                    setRecipe((current) =>
                      current.filter((_, entryIndex) => entryIndex !== index),
                    )
                  }
                >
                  Remove
                </SecondaryButton>
              </div>
            ))}
          </div>
        )}

        {apiError && (
          <div
            className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-800"
            role="alert"
          >
            {apiError}
          </div>
        )}
      </form>
    </Modal>
  )
}
