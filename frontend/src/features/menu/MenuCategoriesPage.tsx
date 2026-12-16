import {
  ArrowLeft,
  ArrowUpDown,
  FolderTree,
  Pencil,
  Plus,
  Power,
  RefreshCw,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getMenuCategories, updateMenuCategory } from '../../api/menuCategoryApi'
import type { MenuCategory } from '../../api/types'
import {
  ConfirmationDialog,
  DataTable,
  EmptyState,
  ErrorState,
  FilterDropdown,
  PageHeader,
  Pagination,
  PrimaryButton,
  SearchBar,
  SecondaryButton,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
} from '../../components/ui'
import { TableSkeleton } from '../../components/Skeletons'
import { formatRestaurantTimestamp } from '../workspace/restaurantValidation'
import { useWorkspace } from '../workspace/useWorkspace'
import CategoryFormModal from './components/CategoryFormModal'

const PAGE_SIZE = 10

const statusFilterOptions = [
  { value: 'all', label: 'All statuses' },
  { value: 'active', label: 'Active' },
  { value: 'inactive', label: 'Inactive' },
]

function MenuCategoriesPage() {
  const { restaurant, selectedBranch } = useWorkspace()
  const canManageCategories = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [categories, setCategories] = useState<MenuCategory[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc')
  const [page, setPage] = useState(1)

  const [modalMode, setModalMode] = useState<'create' | 'edit' | null>(null)
  const [editingCategory, setEditingCategory] = useState<MenuCategory | null>(null)
  const [togglingCategory, setTogglingCategory] = useState<MenuCategory | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    getMenuCategories(restaurant.id)
      .then((items) => {
        if (active) {
          setCategories(items)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setCategories([])
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [restaurant.id, reloadToken])

  const refreshCategories = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const items = await getMenuCategories(restaurant.id)
      setCategories(items)
      setError(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  const filteredCategories = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    const matching = categories.filter((category) => {
      if (statusFilter === 'active' && !category.is_active) return false
      if (statusFilter === 'inactive' && category.is_active) return false
      if (!query) return true
      return (
        category.name.toLowerCase().includes(query) ||
        (category.description ?? '').toLowerCase().includes(query)
      )
    })

    return [...matching].sort((left, right) => {
      const orderDiff =
        sortDirection === 'asc'
          ? left.display_order - right.display_order
          : right.display_order - left.display_order
      if (orderDiff !== 0) return orderDiff
      return left.name.localeCompare(right.name)
    })
  }, [categories, searchQuery, statusFilter, sortDirection])

  const pageCount = Math.max(1, Math.ceil(filteredCategories.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const pagedCategories = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredCategories.slice(start, start + PAGE_SIZE)
  }, [filteredCategories, currentPage])

  function clearFilters() {
    setSearchQuery('')
    setStatusFilter('all')
    setPage(1)
  }

  async function handleSaved(saved: MenuCategory) {
    const wasEdit = modalMode === 'edit'
    await refreshCategories()
    setActionError(null)
    setToast(wasEdit ? `Updated category "${saved.name}".` : `Created category "${saved.name}".`)
  }

  async function handleConfirmToggle() {
    if (!togglingCategory) return
    const target = togglingCategory
    const nextActive = !target.is_active
    setTogglingCategory(null)
    setActionError(null)
    try {
      const updated = await updateMenuCategory(restaurant.id, target.id, {
        is_active: nextActive,
      })
      await refreshCategories()
      setToast(
        nextActive
          ? `Reactivated category "${updated.name}".`
          : `Deactivated category "${updated.name}".`,
      )
    } catch (requestError) {
      setActionError(getApiErrorMessage(requestError))
    }
  }

  const columns: Array<DataTableColumn<MenuCategory>> = [
    {
      key: 'display_order',
      header: 'Display order',
      render: (category) => (
        <span className="inline-flex min-w-9 items-center justify-center rounded-md bg-slate-100 px-2.5 py-1 font-mono text-xs font-semibold text-bm-text">
          {category.display_order}
        </span>
      ),
    },
    {
      key: 'name',
      header: 'Category',
      render: (category) => (
        <div className="flex items-center gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
            <FolderTree aria-hidden="true" size={17} />
          </span>
          <div className="min-w-0">
            <p className="font-semibold text-bm-text">{category.name}</p>
            {category.description && (
              <p className="max-w-md truncate text-xs text-bm-muted">{category.description}</p>
            )}
          </div>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (category) => (
        <StatusBadge tone={category.is_active ? 'success' : 'neutral'}>
          {category.is_active ? 'Active' : 'Inactive'}
        </StatusBadge>
      ),
    },
    {
      key: 'updated_at',
      header: 'Last updated',
      render: (category) => (
        <span className="text-xs text-bm-muted">
          {formatRestaurantTimestamp(category.updated_at ?? category.created_at)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (category) =>
        canManageCategories ? (
          <div className="flex flex-wrap items-center gap-2">
            <SecondaryButton
              aria-label={`Edit ${category.name}`}
              className="min-h-8 px-3 py-1 text-xs"
              onClick={() => {
                setEditingCategory(category)
                setModalMode('edit')
              }}
            >
              <Pencil aria-hidden="true" size={13} />
              Edit
            </SecondaryButton>
            <SecondaryButton
              aria-label={`${category.is_active ? 'Deactivate' : 'Reactivate'} ${category.name}`}
              className="min-h-8 px-3 py-1 text-xs"
              onClick={() => setTogglingCategory(category)}
            >
              <Power aria-hidden="true" size={13} />
              {category.is_active ? 'Deactivate' : 'Reactivate'}
            </SecondaryButton>
          </div>
        ) : (
          <span className="text-xs text-bm-muted">View only</span>
        ),
    },
  ]

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-bm-blue-700 transition hover:text-bm-navy-900"
          to="/menu"
        >
          <ArrowLeft aria-hidden="true" size={16} />
          Back to Menu Management
        </Link>
      </div>

      <PageHeader
        actions={
          <>
            <SecondaryButton
              disabled={loading}
              onClick={() => void refreshCategories()}
            >
              <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={15} />
              {loading ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
            {canManageCategories && (
              <PrimaryButton
                onClick={() => {
                  setEditingCategory(null)
                  setModalMode('create')
                }}
              >
                <Plus aria-hidden="true" size={16} />
                Add category
              </PrimaryButton>
            )}
          </>
        }
        description={`Organize menu categories and display order for ${restaurant.name}.`}
        eyebrow={`${restaurant.name} · Menu operations`}
        title="Menu Categories"
      />

      {selectedBranch && (
        <div className="rounded-xl border border-bm-border bg-bm-blue-100/40 px-4 py-2.5 text-xs text-bm-muted">
          Menu categories are shared across all branches of{' '}
          <span className="font-semibold text-bm-text">{restaurant.name}</span>.
        </div>
      )}

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {actionError && (
        <ErrorState message={actionError} title="Could not update category" />
      )}

      {!canManageCategories && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
          Your role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can manage menu categories.
        </div>
      )}

      {loading && categories.length === 0 ? (
        <TableSkeleton columns={5} label="Loading menu categories..." rows={4} />
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={handleRetry}
          title="Could not load menu categories"
        />
      ) : categories.length === 0 ? (
        <EmptyState
          action={
            canManageCategories ? (
              <PrimaryButton
                onClick={() => {
                  setEditingCategory(null)
                  setModalMode('create')
                }}
              >
                <Plus aria-hidden="true" size={16} />
                Add your first category
              </PrimaryButton>
            ) : undefined
          }
          description={`No menu categories have been created for ${restaurant.name} yet.`}
          icon={FolderTree}
          title="No categories yet"
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="w-full sm:max-w-xs">
              <SearchBar
                label="Search categories"
                onChange={(value) => {
                  setSearchQuery(value)
                  setPage(1)
                }}
                placeholder="Search by name or description..."
                value={searchQuery}
              />
            </div>
            <div className="flex flex-wrap items-end gap-3">
              <FilterDropdown
                label="Status"
                onChange={(value) => {
                  setStatusFilter(value)
                  setPage(1)
                }}
                options={statusFilterOptions}
                value={statusFilter}
              />
              <SecondaryButton
                onClick={() =>
                  setSortDirection((current) => (current === 'asc' ? 'desc' : 'asc'))
                }
              >
                <ArrowUpDown aria-hidden="true" size={15} />
                {sortDirection === 'asc' ? 'Order: Ascending' : 'Order: Descending'}
              </SecondaryButton>
            </div>
          </div>

          {filteredCategories.length === 0 ? (
            <EmptyState
              action={<SecondaryButton onClick={clearFilters}>Clear filters</SecondaryButton>}
              description="No categories match your current search or status filter."
              title="No matching categories"
            />
          ) : (
            <>
              <DataTable
                columns={columns}
                getRowKey={(category) => category.id}
                rows={pagedCategories}
              />
              <Pagination
                onPageChange={setPage}
                page={currentPage}
                pageSize={PAGE_SIZE}
                totalItems={filteredCategories.length}
              />
            </>
          )}
        </>
      )}

      <CategoryFormModal
        initialCategory={editingCategory}
        mode={modalMode === 'edit' ? 'edit' : 'create'}
        onClose={() => setModalMode(null)}
        onSaved={handleSaved}
        open={modalMode !== null}
        restaurantId={restaurant.id}
        restaurantName={restaurant.name}
      />

      <ConfirmationDialog
        confirmLabel={
          togglingCategory?.is_active ? 'Deactivate category' : 'Reactivate category'
        }
        destructive={Boolean(togglingCategory?.is_active)}
        message={
          togglingCategory?.is_active
            ? `Deactivating "${togglingCategory.name}" hides it from active category selection while keeping existing menu item associations intact.`
            : `Reactivating "${togglingCategory?.name ?? ''}" makes it active again for menu organization.`
        }
        onCancel={() => setTogglingCategory(null)}
        onConfirm={() => void handleConfirmToggle()}
        open={togglingCategory !== null}
        title={togglingCategory?.is_active ? 'Deactivate category?' : 'Reactivate category?'}
      />
    </section>
  )
}

export default MenuCategoriesPage
