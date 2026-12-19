import { Lightbulb, RefreshCw } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getRecommendations } from '../../api/intelligenceApi'
import type { ActionRecommendation, RecommendationsData } from '../../api/types'
import {
  DateRangeSelector,
  EmptyState,
  ErrorState,
  FilterDropdown,
  PageHeader,
  SecondaryButton,
  StatusBadge,
  type DateRangePreset,
} from '../../components/ui'
import { TableSkeleton } from '../../components/Skeletons'
import { dashboardDateRanges } from '../shared/dateRange'
import { isRouteAllowedForRole } from '../workspace/roleAccess'
import { useWorkspace } from '../workspace/useWorkspace'

function priorityTone(priority: ActionRecommendation['priority']) {
  if (priority === 'high') return 'critical'
  if (priority === 'medium') return 'warning'
  return 'info'
}

function RecommendationsPage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset, setDateRangePreset } =
    useWorkspace()
  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const preset = setDateRangePreset ? dateRangePreset : localPreset
  const setPreset = setDateRangePreset ?? setLocalPreset
  const { current } = useMemo(() => dashboardDateRanges(preset), [preset])

  const branchScopeKey = `${restaurant.id}:${selectedBranchId}`
  const [branchSelection, setBranchSelection] = useState<{ syncKey: string; value: string }>({
    syncKey: branchScopeKey,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchSelection.syncKey === branchScopeKey
      ? branchSelection.value
      : selectedBranchId || 'all'
  const activeBranchParam = branchFilter !== 'all' ? branchFilter : undefined

  const [priorityFilter, setPriorityFilter] = useState<string>('all')
  const [data, setData] = useState<RecommendationsData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  useEffect(() => {
    let active = true
    getRecommendations(restaurant.id, current.startDate, current.endDate, activeBranchParam)
      .then((resp) => {
        if (active) {
          setData(resp)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, current.startDate, current.endDate, activeBranchParam, reloadToken])

  const filtered = useMemo(
    () =>
      (data?.recommendations ?? []).filter(
        (rec) => priorityFilter === 'all' || rec.priority === priorityFilter,
      ),
    [data, priorityFilter],
  )

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to="/ai-insights">
              <SecondaryButton type="button">Intelligence Radar</SecondaryButton>
            </Link>
            <SecondaryButton
              onClick={() => {
                setLoading(true)
                setReloadToken((t) => t + 1)
              }}
              type="button"
            >
              <RefreshCw aria-hidden="true" size={16} />
              Refresh
            </SecondaryButton>
          </div>
        }
        description={`Data-backed operational actions for inventory, waste, expenses, and menu performance (${current.startDate} through ${current.endDate}).`}
        eyebrow="AI intelligence"
        title="Recommendations"
      />

      {loading && !data ? (
        <TableSkeleton columns={4} label="Generating operational recommendations..." rows={4} />
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={() => {
            setLoading(true)
            setReloadToken((t) => t + 1)
          }}
          title="Could not load recommendations"
        />
      ) : data ? (
        <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
          <div className="mb-4 flex flex-wrap items-end gap-3">
            <DateRangeSelector onChange={setPreset} value={preset} />
            <FilterDropdown
              label="Branch"
              onChange={(value) => setBranchSelection({ syncKey: branchScopeKey, value })}
              options={[
                { value: 'all', label: 'All branches' },
                ...branches.map((branch) => ({
                  value: branch.id,
                  label: branch.is_active ? branch.name : `${branch.name} (inactive)`,
                })),
              ]}
              value={branchFilter}
            />
            <FilterDropdown
              label="Priority"
              onChange={setPriorityFilter}
              options={[
                { value: 'all', label: 'All priorities' },
                { value: 'high', label: 'High' },
                { value: 'medium', label: 'Medium' },
                { value: 'low', label: 'Low' },
              ]}
              value={priorityFilter}
            />
          </div>

          {filtered.length === 0 ? (
            <EmptyState
              description="All monitored operational metrics are currently within healthy thresholds."
              title="No active recommendations"
            />
          ) : (
            <div className="space-y-3">
              {filtered.map((rec) => (
                <article
                  className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-bm-border p-4"
                  key={rec.id}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <Lightbulb aria-hidden="true" className="text-bm-blue-700" size={16} />
                      <StatusBadge tone={priorityTone(rec.priority)}>
                        {rec.priority} priority
                      </StatusBadge>
                      <span className="text-xs uppercase tracking-wide text-bm-muted">
                        {rec.domain}
                      </span>
                    </div>
                    <h2 className="mt-2 text-base font-semibold text-bm-text">{rec.title}</h2>
                    <p className="mt-1 text-sm text-bm-muted">{rec.rationale}</p>
                    <p className="mt-1 text-xs font-medium text-bm-text">{rec.evidence}</p>
                  </div>
                  {isRouteAllowedForRole(rec.target_route, restaurant.role) ? (
                    <Link to={rec.target_route}>
                      <SecondaryButton type="button">{rec.target_label}</SecondaryButton>
                    </Link>
                  ) : (
                    <StatusBadge tone="neutral">Read-only role</StatusBadge>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      ) : null}
    </div>
  )
}

export default RecommendationsPage
