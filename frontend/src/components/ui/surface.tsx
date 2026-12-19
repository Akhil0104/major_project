import type { ReactNode } from 'react'

export function PageCard({
  children,
  title,
  description,
  actions,
  className = '',
}: {
  children: ReactNode
  title?: string
  description?: string
  actions?: ReactNode
  className?: string
}) {
  return (
    <section
      className={`bm-enterprise-card rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6 ${className}`}
    >
      {(title || description || actions) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            {title && <h2 className="text-base font-semibold text-bm-text">{title}</h2>}
            {description && (
              <p className="mt-1 text-xs leading-5 text-bm-muted">{description}</p>
            )}
          </div>
          {actions}
        </div>
      )}
      {children}
    </section>
  )
}

export function Toolbar({
  children,
  className = '',
  label,
}: {
  children: ReactNode
  className?: string
  label?: string
}) {
  return (
    <div
      aria-label={label}
      className={`bm-operation-toolbar flex flex-wrap items-end gap-3 p-4 ${className}`}
    >
      {children}
    </div>
  )
}

export function MetricGrid({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  return <div className={`bm-bento-grid grid gap-4 ${className}`}>{children}</div>
}

export function RoleBanner({
  role,
  children,
}: {
  role: 'owner' | 'manager' | 'analyst'
  children: ReactNode
}) {
  return (
    <div
      className="bm-role-banner rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted"
      role="status"
    >
      <span className="font-semibold text-bm-text">{role.toUpperCase()} workspace</span>
      {' · '}
      {children}
    </div>
  )
}
