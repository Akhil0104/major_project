import { useId, useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../../api/client'
import { createRestaurant, updateRestaurant } from '../../../api/restaurantApi'
import type { Restaurant, RestaurantUpdateInput } from '../../../api/types'
import { FormInput, Modal, PrimaryButton, SecondaryButton } from '../../../components/ui'
import {
  COMMON_TIMEZONES,
  validateRestaurantFields,
  type RestaurantFieldErrors,
} from '../restaurantValidation'

type RestaurantFormModalProps = {
  open: boolean
  mode: 'create' | 'edit'
  initialRestaurant?: Restaurant | null
  onClose: () => void
  onSaved: (restaurant: Restaurant) => Promise<void> | void
}

export default function RestaurantFormModal({
  open,
  mode,
  initialRestaurant,
  onClose,
  onSaved,
}: RestaurantFormModalProps) {
  if (!open) return null

  return (
    <RestaurantFormModalContent
      key={`${mode}-${initialRestaurant?.id ?? 'new'}`}
      initialRestaurant={initialRestaurant}
      mode={mode}
      onClose={onClose}
      onSaved={onSaved}
    />
  )
}

function RestaurantFormModalContent({
  mode,
  initialRestaurant,
  onClose,
  onSaved,
}: Omit<RestaurantFormModalProps, 'open'>) {
  const formId = useId()
  const timezoneListId = useId()
  const [name, setName] = useState(mode === 'edit' && initialRestaurant ? initialRestaurant.name : '')
  const [timezone, setTimezone] = useState(
    mode === 'edit' && initialRestaurant ? initialRestaurant.timezone : 'UTC',
  )
  const [currency, setCurrency] = useState(
    mode === 'edit' && initialRestaurant ? initialRestaurant.currency : 'USD',
  )
  const [fieldErrors, setFieldErrors] = useState<RestaurantFieldErrors>({})
  const [apiError, setApiError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return

    const trimmedName = name.trim()
    const trimmedTimezone = timezone.trim()
    const normalizedCurrency = currency.trim().toUpperCase()

    const errors = validateRestaurantFields({
      name: trimmedName,
      timezone: trimmedTimezone,
      currency: normalizedCurrency,
    })
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      setApiError(null)
      return
    }

    if (mode === 'edit') {
      if (!initialRestaurant) return
      const patch: RestaurantUpdateInput = {}
      if (trimmedName !== initialRestaurant.name) patch.name = trimmedName
      if (trimmedTimezone !== initialRestaurant.timezone) patch.timezone = trimmedTimezone
      if (normalizedCurrency !== initialRestaurant.currency) patch.currency = normalizedCurrency

      if (Object.keys(patch).length === 0) {
        setFieldErrors({})
        setApiError('Make at least one change before saving.')
        return
      }

      setSaving(true)
      setFieldErrors({})
      setApiError(null)
      try {
        const updated = await updateRestaurant(initialRestaurant.id, patch)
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
      const created = await createRestaurant({
        name: trimmedName,
        timezone: trimmedTimezone,
        currency: normalizedCurrency,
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
          ? 'Update the restaurant name, IANA timezone, or reporting currency.'
          : 'Set up a new restaurant workspace with its reporting timezone and currency.'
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
                : 'Create restaurant'}
          </PrimaryButton>
        </>
      }
      onClose={saving ? () => undefined : onClose}
      open
      title={mode === 'edit' ? 'Edit restaurant' : 'Add restaurant'}
    >
      <form className="space-y-4" id={formId} noValidate onSubmit={handleSubmit}>
        <FormInput
          disabled={saving}
          error={fieldErrors.name}
          label="Restaurant name"
          maxLength={160}
          onChange={(event) => {
            setName(event.target.value)
            if (fieldErrors.name) setFieldErrors((current) => ({ ...current, name: undefined }))
          }}
          placeholder="Northstar Bistro"
          required
          value={name}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <FormInput
            disabled={saving}
            error={fieldErrors.timezone}
            helperText="Use an IANA timezone such as UTC or America/New_York."
            label="IANA timezone"
            list={timezoneListId}
            maxLength={64}
            onChange={(event) => {
              setTimezone(event.target.value)
              if (fieldErrors.timezone) {
                setFieldErrors((current) => ({ ...current, timezone: undefined }))
              }
            }}
            placeholder="America/New_York"
            required
            value={timezone}
          />
          <datalist id={timezoneListId}>
            {COMMON_TIMEZONES.map((zone) => (
              <option key={zone} value={zone} />
            ))}
          </datalist>

          <FormInput
            className="uppercase"
            disabled={saving}
            error={fieldErrors.currency}
            helperText="3-letter ISO 4217 code (e.g., USD, EUR, INR)."
            label="Currency code"
            maxLength={3}
            onChange={(event) => {
              setCurrency(event.target.value.toUpperCase())
              if (fieldErrors.currency) {
                setFieldErrors((current) => ({ ...current, currency: undefined }))
              }
            }}
            placeholder="USD"
            required
            value={currency}
          />
        </div>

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
