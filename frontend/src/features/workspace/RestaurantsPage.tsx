import { Building2, Eye, MapPin, Pencil, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { deleteRestaurant } from '../../api/restaurantApi'
import type { Restaurant } from '../../api/types'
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
import RestaurantFormModal from './components/RestaurantFormModal'
import { formatRestaurantTimestamp } from './restaurantValidation'
import { useWorkspace } from './useWorkspace'

const PAGE_SIZE = 10

const roleFilterOptions = [
  { value: 'all', label: 'All roles' },
  { value: 'owner', label: 'Owner' },
  { value: 'manager', label: 'Manager' },
  { value: 'analyst', label: 'Analyst' },
]

function RestaurantsPage() {
  const { restaurants, selectedRestaurantId, selectRestaurant, refreshRestaurants } =
    useWorkspace()

  const [searchQuery, setSearchQuery] = useState('')
  const [roleFilter, setRoleFilter] = useState('all')
  const [page, setPage] = useState(1)
  const [modalMode, setModalMode] = useState<'create' | 'edit' | null>(null)
  const [editingRestaurant, setEditingRestaurant] = useState<Restaurant | null>(null)
  const [deletingRestaurant, setDeletingRestaurant] = useState<Restaurant | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [refreshError, setRefreshError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  const filteredRestaurants = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return restaurants.filter((restaurant) => {
      if (roleFilter !== 'all' && restaurant.role !== roleFilter) {
        return false
      }
      if (!query) return true
      return (
        restaurant.name.toLowerCase().includes(query) ||
        restaurant.timezone.toLowerCase().includes(query) ||
        restaurant.currency.toLowerCase().includes(query) ||
        restaurant.role.toLowerCase().includes(query)
      )
    })
  }, [restaurants, searchQuery, roleFilter])

  const pageCount = Math.max(1, Math.ceil(filteredRestaurants.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const pagedRestaurants = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredRestaurants.slice(start, start + PAGE_SIZE)
  }, [filteredRestaurants, currentPage])

  function handleSearchChange(value: string) {
    setSearchQuery(value)
    setPage(1)
  }

  function handleRoleFilterChange(value: string) {
    setRoleFilter(value)
    setPage(1)
  }

  function clearFilters() {
    setSearchQuery('')
    setRoleFilter('all')
    setPage(1)
  }

  async function handleRefresh() {
    setRefreshing(true)
    setRefreshError(null)
    try {
      await refreshRestaurants()
    } catch (requestError) {
      setRefreshError(getApiErrorMessage(requestError))
    } finally {
      setRefreshing(false)
    }
  }

  async function handleSaved(saved: Restaurant) {
    const wasEdit = modalMode === 'edit'
    await refreshRestaurants()
    if (!wasEdit) {
      selectRestaurant(saved.id)
    }
    setToast(wasEdit ? `Updated "${saved.name}".` : `Created "${saved.name}".`)
  }

  async function handleConfirmDelete() {
    if (!deletingRestaurant || deleting) return
    const target = deletingRestaurant
    setDeleting(true)
    setDeleteError(null)
    try {
      await deleteRestaurant(target.id)
      setDeletingRestaurant(null)
      await refreshRestaurants()
      setToast(`Deleted "${target.name}".`)
    } catch (requestError) {
      setDeletingRestaurant(null)
      setDeleteError(getApiErrorMessage(requestError))
    } finally {
      setDeleting(false)
    }
  }

  const columns: Array<DataTableColumn<Restaurant>> = [
    {
      key: 'name',
      header: 'Restaurant',
      render: (restaurant) => (
        <div className="flex items-center gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
            <Building2 aria-hidden="true" size={17} />
          </span>
          <Link
            className="font-semibold text-bm-text transition hover:text-bm-blue-700"
            to={`/restaurants/${restaurant.id}`}
          >
            {restaurant.name}
          </Link>
        </div>
      ),
    },
    {
      key: 'timezone',
      header: 'Timezone',
      render: (restaurant) => (
        <span className="inline-flex items-center gap-1.5 text-bm-muted">
          <MapPin aria-hidden="true" size={14} />
          {restaurant.timezone}
        </span>
      ),
    },
    {
      key: 'currency',
      header: 'Currency',
      render: (restaurant) => restaurant.currency,
    },
    {
      key: 'role',
      header: 'Your role',
      render: (restaurant) => <StatusBadge tone="info">{restaurant.role}</StatusBadge>,
    },
    {
      key: 'updated_at',
      header: 'Last updated',
      render: (restaurant) => (
        <span className="text-xs text-bm-muted">
          {formatRestaurantTimestamp(restaurant.updated_at ?? restaurant.created_at)}
        </span>
      ),
    },
    {
      key: 'active',
      header: 'Workspace',
      render: (restaurant) =>
        restaurant.id === selectedRestaurantId ? (
          <StatusBadge tone="success">Active</StatusBadge>
        ) : (
          <PrimaryButton
            className="min-h-8 px-3 py-1 text-xs"
            onClick={() => selectRestaurant(restaurant.id)}
          >
            Switch to
          </PrimaryButton>
        ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (restaurant) => (
        <div className="flex items-center gap-2">
          <Link
            className="inline-flex min-h-8 items-center gap-1.5 rounded-lg border border-bm-border bg-white px-3 py-1 text-xs font-semibold text-bm-text transition hover:bg-bm-canvas"
            to={`/restaurants/${restaurant.id}`}
          >
            <Eye aria-hidden="true" size={14} />
            Details
          </Link>
          {restaurant.role === 'owner' && (
            <>
              <SecondaryButton
                aria-label={`Edit ${restaurant.name}`}
                className="min-h-8 px-3 py-1 text-xs"
                onClick={() => {
                  setEditingRestaurant(restaurant)
                  setModalMode('edit')
                }}
              >
                <Pencil aria-hidden="true" size={13} />
                Edit
              </SecondaryButton>
              <SecondaryButton
                aria-label={`Delete ${restaurant.name}`}
                className="min-h-8 border-red-200 px-3 py-1 text-xs text-bm-critical hover:bg-red-50"
                onClick={() => {
                  setDeleteError(null)
                  setDeletingRestaurant(restaurant)
                }}
              >
                <Trash2 aria-hidden="true" size={13} />
                Delete
              </SecondaryButton>
            </>
          )}
        </div>
      ),
    },
  ]

  return (
    <section className="space-y-5">
      <PageHeader
        actions={
          <>
            <SecondaryButton
              disabled={refreshing}
              onClick={() => void handleRefresh()}
            >
              <RefreshCw
                aria-hidden="true"
                className={refreshing ? 'animate-spin' : ''}
                size={15}
              />
              {refreshing ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
            <PrimaryButton
              onClick={() => {
                setEditingRestaurant(null)
                setModalMode('create')
              }}
            >
              <Plus aria-hidden="true" size={16} />
              Add restaurant
            </PrimaryButton>
          </>
        }
        description="View the restaurants you can access, manage restaurant settings, and switch the active workspace."
        eyebrow="Restaurant operations"
        title="Restaurants"
      />

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {refreshError && (
        <ErrorState
          message={refreshError}
          onRetry={() => void handleRefresh()}
          title="Could not refresh restaurants"
        />
      )}

      {deleteError && (
        <ErrorState
          message={deleteError}
          onRetry={() => setDeleteError(null)}
          title="Could not delete restaurant"
        />
      )}

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="w-full sm:max-w-xs">
          <SearchBar
            label="Search restaurants"
            onChange={handleSearchChange}
            placeholder="Search by name, timezone, currency..."
            value={searchQuery}
          />
        </div>
        <FilterDropdown
          label="Role"
          onChange={handleRoleFilterChange}
          options={roleFilterOptions}
          value={roleFilter}
        />
      </div>

      {restaurants.length > 0 && filteredRestaurants.length === 0 ? (
        <EmptyState
          action={<SecondaryButton onClick={clearFilters}>Clear filters</SecondaryButton>}
          description="No accessible restaurants match your current search or role filter."
          title="No matching restaurants"
        />
      ) : (
        <>
          <DataTable
            columns={columns}
            emptyDescription="Create a restaurant to begin setting up your BizMind workspace."
            emptyTitle="No restaurants available"
            getRowKey={(restaurant) => restaurant.id}
            rows={pagedRestaurants}
          />
          {filteredRestaurants.length > 0 && (
            <Pagination
              onPageChange={setPage}
              page={currentPage}
              pageSize={PAGE_SIZE}
              totalItems={filteredRestaurants.length}
            />
          )}
        </>
      )}

      <RestaurantFormModal
        initialRestaurant={editingRestaurant}
        mode={modalMode === 'edit' ? 'edit' : 'create'}
        onClose={() => setModalMode(null)}
        onSaved={handleSaved}
        open={modalMode !== null}
      />

      <ConfirmationDialog
        confirmLabel={deleting ? 'Deleting...' : 'Delete restaurant'}
        destructive
        message={
          deletingRestaurant
            ? `Permanently delete "${deletingRestaurant.name}" and all of its branches, menu items, sales, inventory, purchases, and analytics records?`
            : ''
        }
        onCancel={() => {
          if (!deleting) setDeletingRestaurant(null)
        }}
        onConfirm={() => void handleConfirmDelete()}
        open={deletingRestaurant !== null}
        title="Delete restaurant"
      />
    </section>
  )
}

export default RestaurantsPage
