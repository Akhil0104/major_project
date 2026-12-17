import { AlertTriangle, BrainCircuit, CheckCircle2, Info, RefreshCw } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import {
  getIntelligenceRadar,
  getMlAnomalies,
  updateMlAnomalyStatus,
  type BusinessAnomalyItem,
} from '../../api/intelligenceApi'
import type { IntelligenceRadar, IntelligenceSignal, SignalSeverity } from '../../api/types'
import { InteractiveCard, StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { KpiCardSkeleton, TableSkeleton } from '../../components/Skeletons'
import {
  DateRangeSelector,
  EmptyState,
  ErrorState,
  FilterDropdown,
  Modal,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
  type DateRangePreset,
} from '../../components/ui'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'

type RadarItem = {
  key: string
  kind: 'signal' | 'anomaly'
  domain: string
  severity: SignalSeverity
  status: string
  title: string
  summary: string
  metricLabel: string
  metricValue: string
  detectedAt: string
  branchId: string | null
  branchName: string
  actionRoute?: string
  observedValue?: string
  expectedValue?: string
  anomalyScore?: string
  anomalyId?: string
}

function severityTone(severity: SignalSeverity) {
  if (severity === 'critical') return 'critical'
  if (severity === 'warning') return 'warning'
  return 'info'
}

function mapAnomalySeverity(sev: BusinessAnomalyItem['severity']): SignalSeverity {
  if (sev === 'critical' || sev === 'high') return 'critical'
  if (sev === 'medium') return 'warning'
  return 'info'
}

function IntelligenceRadarPage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'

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
  const [statusFilter, setStatusFilter] = useState<string>('all')
  const [radar, setRadar] = useState<IntelligenceRadar | null>(null)
  const [anomalies, setAnomalies] = useState<BusinessAnomalyItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [selectedItem, setSelectedItem] = useState<RadarItem | null>(null)
  const [updatingId, setUpdatingId] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    Promise.all([
      getIntelligenceRadar(restaurant.id, current.startDate, current.endDate, activeBranchParam),
      typeof getMlAnomalies === 'function'
        ? getMlAnomalies(restaurant.id).catch(() => [] as BusinessAnomalyItem[])
        : Promise.resolve([] as BusinessAnomalyItem[]),
    ])
      .then(([radarData, anomalyData]) => {
        if (active) {
          setRadar(radarData)
          setAnomalies(Array.isArray(anomalyData) ? anomalyData : [])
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

  const branchNameMap = useMemo(
    () => new Map(branches.map((b) => [b.id, b.name])),
    [branches],
  )

  const combinedItems = useMemo<RadarItem[]>(() => {
    const signalItems: RadarItem[] = (radar?.signals ?? []).map((sig: IntelligenceSignal) => ({
      key: `sig-${sig.id}`,
      kind: 'signal',
      domain: sig.domain,
      severity: sig.severity,
      status: 'open',
      title: sig.title,
      summary: sig.summary,
      metricLabel: sig.metric_label,
      metricValue: sig.metric_value,
      detectedAt: current.endDate,
      branchId: activeBranchParam ?? null,
      branchName: activeBranchParam
        ? (branchNameMap.get(activeBranchParam) ?? 'Selected branch')
        : 'All branches',
      actionRoute: sig.action_route,
    }))

    const anomalyItems: RadarItem[] = anomalies
      .filter((a) => !activeBranchParam || a.branch_id === activeBranchParam)
      .map((a) => ({
        key: `anom-${a.id}`,
        kind: 'anomaly',
        domain: a.anomaly_type === 'revenue_anomaly' ? 'sales' : 'inventory',
        severity: mapAnomalySeverity(a.severity),
        status: a.status,
        title: `${a.metric_name} (${a.anomaly_type.replace('_', ' ')})`,
        summary: a.explanation,
        metricLabel: 'Observed / Expected',
        metricValue: `${a.observed_value} / ${a.expected_value}`,
        detectedAt: a.detected_at.slice(0, 10),
        branchId: a.branch_id,
        branchName: a.branch_id
          ? (branchNameMap.get(a.branch_id) ?? 'Branch')
          : 'All branches',
        observedValue: a.observed_value,
        expectedValue: a.expected_value,
        anomalyScore: a.anomaly_score,
        anomalyId: a.id,
      }))

    return [...anomalyItems, ...signalItems]
  }, [radar, anomalies, activeBranchParam, branchNameMap, current.endDate])

  const filteredItems = useMemo(
    () =>
      combinedItems.filter(
        (item) =>
          (severityFilter === 'all' || item.severity === severityFilter) &&
          (statusFilter === 'all' || item.status === statusFilter),
      ),
    [combinedItems, severityFilter, statusFilter],
  )

  async function handleAnomalyStatus(
    anomalyId: string,
    nextStatus: 'acknowledged' | 'resolved',
  ) {
    setUpdatingId(anomalyId)
    try {
      const updated = await updateMlAnomalyStatus(restaurant.id, anomalyId, nextStatus)
      setAnomalies((prev) => prev.map((a) => (a.id === anomalyId ? updated : a)))
      setSelectedItem((prev) =>
        prev && prev.anomalyId === anomalyId ? { ...prev, status: updated.status } : prev,
      )
      setToast(`Anomaly marked as ${updated.status}.`)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setUpdatingId(null)
    }
  }

  return (
    <div className="min-w-0 space-y-6">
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
        description={`Explainable operational signals and ML anomalies across sales, inventory, waste, expenses, and menu performance (${current.startDate} through ${current.endDate}).`}
        eyebrow="AI intelligence"
        title="Intelligence Radar"
      />

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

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
                value={combinedItems.length.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<AlertTriangle aria-hidden="true" size={18} />}
                label="Critical alerts"
                tone={radar.critical_count > 0 ? 'warning' : 'success'}
                value={combinedItems
                  .filter((i) => i.severity === 'critical')
                  .length.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<Info aria-hidden="true" size={18} />}
                label="Warnings"
                value={combinedItems
                  .filter((i) => i.severity === 'warning')
                  .length.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<CheckCircle2 aria-hidden="true" size={18} />}
                label="Healthy / info"
                tone="success"
                value={combinedItems
                  .filter((i) => i.severity === 'info')
                  .length.toLocaleString()}
              />
            </StaggerItem>
          </StaggerContainer>

          <section className="min-w-0 rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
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
              <FilterDropdown
                label="Status"
                onChange={setStatusFilter}
                options={[
                  { value: 'all', label: 'All statuses' },
                  { value: 'open', label: 'Open' },
                  { value: 'acknowledged', label: 'Acknowledged' },
                  { value: 'resolved', label: 'Resolved' },
                ]}
                value={statusFilter}
              />
            </div>

            {combinedItems.length === 0 ? (
              <EmptyState
                description="No low-stock, overdue purchase order, waste, margin, or ML anomaly alerts were triggered for this restaurant, branch, and date range."
                icon={BrainCircuit}
                title="No signals to display"
              />
            ) : filteredItems.length === 0 ? (
              <EmptyState
                action={
                  <SecondaryButton
                    onClick={() => {
                      setSeverityFilter('all')
                      setStatusFilter('all')
                    }}
                    type="button"
                  >
                    Reset filters
                  </SecondaryButton>
                }
                description="No signals match the selected severity or status filter."
                title="No signals to display"
              />
            ) : (
              <StaggerContainer className="grid gap-4 md:grid-cols-2">
                {filteredItems.map((item) => (
                  <StaggerItem key={item.key}>
                    <InteractiveCard className="flex h-full min-w-0 flex-col justify-between rounded-xl border border-bm-border bg-white p-4 shadow-bm-card">
                      <div>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                            {item.domain} · {item.branchName} · {item.detectedAt}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <StatusBadge tone="neutral">{item.status}</StatusBadge>
                            <StatusBadge tone={severityTone(item.severity)}>
                              {item.severity}
                            </StatusBadge>
                          </div>
                        </div>
                        <h2 className="mt-2 break-words text-base font-semibold text-bm-text">
                          {item.title}
                        </h2>
                        <p className="mt-1 break-words text-sm text-bm-muted">{item.summary}</p>
                      </div>
                      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-bm-border pt-3 text-xs">
                        <span className="text-bm-muted">
                          {item.metricLabel}:{' '}
                          <strong className="text-bm-text">{item.metricValue}</strong>
                        </span>
                        <div className="flex flex-wrap items-center gap-2">
                          <SecondaryButton
                            className="min-h-8 px-2.5 py-1 text-xs"
                            onClick={() => setSelectedItem(item)}
                            type="button"
                          >
                            View Details
                          </SecondaryButton>
                          {item.actionRoute && (
                            <Link
                              className="font-semibold text-bm-blue-700 hover:underline"
                              to={item.actionRoute}
                            >
                              Inspect →
                            </Link>
                          )}
                        </div>
                      </div>
                    </InteractiveCard>
                  </StaggerItem>
                ))}
              </StaggerContainer>
            )}
          </section>
        </>
      ) : null}

      <Modal
        description="Complete operational signal or ML anomaly evidence."
        onClose={() => setSelectedItem(null)}
        open={selectedItem !== null}
        title={selectedItem?.title ?? 'Signal details'}
      >
        {selectedItem && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone={severityTone(selectedItem.severity)}>
                {selectedItem.severity}
              </StatusBadge>
              <StatusBadge tone="neutral">{selectedItem.status}</StatusBadge>
              <span className="text-xs text-bm-muted">
                Detected: {selectedItem.detectedAt} · {restaurant.name} ({selectedItem.branchName})
              </span>
            </div>
            <p className="rounded-xl bg-slate-50 p-3 text-sm text-bm-text">
              {selectedItem.summary}
            </p>
            <dl className="grid gap-2 text-xs sm:grid-cols-2">
              <div className="rounded-lg border border-bm-border p-2.5">
                <dt className="text-bm-muted">Metric</dt>
                <dd className="mt-0.5 font-semibold text-bm-text">{selectedItem.metricLabel}</dd>
              </div>
              <div className="rounded-lg border border-bm-border p-2.5">
                <dt className="text-bm-muted">Value</dt>
                <dd className="mt-0.5 font-semibold text-bm-text">{selectedItem.metricValue}</dd>
              </div>
              {selectedItem.observedValue !== undefined && (
                <div className="rounded-lg border border-bm-border p-2.5">
                  <dt className="text-bm-muted">Observed vs Expected</dt>
                  <dd className="mt-0.5 font-semibold text-bm-text">
                    {selectedItem.observedValue} vs {selectedItem.expectedValue}
                  </dd>
                </div>
              )}
              {selectedItem.anomalyScore !== undefined && (
                <div className="rounded-lg border border-bm-border p-2.5">
                  <dt className="text-bm-muted">Anomaly Score</dt>
                  <dd className="mt-0.5 font-semibold text-bm-text">
                    {selectedItem.anomalyScore}
                  </dd>
                </div>
              )}
            </dl>
            <div className="flex flex-wrap justify-end gap-2 pt-2">
              {selectedItem.anomalyId && canManage && (
                <>
                  <SecondaryButton
                    disabled={updatingId === selectedItem.anomalyId || selectedItem.status === 'acknowledged'}
                    onClick={() => void handleAnomalyStatus(selectedItem.anomalyId!, 'acknowledged')}
                    type="button"
                  >
                    Acknowledge
                  </SecondaryButton>
                  <PrimaryButton
                    disabled={updatingId === selectedItem.anomalyId || selectedItem.status === 'resolved'}
                    onClick={() => void handleAnomalyStatus(selectedItem.anomalyId!, 'resolved')}
                    type="button"
                  >
                    Resolve
                  </PrimaryButton>
                </>
              )}
              {selectedItem.actionRoute && (
                <Link to={selectedItem.actionRoute}>
                  <PrimaryButton type="button">Open module</PrimaryButton>
                </Link>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}

export default IntelligenceRadarPage
