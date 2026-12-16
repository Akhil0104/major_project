import {
  Eye,
  GitBranch,
  MapPin,
  Pencil,
  Phone,
  Plus,
  Power,
  RefreshCw,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { updateBranch } from '../../api/branchApi'
import { getApiErrorMessage } from '../../api/client'
import type { Branch } from '../../api/types'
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
import BranchFormModal from './components/BranchFormModal'
import { useWorkspace } from './useWorkspace'

const PAGE_SIZE = 10

const statusFilterOptions = [
  { value: 'all', label: 'All statuses' },
  { value: 'active', label: 'Active' },
  { value: 'inactive', label: 'Inactive' },
]

function BranchesPage() {
  const {
    restaurant,
    branches,
    branchesLoading,
    branchesError,
    selectedBranchId,
    selectBranch,
    refreshBranches,
  } = useWorkspace()

  const canManageBranches = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [page, setPage] = useState(1)
  const [modalMode, setModalMode] = useState<'create' | 'edit' | null>(null)
  const [editingBranch, setEditingBranch] = useState<Branch | null>(null)
  const [togglingBranch, setTogglingBranch] = useState<Branch | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  const filteredBranches = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return branches.filter((branch) => {
      if (statusFilter === 'active' && !branch.is_active) return false
      if (statusFilter === 'inactive' && branch.is_active) return false
      if (!query) return true
      return (
        branch.name.toLowerCase().includes(query) ||
        (branch.address ?? '').toLowerCase().includes(query) ||
        (branch.phone ?? '').toLowerCase().includes(query) ||
        (branch.timezone ?? restaurant.timezone).toLowerCase().includes(query)
      )
    })
  }, [branches, searchQuery, statusFilter, restaurant.timezone])

  const pageCount = Math.max(1, Math.ceil(filteredBranches.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const pagedBranches = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredBranches.slice(start, start + PAGE_SIZE)
  }, [filteredBranches, currentPage])

  function clearFilters() {
    setSearchQuery('')
    setStatusFilter('all')
    setPage(1)
  }

  async function handleSaved(saved: Branch) {
    const wasEdit = modalMode === 'edit'
    await refreshBranches()
    if (!wasEdit && saved.is_active) {
      selectBranch(saved.id)
    }
    setActionError(null)
    setToast(wasEdit ? `Updated branch "${saved.name}".` : `Created branch "${saved.name}".`)
  }

  async function handleConfirmToggle() {
    if (!togglingBranch) return
    const target = togglingBranch
    const nextActive = !target.is_active
    setTogglingBranch(null)
    setActionError(null)
    try {
      const updated = await updateBranch(restaurant.id, target.id, {
        is_active: nextActive,
      })
      if (!nextActive && selectedBranchId === target.id) {
        selectBranch('')
      }
      await refreshBranches()
      setToast(
        nextActive
          ? `Reactivated branch "${updated.name}".`
          : `Deactivated branch "${updated.name}".`,
      )
    } catch (requestError) {
      setActionError(getApiErrorMessage(requestError))
    }
  }

  const columns: Array<DataTableColumn<Branch>> = [
    {
      key: 'name',
      header: 'Branch',
      render: (branch) => (
        <div className="flex items-center gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
            <GitBranch aria-hidden="true" size={17} />
          </span>
          <div>
            <Link
              className="font-semibold text-bm-text transition hover:text-bm-blue-700"
              to={`/branches/${branch.id}`}
            >
              {branch.name}
            </Link>
            <p className="text-xs text-bm-muted">{restaurant.name}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'contact',
      header: 'Location & contact',
      render: (branch) => (
        <div className="space-y-0.5 text-xs text-bm-muted">
          <p className="inline-flex items-center gap-1.5 text-bm-text">
            <MapPin aria-hidden="true" className="text-bm-muted" size={13} />
            {branch.address ?? 'No address recorded'}
          </p>
          {branch.phone && (
            <p className="flex items-center gap-1.5">
              <Phone aria-hidden="true" size={12} />
              {branch.phone}
            </p>
          )}
        </div>
      ),
    },
    {
      key: 'timezone',
      header: 'Timezone',
      render: (branch) => (
        <span className="text-xs text-bm-muted">
          {branch.timezone ?? `${restaurant.timezone} (inherited)`}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (branch) => (
        <div className="flex flex-wrap items-center gap-1.5">
          <StatusBadge tone={branch.is_active ? 'success' : 'neutral'}>
            {branch.is_active ? 'Active' : 'Inactive'}
          </StatusBadge>
          {branch.id === selectedBranchId && branch.is_active && (
            <StatusBadge tone="info">Selected</StatusBadge>
          )}
        </div>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (branch) => (
        <div className="flex flex-wrap items-center gap-2">
          <Link
            className="inline-flex min-h-8 items-center gap-1.5 rounded-lg border border-bm-border bg-white px-3 py-1 text-xs font-semibold text-bm-text transition hover:bg-bm-canvas"
            to={`/branches/${branch.id}`}
          >
            <Eye aria-hidden="true" size={14} />
            Details
          </Link>
          {branch.is_active && branch.id !== selectedBranchId && (
            <SecondaryButton
              className="min-h-8 px-3 py-1 text-xs"
              onClick={() => selectBranch(branch.id)}
            >
              Select
            </SecondaryButton>
          )}
          {canManageBranches && (
            <>
              <SecondaryButton
                aria-label={`Edit ${branch.name}`}
                className="min-h-8 px-3 py-1 text-xs"
                onClick={() => {
                  setEditingBranch(branch)
                  setModalMode('edit')
                }}
              >
                <Pencil aria-hidden="true" size={13} />
                Edit
              </SecondaryButton>
              <SecondaryButton
                aria-label={`${branch.is_active ? 'Deactivate' : 'Reactivate'} ${branch.name}`}
                className="min-h-8 px-3 py-1 text-xs"
                onClick={() => setTogglingBranch(branch)}
              >
                <Power aria-hidden="true" size={13} />
                {branch.is_active ? 'Deactivate' : 'Reactivate'}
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
              disabled={branchesLoading}
              onClick={() => void refreshBranches()}
            >
              <RefreshCw
                aria-hidden="true"
                className={branchesLoading ? 'animate-spin' : ''}
                size={15}
              />
              {branchesLoading ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
            {canManageBranches && (
              <PrimaryButton
                onClick={() => {
                  setEditingBranch(null)
                  setModalMode('create')
                }}
              >
                <Plus aria-hidden="true" size={16} />
                Add branch
              </PrimaryButton>
            )}
          </>
        }
        description={`Create and manage operating locations for ${restaurant.name}.`}
        eyebrow={`${restaurant.name} · Restaurant operations`}
        title="Branches"
      />

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {actionError && (
        <ErrorState
          message={actionError}
          title="Could not update branch"
        />
      )}

      {!canManageBranches && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
          Your role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can add or edit branches.
        </div>
      )}

      {branchesLoading && branches.length === 0 ? (
        <TableSkeleton columns={5} label="Loading branches..." rows={4} />
      ) : branchesError ? (
        <ErrorState
          message={branchesError}
          onRetry={() => void refreshBranches()}
          title="Could not load branches"
        />
      ) : branches.length === 0 ? (
        <EmptyState
          action={
            canManageBranches ? (
              <PrimaryButton
                onClick={() => {
                  setEditingBranch(null)
                  setModalMode('create')
                }}
              >
                <Plus aria-hidden="true" size={16} />
                Add your first branch
              </PrimaryButton>
            ) : undefined
          }
          description={`No branches have been created for ${restaurant.name} yet.`}
          icon={GitBranch}
          title="No branches yet"
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="w-full sm:max-w-xs">
              <SearchBar
                label="Search branches"
                onChange={(value) => {
                  setSearchQuery(value)
                  setPage(1)
                }}
                placeholder="Search by name, address, phone..."
                value={searchQuery}
              />
            </div>
            <FilterDropdown
              label="Status"
              onChange={(value) => {
                setStatusFilter(value)
                setPage(1)
              }}
              options={statusFilterOptions}
              value={statusFilter}
            />
          </div>

          {filteredBranches.length === 0 ? (
            <EmptyState
              action={<SecondaryButton onClick={clearFilters}>Clear filters</SecondaryButton>}
              description="No branches match your current search or status filter."
              title="No matching branches"
            />
          ) : (
            <>
              <DataTable
                columns={columns}
                getRowKey={(branch) => branch.id}
                rows={pagedBranches}
              />
              <Pagination
                onPageChange={setPage}
                page={currentPage}
                pageSize={PAGE_SIZE}
                totalItems={filteredBranches.length}
              />
            </>
          )}
        </>
      )}

      <BranchFormModal
        initialBranch={editingBranch}
        mode={modalMode === 'edit' ? 'edit' : 'create'}
        onClose={() => setModalMode(null)}
        onSaved={handleSaved}
        open={modalMode !== null}
        restaurantId={restaurant.id}
        restaurantName={restaurant.name}
        restaurantTimezone={restaurant.timezone}
      />

      <ConfirmationDialog
        confirmLabel={togglingBranch?.is_active ? 'Deactivate branch' : 'Reactivate branch'}
        destructive={Boolean(togglingBranch?.is_active)}
        message={
          togglingBranch?.is_active
            ? `Deactivating "${togglingBranch.name}" hides it from active branch selection while preserving historical records.`
            : `Reactivating "${togglingBranch?.name ?? ''}" restores it for branch selection and operations.`
        }
        onCancel={() => setTogglingBranch(null)}
        onConfirm={() => void handleConfirmToggle()}
        open={togglingBranch !== null}
        title={togglingBranch?.is_active ? 'Deactivate branch?' : 'Reactivate branch?'}
      />
    </section>
  )
}

export default BranchesPage
