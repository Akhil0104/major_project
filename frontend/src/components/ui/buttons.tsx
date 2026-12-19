import { useId, type InputHTMLAttributes, type SelectHTMLAttributes } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement>

const buttonBase =
  'bm-button inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-colors focus-visible:outline-bm-blue-600 disabled:cursor-not-allowed disabled:opacity-50'

export function PrimaryButton({ className = '', ...props }: ButtonProps) {
  return (
    <button
      className={`${buttonBase} bg-bm-blue-700 text-white shadow-sm hover:bg-bm-navy-900 ${className}`}
      type="button"
      {...props}
    />
  )
}

export function SecondaryButton({ className = '', ...props }: ButtonProps) {
  return (
    <button
      className={`${buttonBase} border border-bm-border bg-white text-bm-text hover:bg-bm-canvas ${className}`}
      type="button"
      {...props}
    />
  )
}

type FormInputProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string
  error?: string
  helperText?: string
}

export function FormInput({
  id,
  label,
  error,
  helperText,
  className = '',
  ...props
}: FormInputProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const descriptionId = `${inputId}-description`

  return (
    <div className="space-y-1.5">
      <label className="block text-sm font-medium text-bm-text" htmlFor={inputId}>
        {label}
      </label>
      <input
        aria-describedby={error || helperText ? descriptionId : undefined}
        aria-invalid={Boolean(error)}
        className={`auth-input bm-control min-h-10 w-full rounded-lg border border-bm-border bg-white px-3 py-2 text-sm text-bm-text shadow-sm outline-none transition placeholder:text-slate-400 focus:border-bm-blue-600 focus:ring-4 focus:ring-bm-blue-100 ${className}`}
        id={inputId}
        {...props}
      />
      {(error || helperText) && (
        <p
          className={`text-xs ${error ? 'text-bm-critical' : 'text-bm-muted'}`}
          id={descriptionId}
          role={error ? 'alert' : undefined}
        >
          {error ?? helperText}
        </p>
      )}
    </div>
  )
}

type FormSelectProps = SelectHTMLAttributes<HTMLSelectElement> & {
  label: string
  error?: string
  helperText?: string
  children: ReactNode
}

export function FormSelect({
  id,
  label,
  error,
  helperText,
  className = '',
  children,
  ...props
}: FormSelectProps) {
  const generatedId = useId()
  const selectId = id ?? generatedId
  const descriptionId = `${selectId}-description`

  return (
    <div className="space-y-1.5">
      <label className="block text-sm font-medium text-bm-text" htmlFor={selectId}>
        {label}
      </label>
      <select
        aria-describedby={error || helperText ? descriptionId : undefined}
        aria-invalid={Boolean(error)}
        className={`auth-input bm-control min-h-10 w-full rounded-lg border border-bm-border bg-white px-3 py-2 text-sm text-bm-text shadow-sm outline-none transition focus:border-bm-blue-600 focus:ring-4 focus:ring-bm-blue-100 ${className}`}
        id={selectId}
        {...props}
      >
        {children}
      </select>
      {(error || helperText) && (
        <p
          className={`text-xs ${error ? 'text-bm-critical' : 'text-bm-muted'}`}
          id={descriptionId}
          role={error ? 'alert' : undefined}
        >
          {error ?? helperText}
        </p>
      )}
    </div>
  )
}
