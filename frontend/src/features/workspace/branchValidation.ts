import { isValidIanaTimezone } from './restaurantValidation'

export type BranchFieldErrors = {
  name?: string
  timezone?: string
  address?: string
  phone?: string
}

export function validateBranchFields(input: {
  name: string
  timezone: string
  address: string
  phone: string
}): BranchFieldErrors {
  const errors: BranchFieldErrors = {}
  const trimmedName = input.name.trim()
  const trimmedTimezone = input.timezone.trim()
  const trimmedAddress = input.address.trim()
  const trimmedPhone = input.phone.trim()

  if (!trimmedName) {
    errors.name = 'Enter a branch name.'
  } else if (trimmedName.length > 160) {
    errors.name = 'Branch name must be 160 characters or fewer.'
  }

  if (trimmedTimezone) {
    if (trimmedTimezone.length > 64) {
      errors.timezone = 'Timezone must be 64 characters or fewer.'
    } else if (!isValidIanaTimezone(trimmedTimezone)) {
      errors.timezone = 'Enter a valid IANA timezone (for example, America/New_York or UTC).'
    }
  }

  if (trimmedAddress.length > 320) {
    errors.address = 'Address must be 320 characters or fewer.'
  }

  if (trimmedPhone.length > 32) {
    errors.phone = 'Phone number must be 32 characters or fewer.'
  }

  return errors
}
