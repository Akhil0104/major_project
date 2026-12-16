import { useId, useState, type FormEvent } from 'react'
import { createBranch, updateBranch } from '../../../api/branchApi'
import { getApiErrorMessage } from '../../../api/client'
import type { Branch, BranchUpdateInput } from '../../../api/types'
import { FormInput, Modal, PrimaryButton, SecondaryButton } from '../../../components/ui'
import { validateBranchFields, type BranchFieldErrors } from '../branchValidation'
import { COMMON_TIMEZONES } from '../restaurantValidation'

type BranchFormModalProps = {
  open: boolean
  mode: 'create' | 'edit'
  restaurantId: string
  restaurantName: string
  restaurantTimezone: string
  initialBranch?: Branch | null
  onClose: () => void
  onSaved: (branch: Branch) => Promise<void> | void
}

export default function BranchFormModal({
  open,
  mode,
  restaurantId,
  restaurantName,
  restaurantTimezone,
  initialBranch,
  onClose,
  onSaved,
}: BranchFormModalProps) {
  if (!open) return null

  return (
    <BranchFormModalContent
      key={`${mode}-${restaurantId}-${initialBranch?.id ?? 'new'}`}
      initialBranch={initialBranch}
      mode={mode}
      onClose={onClose}
      onSaved={onSaved}
      restaurantId={restaurantId}
      restaurantName={restaurantName}
      restaurantTimezone={restaurantTimezone}
    />
  )
}

function BranchFormModalContent({
  mode,
  restaurantId,
  restaurantName,
  restaurantTimezone,
  initialBranch,
  onClose,
  onSaved,
}: Omit<BranchFormModalProps, 'open'>) {
  const formId = useId()
  const timezoneListId = useId()
  const [name, setName] = useState(mode === 'edit' && initialBranch ? initialBranch.name : '')
  const [timezone, setTimezone] = useState(
    mode === 'edit' && initialBranch ? (initialBranch.timezone ?? '') : '',
  )
  const [address, setAddress] = useState(
    mode === 'edit' && initialBranch ? (initialBranch.address ?? '') : '',
  )
  const [phone, setPhone] = useState(
    mode === 'edit' && initialBranch ? (initialBranch.phone ?? '') : '',
  )
  const [fieldErrors, setFieldErrors] = useState<BranchFieldErrors>({})
  const [apiError, setApiError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return

    const trimmedName = name.trim()
    const trimmedTimezone = timezone.trim()
    const trimmedAddress = address.trim()
    const trimmedPhone = phone.trim()

    const errors = validateBranchFields({
      name: trimmedName,
      timezone: trimmedTimezone,
      address: trimmedAddress,
      phone: trimmedPhone,
    })
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      setApiError(null)
      return
    }

    if (mode === 'edit') {
      if (!initialBranch) return
      const patch: BranchUpdateInput = {}
      const nextTimezone = trimmedTimezone || null
      const nextAddress = trimmedAddress || null
      const nextPhone = trimmedPhone || null

      if (trimmedName !== initialBranch.name) patch.name = trimmedName
      if (nextTimezone !== initialBranch.timezone) patch.timezone = nextTimezone
      if (nextAddress !== initialBranch.address) patch.address = nextAddress
      if (nextPhone !== initialBranch.phone) patch.phone = nextPhone

      if (Object.keys(patch).length === 0) {
        setFieldErrors({})
        setApiError('Make at least one change before saving.')
        return
      }

      setSaving(true)
      setFieldErrors({})
      setApiError(null)
      try {
        const updated = await updateBranch(restaurantId, initialBranch.id, patch)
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
      const created = await createBranch(restaurantId, {
        name: trimmedName,
        timezone: trimmedTimezone || null,
        address: trimmedAddress || null,
        phone: trimmedPhone || null,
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
          ? `Update branch details for ${restaurantName}.`
          : `Create a new branch under ${restaurantName}. Fields marked with * are required.`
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
                : 'Create branch'}
          </PrimaryButton>
        </>
      }
      onClose={saving ? () => undefined : onClose}
      open
      title={mode === 'edit' ? 'Edit branch' : 'Add branch'}
    >
      <form className="space-y-4" id={formId} noValidate onSubmit={handleSubmit}>
        <FormInput
          disabled={saving}
          error={fieldErrors.name}
          helperText="Required. Must be unique within this restaurant."
          label="Branch name *"
          maxLength={160}
          onChange={(event) => {
            setName(event.target.value)
            if (fieldErrors.name) setFieldErrors((current) => ({ ...current, name: undefined }))
          }}
          placeholder="Downtown Flagship"
          required
          value={name}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <FormInput
            disabled={saving}
            error={fieldErrors.timezone}
            helperText={`Optional. Defaults to ${restaurantTimezone}.`}
            label="IANA timezone (optional)"
            list={timezoneListId}
            maxLength={64}
            onChange={(event) => {
              setTimezone(event.target.value)
              if (fieldErrors.timezone) {
                setFieldErrors((current) => ({ ...current, timezone: undefined }))
              }
            }}
            placeholder={restaurantTimezone}
            value={timezone}
          />
          <datalist id={timezoneListId}>
            {COMMON_TIMEZONES.map((zone) => (
              <option key={zone} value={zone} />
            ))}
          </datalist>

          <FormInput
            disabled={saving}
            error={fieldErrors.phone}
            helperText="Optional contact phone number."
            label="Phone (optional)"
            maxLength={32}
            onChange={(event) => {
              setPhone(event.target.value)
              if (fieldErrors.phone) setFieldErrors((current) => ({ ...current, phone: undefined }))
            }}
            placeholder="+1-555-0100"
            value={phone}
          />
        </div>

        <FormInput
          disabled={saving}
          error={fieldErrors.address}
          helperText="Optional street or location address."
          label="Address (optional)"
          maxLength={320}
          onChange={(event) => {
            setAddress(event.target.value)
            if (fieldErrors.address) {
              setFieldErrors((current) => ({ ...current, address: undefined }))
            }
          }}
          placeholder="100 Main St, Suite 2B"
          value={address}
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
