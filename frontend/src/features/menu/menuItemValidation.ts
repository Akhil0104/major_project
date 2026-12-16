export type MenuItemFieldErrors = {
  name?: string
  sellingPrice?: string
}

export function validateMenuItemFields(input: {
  name: string
  sellingPrice: string
}): MenuItemFieldErrors {
  const errors: MenuItemFieldErrors = {}
  const trimmedName = input.name.trim()
  const trimmedPrice = input.sellingPrice.trim()

  if (!trimmedName) {
    errors.name = 'Enter a menu item name.'
  } else if (trimmedName.length > 160) {
    errors.name = 'Menu item name must be 160 characters or fewer.'
  }

  if (!trimmedPrice) {
    errors.sellingPrice = 'Enter a selling price.'
  } else if (!/^\d+(\.\d{1,4})?$/.test(trimmedPrice)) {
    errors.sellingPrice = 'Enter a valid non-negative price (up to 4 decimal places).'
  }

  return errors
}
