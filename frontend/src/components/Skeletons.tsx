export function KpiCardSkeleton() {
  return (
    <div
      aria-hidden="true"
      className="rounded-xl border border-bm-border bg-white p-5 shadow-bm-card"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="bm-skeleton h-4 w-28 rounded" />
        <div className="bm-skeleton size-9 rounded-lg" />
      </div>
      <div className="bm-skeleton mt-4 h-7 w-32 rounded" />
      <div className="bm-skeleton mt-2 h-3.5 w-40 rounded" />
    </div>
  )
}

export function TableSkeleton({
  rows = 5,
  columns = 4,
  label = 'Loading table...',
}: {
  rows?: number
  columns?: number
  label?: string
}) {
  const gridStyle = { gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }

  return (
    <div
      aria-label={label}
      className="overflow-hidden rounded-xl border border-bm-border bg-white shadow-sm"
      role="status"
    >
      <span className="sr-only">{label}</span>
      <div
        className="grid gap-4 border-b border-bm-border bg-slate-50 px-4 py-3"
        style={gridStyle}
      >
        {Array.from({ length: columns }).map((_, idx) => (
          <div className="bm-skeleton h-3.5 w-24 rounded" key={`hdr-${idx}`} />
        ))}
      </div>
      <div className="divide-y divide-bm-border">
        {Array.from({ length: rows }).map((_, rowIdx) => (
          <div className="grid gap-4 px-4 py-3.5" key={`row-${rowIdx}`} style={gridStyle}>
            {Array.from({ length: columns }).map((__, colIdx) => (
              <div className="bm-skeleton h-4 w-full rounded" key={`c-${rowIdx}-${colIdx}`} />
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

export function ChartSkeleton({
  heightClass = 'h-56',
  label = 'Loading chart...',
}: {
  heightClass?: string
  label?: string
}) {
  return (
    <div
      aria-label={label}
      className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card"
      role="status"
    >
      <span className="sr-only">{label}</span>
      <div className="mb-4 flex items-center justify-between">
        <div className="bm-skeleton h-4 w-44 rounded" />
        <div className="bm-skeleton h-5 w-16 rounded-full" />
      </div>
      <div className={`bm-skeleton w-full rounded-xl ${heightClass}`} />
    </div>
  )
}

export function PageSkeleton({ label = 'Loading page...' }: { label?: string }) {
  return (
    <div aria-label={label} className="space-y-6" role="status">
      <span className="sr-only">{label}</span>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-2">
          <div className="bm-skeleton h-3.5 w-28 rounded" />
          <div className="bm-skeleton h-7 w-56 rounded" />
        </div>
        <div className="bm-skeleton h-10 w-36 rounded-lg" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCardSkeleton />
        <KpiCardSkeleton />
        <KpiCardSkeleton />
        <KpiCardSkeleton />
      </div>
      <TableSkeleton />
    </div>
  )
}

export function DashboardSkeleton({ label = 'Loading dashboard...' }: { label?: string }) {
  return (
    <div aria-label={label} className="space-y-6" role="status">
      <span className="sr-only">{label}</span>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-2">
          <div className="bm-skeleton h-3.5 w-32 rounded" />
          <div className="bm-skeleton h-7 w-64 rounded" />
        </div>
        <div className="flex gap-2">
          <div className="bm-skeleton h-9 w-28 rounded-lg" />
          <div className="bm-skeleton h-9 w-28 rounded-lg" />
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCardSkeleton />
        <KpiCardSkeleton />
        <KpiCardSkeleton />
        <KpiCardSkeleton />
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <ChartSkeleton />
        <ChartSkeleton />
      </div>
      <TableSkeleton columns={5} rows={4} />
    </div>
  )
}
