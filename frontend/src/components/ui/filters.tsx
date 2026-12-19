import { CalendarDays, ChevronDown, Filter } from 'lucide-react'
import { FormSelect } from './buttons'

export type DateRangePreset = 'today' | '7d' | 'month' | '30d' | '90d' | 'year' | '365d'

const dateRangeOptions: Array<{ value: DateRangePreset; label: string }> = [
  { value: 'today', label: 'Today' },
  { value: '7d', label: 'Last 7 days' },
  { value: 'month', label: 'This month' },
  { value: '30d', label: 'Last 30 days' },
  { value: '90d', label: 'Last 90 days' },
  { value: 'year', label: 'This year' },
  { value: '365d', label: 'Last 12 months' },
]

export function DateRangeSelector({
  value,
  onChange,
  label = 'Date range',
}: {
  value: DateRangePreset
  onChange: (value: DateRangePreset) => void
  label?: string
}) {
  return (
    <label className="flex min-w-0 items-center gap-2 rounded-lg border border-bm-border bg-white px-2.5 py-2 text-bm-muted shadow-sm transition focus-within:border-bm-blue-600 focus-within:ring-2 focus-within:ring-bm-blue-100 sm:px-3">
      <CalendarDays aria-hidden="true" className="shrink-0 text-bm-blue-700" size={16} />
      <span className="sr-only">{label}</span>
      <select
        aria-label={label}
        className="min-w-0 flex-1 cursor-pointer appearance-none bg-transparent text-xs font-medium text-bm-text outline-none sm:text-[13px]"
        onChange={(event) => {
          const option = dateRangeOptions.find(({ value: optionValue }) => optionValue === event.target.value)
          if (option) onChange(option.value)
        }}
        value={value}
      >
        {dateRangeOptions.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown aria-hidden="true" className="shrink-0 text-slate-400" size={14} />
    </label>
  )
}

export function FilterDropdown({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: string
  options: Array<{ value: string; label: string }>
  onChange: (value: string) => void
}) {
  return (
    <div className="flex min-w-40 items-center gap-2">
      <Filter aria-hidden="true" className="shrink-0 text-bm-muted" size={16} />
      <FormSelect
        aria-label={label}
        className="py-2"
        label={label}
        onChange={(event) => onChange(event.target.value)}
        value={value}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </FormSelect>
    </div>
  )
}
