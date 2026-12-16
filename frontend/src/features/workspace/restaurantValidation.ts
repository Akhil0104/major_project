export type RestaurantFieldErrors = {
  name?: string
  timezone?: string
  currency?: string
}

export const COMMON_TIMEZONES = [
  'UTC',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'Europe/London',
  'Europe/Paris',
  'Asia/Kolkata',
  'Asia/Singapore',
  'Asia/Tokyo',
  'Australia/Sydney',
] as const

export function isValidIanaTimezone(value: string): boolean {
  try {
    Intl.DateTimeFormat(undefined, { timeZone: value })
    return true
  } catch {
    return false
  }
}

export function validateRestaurantFields(input: {
  name: string
  timezone: string
  currency: string
}): RestaurantFieldErrors {
  const errors: RestaurantFieldErrors = {}
  const trimmedName = input.name.trim()
  const trimmedTimezone = input.timezone.trim()
  const normalizedCurrency = input.currency.trim().toUpperCase()

  if (!trimmedName) {
    errors.name = 'Enter a restaurant name.'
  } else if (trimmedName.length > 160) {
    errors.name = 'Restaurant name must be 160 characters or fewer.'
  }

  if (!trimmedTimezone) {
    errors.timezone = 'Enter an IANA timezone.'
  } else if (trimmedTimezone.length > 64) {
    errors.timezone = 'Timezone must be 64 characters or fewer.'
  } else if (!isValidIanaTimezone(trimmedTimezone)) {
    errors.timezone = 'Enter a valid IANA timezone (for example, America/New_York or UTC).'
  }

  if (!/^[A-Z]{3}$/.test(normalizedCurrency)) {
    errors.currency = 'Enter a 3-letter ISO currency code (for example, USD).'
  }

  return errors
}

export function formatRestaurantTimestamp(value?: string | null): string {
  if (!value) return 'Not available'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(parsed)
}
