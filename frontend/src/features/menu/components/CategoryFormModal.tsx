import { useId, useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../../api/client'
import { createMenuCategory, updateMenuCategory } from '../../../api/menuCategoryApi'
import type { MenuCategory, MenuCategoryUpdateInput } from '../../../api/types'
import { FormInput, Modal, PrimaryButton, SecondaryButton } from '../../../components/ui'
import {
  validateMenuCategoryFields,
  type MenuCategoryFieldErrors,
} from '../categoryValidation'

type CategoryFormModalProps = {
  open: boolean
  mode: 'create' | 'edit'
  restaurantId: string
  restaurantName: string
  initialCategory?: MenuCategory | null
  onClose: () => void
  onSaved: (category: MenuCategory) => Promise<void> | void
}

export default function CategoryFormModal({
  open,
  mode,
  restaurantId,
  restaurantName,
  initialCategory,
  onClose,
  onSaved,
}: CategoryFormModalProps) {
  if (!open) return null

  return (
    <CategoryFormModalContent
      key={`${mode}-${restaurantId}-${initialCategory?.id ?? 'new'}`}
      initialCategory={initialCategory}
      mode={mode}
      onClose={onClose}
      onSaved={onSaved}
      restaurantId={restaurantId}
      restaurantName={restaurantName}
    />
  )
}

function CategoryFormModalContent({
  mode,
  restaurantId,
  restaurantName,
  initialCategory,
  onClose,
  onSaved,
}: Omit<CategoryFormModalProps, 'open'>) {
  const formId = useId()
  const [name, setName] = useState(
    mode === 'edit' && initialCategory ? initialCategory.name : '',
  )
  const [displayOrder, setDisplayOrder] = useState(
    mode === 'edit' && initialCategory ? String(initialCategory.display_order) : '0',
  )
  const [description, setDescription] = useState(
    mode === 'edit' && initialCategory ? (initialCategory.description ?? '') : '',
  )
  const [fieldErrors, setFieldErrors] = useState<MenuCategoryFieldErrors>({})
  const [apiError, setApiError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return

    const trimmedName = name.trim()
    const trimmedDescription = description.trim()
    const trimmedOrder = displayOrder.trim()

    const errors = validateMenuCategoryFields({
      name: trimmedName,
      description: trimmedDescription,
      displayOrder: trimmedOrder,
    })
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      setApiError(null)
      return
    }

    const parsedOrder = Number(trimmedOrder)

    if (mode === 'edit') {
      if (!initialCategory) return
      const patch: MenuCategoryUpdateInput = {}
      const nextDescription = trimmedDescription || null

      if (trimmedName !== initialCategory.name) patch.name = trimmedName
      if (parsedOrder !== initialCategory.display_order) patch.display_order = parsedOrder
      if (nextDescription !== initialCategory.description) patch.description = nextDescription

      if (Object.keys(patch).length === 0) {
        setFieldErrors({})
        setApiError('Make at least one change before saving.')
        return
      }

      setSaving(true)
      setFieldErrors({})
      setApiError(null)
      try {
        const updated = await updateMenuCategory(restaurantId, initialCategory.id, patch)
        await onSaved(updated)
        onClose()
      } catch (requestError) {
        setApiError(getApiErrorMessage(requestError))
      } finally {
        setSaving(false)
      }
      return
    }

    setSaving(true)
    setFieldErrors({})
    setApiError(null)
    try {
      const created = await createMenuCategory(restaurantId, {
        name: trimmedName,
        description: trimmedDescription || null,
        display_order: parsedOrder,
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
          ? `Update menu category settings for ${restaurantName}.`
          : `Create a menu category for ${restaurantName}. New categories start as active.`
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
                : 'Create category'}
          </PrimaryButton>
        </>
      }
      onClose={saving ? () => undefined : onClose}
      open
      title={mode === 'edit' ? 'Edit category' : 'Add category'}
    >
      <form className="space-y-4" id={formId} noValidate onSubmit={handleSubmit}>
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <FormInput
              disabled={saving}
              error={fieldErrors.name}
              helperText="Required. Unique within this restaurant."
              label="Category name *"
              maxLength={120}
              onChange={(event) => {
                setName(event.target.value)
                if (fieldErrors.name) {
                  setFieldErrors((current) => ({ ...current, name: undefined }))
                }
              }}
              placeholder="Starters"
              required
              value={name}
            />
          </div>

          <FormInput
            disabled={saving}
            error={fieldErrors.displayOrder}
            helperText="0 appears first."
            label="Display order *"
            min="0"
            onChange={(event) => {
              setDisplayOrder(event.target.value)
              if (fieldErrors.displayOrder) {
                setFieldErrors((current) => ({ ...current, displayOrder: undefined }))
              }
            }}
            required
            step="1"
            type="number"
            value={displayOrder}
          />
        </div>

        <FormInput
          disabled={saving}
          error={fieldErrors.description}
          helperText="Optional short note describing items in this category."
          label="Description (optional)"
          maxLength={500}
          onChange={(event) => {
            setDescription(event.target.value)
            if (fieldErrors.description) {
              setFieldErrors((current) => ({ ...current, description: undefined }))
            }
          }}
          placeholder="Appetizers, soups, and small plates"
          value={description}
        />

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
