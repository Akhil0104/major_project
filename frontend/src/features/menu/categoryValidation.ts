export type MenuCategoryFieldErrors = {
  name?: string
  description?: string
  displayOrder?: string
}

export function validateMenuCategoryFields(input: {
  name: string
  description: string
  displayOrder: string
}): MenuCategoryFieldErrors {
  const errors: MenuCategoryFieldErrors = {}
  const trimmedName = input.name.trim()
  const trimmedDescription = input.description.trim()
  const trimmedOrder = input.displayOrder.trim()

  if (!trimmedName) {
    errors.name = 'Enter a category name.'
  } else if (trimmedName.length > 120) {
    errors.name = 'Category name must be 120 characters or fewer.'
  }

  if (trimmedDescription.length > 500) {
    errors.description = 'Description must be 500 characters or fewer.'
  }

  if (!trimmedOrder) {
    errors.displayOrder = 'Enter a display order (0 or greater).'
  } else {
    const parsed = Number(trimmedOrder)
    if (!Number.isInteger(parsed) || parsed < 0) {
      errors.displayOrder = 'Display order must be a whole number of 0 or greater.'
    }
  }

  return errors
}
