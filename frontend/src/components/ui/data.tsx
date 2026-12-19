import { Search, X } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { SecondaryButton } from './buttons'
import { EmptyState } from './display'

export function SearchBar({
  label = 'Search',
  value,
  onChange,
  placeholder = 'Search...',
}: {
  label?: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
}) {
  const searchId = useId()

  return (
    <div className="relative min-w-48">
      <label className="sr-only" htmlFor={searchId}>
        {label}
      </label>
      <Search
        aria-hidden="true"
        className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-bm-muted"
        size={17}
      />
      <input
        autoComplete="off"
        className="min-h-10 w-full rounded-lg border border-bm-border bg-white py-2 pl-9 pr-9 text-sm text-bm-text shadow-sm outline-none placeholder:text-slate-400 focus:border-bm-blue-600 focus:ring-4 focus:ring-bm-blue-100"
        id={searchId}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        type="search"
        value={value}
      />
      {value && (
        <button
          aria-label="Clear search"
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-bm-muted hover:bg-bm-canvas"
          onClick={() => onChange('')}
          type="button"
        >
          <X aria-hidden="true" size={15} />
        </button>
      )}
    </div>
  )
}

export type DataTableColumn<T> = {
  key: string
  header: string
  render: (row: T) => ReactNode
  className?: string
}

export function DataTable<T>({
  columns,
  rows,
  getRowKey,
  emptyTitle = 'No records found',
  emptyDescription = 'There are no records to show here yet.',
}: {
  columns: Array<DataTableColumn<T>>
  rows: T[]
  getRowKey: (row: T) => string
  emptyTitle?: string
  emptyDescription?: string
}) {
  if (rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />
  }

  return (
    <div className="bm-operation-table bm-table overflow-x-auto rounded-xl border border-bm-border bg-white shadow-sm">
      <table className="min-w-full divide-y divide-bm-border text-left text-sm">
        <thead className="sticky top-0 z-10 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-bm-muted">
          <tr>
            {columns.map((column) => (
              <th className={`whitespace-nowrap px-4 py-3 ${column.className ?? ''}`} key={column.key} scope="col">
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-bm-border tabular-nums">
          {rows.map((row) => (
            <tr className="bm-table-row transition-colors hover:bg-slate-50/70" key={getRowKey(row)}>
              {columns.map((column) => (
                <td className={`whitespace-nowrap px-4 py-3.5 text-bm-text ${column.className ?? ''}`} key={column.key}>
                  {column.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Pagination({
  page,
  pageSize,
  totalItems,
  onPageChange,
}: {
  page: number
  pageSize: number
  totalItems: number
  onPageChange: (page: number) => void
}) {
  const safePageSize = Math.max(1, Math.trunc(pageSize))
  const pageCount = Math.max(1, Math.ceil(totalItems / safePageSize))
  const currentPage = Math.min(Math.max(1, Math.trunc(page)), pageCount)
  const firstItem = totalItems === 0 ? 0 : (currentPage - 1) * safePageSize + 1
  const lastItem = Math.min(currentPage * safePageSize, totalItems)

  return (
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-3 py-3">
      <p className="text-xs text-bm-muted">
        Showing <span className="font-semibold text-bm-text">{firstItem}–{lastItem}</span> of{' '}
        <span className="font-semibold text-bm-text">{totalItems}</span>
      </p>
      <div className="flex items-center gap-2">
        <SecondaryButton
          aria-label="Previous page"
          className="min-h-9 px-3 py-1.5 text-xs"
          disabled={currentPage <= 1}
          onClick={() => onPageChange(Math.max(1, currentPage - 1))}
        >
          Previous
        </SecondaryButton>
        <span aria-current="page" className="px-2 text-xs font-medium text-bm-text">
          Page {currentPage} of {pageCount}
        </span>
        <SecondaryButton
          aria-label="Next page"
          className="min-h-9 px-3 py-1.5 text-xs"
          disabled={currentPage >= pageCount}
          onClick={() => onPageChange(Math.min(pageCount, currentPage + 1))}
        >
          Next
        </SecondaryButton>
      </div>
    </nav>
  )
}
