import { AlertTriangle, BrainCircuit, CheckCircle2, Info, RefreshCw } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getIntelligenceRadar } from '../../api/intelligenceApi'
import type { IntelligenceRadar, SignalSeverity } from '../../api/types'
import {
  DateRangeSelector,
  EmptyState,
  ErrorState,
  FilterDropdown,
  PageHeader,
  SecondaryButton,
  StatCard,
  StatusBadge,
  type DateRangePreset,
} from '../../components/ui'
import { InteractiveCard, StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { KpiCardSkeleton, TableSkeleton } from '../../components/Skeletons'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'

function severityTone(severity: SignalSeverity) {
  if (severity === 'critical') return 'critical'
  if (severity === 'warning') return 'warning'
  return 'info'
}

function IntelligenceRadarPage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset } = useWorkspace()
  const [preset, setPreset] = useState<DateRangePreset>(dateRangePreset)
  const { current } = useMemo(() => dashboardDateRanges(preset), [preset])

  const [branchSelection, setBranchSelection] = useState<{ syncKey: string; value: string }>({
    syncKey: selectedBranchId,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchSelection.syncKey === selectedBranchId
      ? branchSelection.value
      : selectedBranchId || 'all'
  const activeBranchParam = branchFilter !== 'all' ? branchFilter : undefined

  const [severityFilter, setSeverityFilter] = useState<string>('all')
  const [radar, setRadar] = useState<IntelligenceRadar | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  useEffect(() => {
    let active = true
    getIntelligenceRadar(restaurant.id, current.startDate, current.endDate, activeBranchParam)
      .then((data) => {
        if (active) {
          setRadar(data)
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

  const filteredSignals = useMemo(
    () =>
      (radar?.signals ?? []).filter(
        (sig) => severityFilter === 'all' || sig.severity === severityFilter,
      ),
    [radar, severityFilter],
  )

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to="/recommendations">
              <SecondaryButton type="button">View recommendations</SecondaryButton>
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
        description={`Explainable operational signals synthesized across sales, inventory, waste, expenses, and menu performance (${current.startDate} through ${current.endDate}).`}
        eyebrow="AI intelligence"
        title="Intelligence Radar"
      />

      {loading && !radar ? (
        <div aria-label="Analyzing operational signals..." className="space-y-6" role="status">
          <span className="sr-only">Analyzing operational signals...</span>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
          </div>
          <TableSkeleton columns={4} rows={4} />
        </div>
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={() => {
            setLoading(true)
            setReloadToken((t) => t + 1)
          }}
          title="Could not load intelligence radar"
        />
      ) : radar ? (
        <>
          <StaggerContainer className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StaggerItem>
              <StatCard
                icon={<BrainCircuit aria-hidden="true" size={18} />}
                label="Total signals"
                value={radar.signals.length.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<AlertTriangle aria-hidden="true" size={18} />}
                label="Critical alerts"
                tone={radar.critical_count > 0 ? 'warning' : 'success'}
                value={radar.critical_count.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<Info aria-hidden="true" size={18} />}
                label="Warnings"
                value={radar.warning_count.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<CheckCircle2 aria-hidden="true" size={18} />}
                label="Healthy / info"
                tone="success"
                value={radar.info_count.toLocaleString()}
              />
            </StaggerItem>
          </StaggerContainer>

          <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
            <div className="mb-4 flex flex-wrap items-end gap-3">
              <DateRangeSelector onChange={setPreset} value={preset} />
              <FilterDropdown
                label="Branch"
                onChange={(value) => setBranchSelection({ syncKey: selectedBranchId, value })}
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
                label="Severity"
                onChange={setSeverityFilter}
                options={[
                  { value: 'all', label: 'All severities' },
                  { value: 'critical', label: 'Critical' },
                  { value: 'warning', label: 'Warning' },
                  { value: 'info', label: 'Info' },
                ]}
                value={severityFilter}
              />
            </div>

            {radar.signals.length === 0 ? (
              <EmptyState
                description="No low-stock, overdue purchase order, waste, or margin alerts were triggered for this restaurant, branch, and date range."
                icon={BrainCircuit}
                title="No signals to display"
              />
            ) : filteredSignals.length === 0 ? (
              <EmptyState
                action={
                  <SecondaryButton onClick={() => setSeverityFilter('all')} type="button">
                    Show all severities
                  </SecondaryButton>
                }
                description="No signals match the selected severity filter."
                title="No signals to display"
              />
            ) : (
              <StaggerContainer className="grid gap-4 md:grid-cols-2">
                {filteredSignals.map((sig) => (
                  <StaggerItem key={sig.id}>
                    <InteractiveCard className="flex h-full flex-col justify-between rounded-xl border border-bm-border bg-white p-4 shadow-bm-card">
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                            {sig.domain}
                          </span>
                          <StatusBadge tone={severityTone(sig.severity)}>{sig.severity}</StatusBadge>
                        </div>
                        <h2 className="mt-2 text-base font-semibold text-bm-text">{sig.title}</h2>
                        <p className="mt-1 text-sm text-bm-muted">{sig.summary}</p>
                      </div>
                      <div className="mt-4 flex items-center justify-between border-t border-bm-border pt-3 text-xs">
                        <span className="text-bm-muted">
                          {sig.metric_label}:{' '}
                          <strong className="text-bm-text">{sig.metric_value}</strong>
                        </span>
                        <Link
                          className="font-semibold text-bm-blue-700 hover:underline"
                          to={sig.action_route}
                        >
                          Inspect →
                        </Link>
                      </div>
                    </InteractiveCard>
                  </StaggerItem>
                ))}
              </StaggerContainer>
            )}
          </section>
        </>
      ) : null}
    </div>
  )
}

export default IntelligenceRadarPage
