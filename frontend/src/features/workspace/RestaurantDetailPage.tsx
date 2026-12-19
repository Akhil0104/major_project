import {
  ArrowLeft,
  Building2,
  CalendarClock,
  CheckCircle2,
  CircleDollarSign,
  Eye,
  GitBranch,
  Globe2,
  Pencil,
  Plus,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { getBranches } from '../../api/branchApi'
import { getApiErrorMessage } from '../../api/client'
import { deleteRestaurant, getRestaurant } from '../../api/restaurantApi'
import type { Branch, Restaurant } from '../../api/types'
import {
  ConfirmationDialog,
  DataTable,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
} from '../../components/ui'
import BranchFormModal from './components/BranchFormModal'
import RestaurantFormModal from './components/RestaurantFormModal'
import { formatRestaurantTimestamp } from './restaurantValidation'
import { useWorkspace } from './useWorkspace'

function RestaurantDetailPage() {
  const { restaurantId } = useParams<{ restaurantId: string }>()
  const navigate = useNavigate()
  const {
    selectedRestaurantId,
    selectRestaurant,
    refreshRestaurants,
    refreshBranches,
  } = useWorkspace()
  const [detail, setDetail] = useState<Restaurant | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [branches, setBranches] = useState<Branch[]>([])
  const [branchesLoading, setBranchesLoading] = useState(true)
  const [branchesError, setBranchesError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [editOpen, setEditOpen] = useState(false)
  const [addBranchOpen, setAddBranchOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  useEffect(() => {
    if (!restaurantId) return
    let active = true
    getRestaurant(restaurantId)
      .then((record) => {
        if (active) {
          setDetail(record)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setDetail(null)
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false)
        }
      })

    getBranches(restaurantId)
      .then((items) => {
        if (active) {
          setBranches(items)
          setBranchesError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setBranches([])
          setBranchesError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) {
          setBranchesLoading(false)
        }
      })

    return () => {
      active = false
    }
  }, [restaurantId, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setBranchesLoading(true)
    setBranchesError(null)
    setReloadToken((value) => value + 1)
  }

  function handleOpenBranches() {
    if (!detail) return
    if (detail.id !== selectedRestaurantId) {
      selectRestaurant(detail.id)
    }
    navigate('/branches')
  }

  function handleOpenBranchDetail(branchId: string) {
    if (!detail) return
    if (detail.id !== selectedRestaurantId) {
      selectRestaurant(detail.id)
    }
    navigate(`/branches/${branchId}`)
  }

  async function handleSaved(updated: Restaurant) {
    setDetail(updated)
    setToast(`Updated "${updated.name}".`)
    await refreshRestaurants()
  }

  async function handleConfirmDelete() {
    if (!detail || deleting) return
    setDeleting(true)
    setDeleteError(null)
    try {
      await deleteRestaurant(detail.id)
      setDeleteOpen(false)
      await refreshRestaurants()
      navigate('/restaurants', { replace: true })
    } catch (requestError) {
      setDeleteOpen(false)
      setDeleteError(getApiErrorMessage(requestError))
    } finally {
      setDeleting(false)
    }
  }

  async function handleBranchCreated(created: Branch) {
    setToast(`Created branch "${created.name}".`)
    if (detail) {
      const updatedList = await getBranches(detail.id)
      setBranches(updatedList)
      if (detail.id === selectedRestaurantId) {
        await refreshBranches()
      }
    }
  }

  const branchColumns: Array<DataTableColumn<Branch>> = [
    {
      key: 'name',
      header: 'Branch',
      render: (branch) => (
        <span className="font-semibold text-bm-text">{branch.name}</span>
      ),
    },
    {
      key: 'address',
      header: 'Address',
      render: (branch) => (
        <span className="text-xs text-bm-muted">{branch.address ?? 'No address'}</span>
      ),
    },
    {
      key: 'timezone',
      header: 'Timezone',
      render: (branch) => (
        <span className="text-xs text-bm-muted">
          {branch.timezone ?? `${detail?.timezone ?? 'UTC'} (inherited)`}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (branch) => (
        <StatusBadge tone={branch.is_active ? 'success' : 'neutral'}>
          {branch.is_active ? 'Active' : 'Inactive'}
        </StatusBadge>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (branch) => (
        <SecondaryButton
          className="min-h-8 px-3 py-1 text-xs"
          onClick={() => handleOpenBranchDetail(branch.id)}
        >
          <Eye aria-hidden="true" size={14} />
          Details
        </SecondaryButton>
      ),
    },
  ]

  const canManageBranches = detail?.role === 'owner' || detail?.role === 'manager'

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-bm-blue-700 transition hover:text-bm-navy-900"
          to="/restaurants"
        >
          <ArrowLeft aria-hidden="true" size={16} />
          Back to restaurants
        </Link>
      </div>

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {loading && Boolean(restaurantId) ? (
        <LoadingState label="Loading restaurant details..." />
      ) : error || !detail ? (
        <ErrorState
          message={error ?? 'Restaurant could not be loaded.'}
          onRetry={handleRetry}
          title="Unable to load restaurant details"
        />
      ) : (
        <>
          <PageHeader
            actions={
              <>
                {detail.id !== selectedRestaurantId ? (
                  <SecondaryButton onClick={() => selectRestaurant(detail.id)}>
                    Set as active workspace
                  </SecondaryButton>
                ) : (
                  <StatusBadge tone="success">Active workspace</StatusBadge>
                )}
                <SecondaryButton onClick={handleOpenBranches}>
                  <GitBranch aria-hidden="true" size={16} />
                  Manage branches
                </SecondaryButton>
                {detail.role === 'owner' && (
                  <>
                    <PrimaryButton onClick={() => setEditOpen(true)}>
                      <Pencil aria-hidden="true" size={16} />
                      Edit restaurant
                    </PrimaryButton>
                    <SecondaryButton
                      className="border-red-200 text-bm-critical hover:bg-red-50"
                      onClick={() => {
                        setDeleteError(null)
                        setDeleteOpen(true)
                      }}
                    >
                      <Trash2 aria-hidden="true" size={16} />
                      Delete restaurant
                    </SecondaryButton>
                  </>
                )}
              </>
            }
            description="Review verified restaurant configuration, access role, and branches."
            eyebrow="Restaurant operations"
            title={detail.name}
          />

          {deleteError && (
            <ErrorState
              message={deleteError}
              onRetry={() => setDeleteError(null)}
              title="Could not delete restaurant"
            />
          )}

          {detail.role !== 'owner' && (
            <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
              Your membership role is <span className="font-semibold text-bm-text">{detail.role}</span>. Only restaurant owners can edit restaurant settings.
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              detail="Configured reporting timezone"
              icon={<Globe2 aria-hidden="true" size={18} />}
              label="Timezone"
              value={detail.timezone}
            />
            <StatCard
              detail="ISO 4217 reporting currency"
              icon={<CircleDollarSign aria-hidden="true" size={18} />}
              label="Currency"
              value={detail.currency}
            />
            <StatCard
              detail="Your access level for this tenant"
              icon={<ShieldCheck aria-hidden="true" size={18} />}
              label="Membership role"
              tone="default"
              value={detail.role}
            />
            <StatCard
              detail={
                detail.id === selectedRestaurantId
                  ? 'Currently selected in workspace'
                  : 'Available to activate'
              }
              icon={<CheckCircle2 aria-hidden="true" size={18} />}
              label="Workspace status"
              tone={detail.id === selectedRestaurantId ? 'success' : 'default'}
              value={detail.id === selectedRestaurantId ? 'Active' : 'Inactive'}
            />
          </div>

          <article className="rounded-xl border border-bm-border bg-white p-6 shadow-bm-card">
            <div className="flex items-center gap-3 border-b border-bm-border pb-4">
              <span className="flex size-10 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
                <Building2 aria-hidden="true" size={20} />
              </span>
              <div>
                <h3 className="text-base font-semibold text-bm-text">Restaurant record</h3>
                <p className="text-xs text-bm-muted">
                  Fields stored and verified by the BizMind API
                </p>
              </div>
            </div>

            <dl className="mt-5 grid gap-5 sm:grid-cols-2">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Restaurant ID
                </dt>
                <dd className="mt-1 break-all font-mono text-sm text-bm-text">{detail.id}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Restaurant name
                </dt>
                <dd className="mt-1 text-sm font-medium text-bm-text">{detail.name}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Created
                </dt>
                <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-bm-text">
                  <CalendarClock aria-hidden="true" className="text-bm-muted" size={15} />
                  {formatRestaurantTimestamp(detail.created_at)}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Last updated
                </dt>
                <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-bm-text">
                  <CalendarClock aria-hidden="true" className="text-bm-muted" size={15} />
                  {formatRestaurantTimestamp(detail.updated_at)}
                </dd>
              </div>
            </dl>
          </article>

          <article className="rounded-xl border border-bm-border bg-white p-6 shadow-bm-card">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-bm-border pb-4">
              <div className="flex items-center gap-3">
                <span className="flex size-10 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
                  <GitBranch aria-hidden="true" size={20} />
                </span>
                <div>
                  <h3 className="text-base font-semibold text-bm-text">Branches</h3>
                  <p className="text-xs text-bm-muted">
                    Operating locations linked to {detail.name}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {canManageBranches && (
                  <PrimaryButton
                    className="min-h-9 px-3 py-1.5 text-xs"
                    onClick={() => setAddBranchOpen(true)}
                  >
                    <Plus aria-hidden="true" size={14} />
                    Add branch
                  </PrimaryButton>
                )}
              </div>
            </div>

            {branchesLoading ? (
              <LoadingState label="Loading branches..." />
            ) : branchesError ? (
              <ErrorState
                message={branchesError}
                onRetry={handleRetry}
                title="Could not load branches"
              />
            ) : branches.length === 0 ? (
              <EmptyState
                action={
                  canManageBranches ? (
                    <PrimaryButton onClick={() => setAddBranchOpen(true)}>
                      <Plus aria-hidden="true" size={16} />
                      Add branch
                    </PrimaryButton>
                  ) : undefined
                }
                description={`No branches have been created for ${detail.name} yet.`}
                icon={GitBranch}
                title="No branches for this restaurant"
              />
            ) : (
              <DataTable
                columns={branchColumns}
                getRowKey={(branch) => branch.id}
                rows={branches}
              />
            )}
          </article>

          <RestaurantFormModal
            initialRestaurant={detail}
            mode="edit"
            onClose={() => setEditOpen(false)}
            onSaved={handleSaved}
            open={editOpen}
          />

          <BranchFormModal
            mode="create"
            onClose={() => setAddBranchOpen(false)}
            onSaved={handleBranchCreated}
            open={addBranchOpen}
            restaurantId={detail.id}
            restaurantName={detail.name}
            restaurantTimezone={detail.timezone}
          />

          <ConfirmationDialog
            confirmLabel={deleting ? 'Deleting...' : 'Delete restaurant'}
            destructive
            message={`Permanently delete "${detail.name}" and all of its branches, menu items, sales, inventory, purchases, and analytics records?`}
            onCancel={() => {
              if (!deleting) setDeleteOpen(false)
            }}
            onConfirm={() => void handleConfirmDelete()}
            open={deleteOpen}
            title="Delete restaurant"
          />
        </>
      )}
    </section>
  )
}

export default RestaurantDetailPage
