import {
  ArrowLeft,
  Building2,
  CalendarClock,
  GitBranch,
  Globe2,
  MapPin,
  Pencil,
  Phone,
  Power,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getBranch, updateBranch } from '../../api/branchApi'
import { getApiErrorMessage } from '../../api/client'
import type { Branch } from '../../api/types'
import {
  ConfirmationDialog,
  ErrorState,
  LoadingState,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
} from '../../components/ui'
import BranchFormModal from './components/BranchFormModal'
import { formatRestaurantTimestamp } from './restaurantValidation'
import { useWorkspace } from './useWorkspace'

function BranchDetailPage() {
  const { branchId } = useParams<{ branchId: string }>()
  const {
    restaurant,
    selectedBranchId,
    selectBranch,
    refreshBranches,
  } = useWorkspace()

  const canManageBranches = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [detail, setDetail] = useState<Branch | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [editOpen, setEditOpen] = useState(false)
  const [confirmToggleOpen, setConfirmToggleOpen] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  useEffect(() => {
    if (!branchId) return
    let active = true
    getBranch(restaurant.id, branchId)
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
    return () => {
      active = false
    }
  }, [restaurant.id, branchId, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  async function handleSaved(updated: Branch) {
    setDetail(updated)
    setActionError(null)
    setToast(`Updated branch "${updated.name}".`)
    await refreshBranches()
  }

  async function handleConfirmToggle() {
    if (!detail) return
    const nextActive = !detail.is_active
    setConfirmToggleOpen(false)
    setActionError(null)
    try {
      const updated = await updateBranch(restaurant.id, detail.id, {
        is_active: nextActive,
      })
      setDetail(updated)
      if (!nextActive && selectedBranchId === detail.id) {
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

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center gap-4">
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-bm-blue-700 transition hover:text-bm-navy-900"
          to="/branches"
        >
          <ArrowLeft aria-hidden="true" size={16} />
          Back to branches
        </Link>
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-bm-muted transition hover:text-bm-blue-700"
          to={`/restaurants/${restaurant.id}`}
        >
          <Building2 aria-hidden="true" size={16} />
          Back to {restaurant.name}
        </Link>
      </div>

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {actionError && (
        <ErrorState message={actionError} title="Could not update branch" />
      )}

      {loading && Boolean(branchId) ? (
        <LoadingState label="Loading branch details..." />
      ) : error || !detail ? (
        <ErrorState
          message={error ?? 'Branch could not be loaded.'}
          onRetry={handleRetry}
          title="Unable to load branch details"
        />
      ) : (
        <>
          <PageHeader
            actions={
              <>
                {detail.is_active && (
                  detail.id === selectedBranchId ? (
                    <StatusBadge tone="success">Selected in workspace</StatusBadge>
                  ) : (
                    <SecondaryButton onClick={() => selectBranch(detail.id)}>
                      Select in workspace
                    </SecondaryButton>
                  )
                )}
                {canManageBranches && (
                  <>
                    <SecondaryButton onClick={() => setConfirmToggleOpen(true)}>
                      <Power aria-hidden="true" size={16} />
                      {detail.is_active ? 'Deactivate' : 'Reactivate'}
                    </SecondaryButton>
                    <PrimaryButton onClick={() => setEditOpen(true)}>
                      <Pencil aria-hidden="true" size={16} />
                      Edit branch
                    </PrimaryButton>
                  </>
                )}
              </>
            }
            description={`Branch configuration and contact information for ${restaurant.name}.`}
            eyebrow={`${restaurant.name} · Branch details`}
            title={detail.name}
          />

          {!canManageBranches && (
            <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
              Your membership role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can edit branches.
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              detail={detail.timezone ? 'Branch-specific timezone' : 'Inherited from restaurant'}
              icon={<Globe2 aria-hidden="true" size={18} />}
              label="Timezone"
              value={detail.timezone ?? restaurant.timezone}
            />
            <StatCard
              detail="Branch operating status"
              icon={<GitBranch aria-hidden="true" size={18} />}
              label="Status"
              tone={detail.is_active ? 'success' : 'warning'}
              value={detail.is_active ? 'Active' : 'Inactive'}
            />
            <StatCard
              detail="Contact telephone"
              icon={<Phone aria-hidden="true" size={18} />}
              label="Phone"
              value={detail.phone ?? 'Not set'}
            />
            <StatCard
              detail="Parent restaurant"
              icon={<Building2 aria-hidden="true" size={18} />}
              label="Restaurant"
              value={restaurant.name}
            />
          </div>

          <article className="rounded-xl border border-bm-border bg-white p-6 shadow-bm-card">
            <div className="flex items-center gap-3 border-b border-bm-border pb-4">
              <span className="flex size-10 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
                <GitBranch aria-hidden="true" size={20} />
              </span>
              <div>
                <h3 className="text-base font-semibold text-bm-text">Branch record</h3>
                <p className="text-xs text-bm-muted">
                  Stored and tenant-verified by the BizMind API
                </p>
              </div>
            </div>

            <dl className="mt-5 grid gap-5 sm:grid-cols-2">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Branch ID
                </dt>
                <dd className="mt-1 break-all font-mono text-sm text-bm-text">{detail.id}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Branch name
                </dt>
                <dd className="mt-1 text-sm font-medium text-bm-text">{detail.name}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                  Address
                </dt>
                <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-bm-text">
                  <MapPin aria-hidden="true" className="text-bm-muted" size={15} />
                  {detail.address ?? 'No address recorded'}
                </dd>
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

          <BranchFormModal
            initialBranch={detail}
            mode="edit"
            onClose={() => setEditOpen(false)}
            onSaved={handleSaved}
            open={editOpen}
            restaurantId={restaurant.id}
            restaurantName={restaurant.name}
            restaurantTimezone={restaurant.timezone}
          />

          <ConfirmationDialog
            confirmLabel={detail.is_active ? 'Deactivate branch' : 'Reactivate branch'}
            destructive={detail.is_active}
            message={
              detail.is_active
                ? `Deactivating "${detail.name}" removes it from active branch selection while preserving historical records.`
                : `Reactivating "${detail.name}" restores it for branch selection and operations.`
            }
            onCancel={() => setConfirmToggleOpen(false)}
            onConfirm={() => void handleConfirmToggle()}
            open={confirmToggleOpen}
            title={detail.is_active ? 'Deactivate branch?' : 'Reactivate branch?'}
          />
        </>
      )}
    </section>
  )
}

export default BranchDetailPage
