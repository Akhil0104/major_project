import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Info,
  LoaderCircle,
  X,
} from 'lucide-react'
import { motion } from 'framer-motion'
import type { ReactNode } from 'react'
import { EmptyState } from '../EmptyState'
import { BIZMIND_EASE } from '../motionConfig'
import { AnimatedNumber, InteractiveCard } from '../MotionPrimitives'
import { SecondaryButton } from './buttons'

export { EmptyState }

export function StatCard({
  label,
  value,
  detail,
  icon,
  tone = 'default',
}: {
  label: string
  value: ReactNode
  detail?: ReactNode
  icon?: ReactNode
  tone?: 'default' | 'success' | 'warning' | 'critical'
}) {
  const toneClass = {
    default: 'bg-bm-blue-100 text-bm-blue-700',
    success: 'bg-emerald-50 text-bm-success',
    warning: 'bg-amber-50 text-bm-warning',
    critical: 'bg-red-50 text-bm-critical',
  }[tone]

  const renderedValue =
    typeof value === 'string' || typeof value === 'number' ? (
      <AnimatedNumber value={value} />
    ) : (
      value
    )

  return (
    <InteractiveCard className="bm-card bm-bento-card rounded-xl border border-bm-border bg-white p-5 shadow-bm-card">
      <article>
        <div className="flex items-start justify-between gap-3">
          <p className="text-sm font-medium text-bm-muted">{label}</p>
          {icon && <span className={`flex size-9 items-center justify-center rounded-lg ${toneClass}`}>{icon}</span>}
        </div>
        <p className="mt-4 text-2xl font-semibold tracking-tight tabular-nums text-bm-text">
          {renderedValue}
        </p>
        {detail && <p className="mt-1.5 text-xs leading-5 text-bm-muted">{detail}</p>}
      </article>
    </InteractiveCard>
  )
}

const statusClasses = {
  success: 'bg-emerald-50 text-emerald-800 ring-emerald-700/10',
  warning: 'bg-amber-50 text-amber-800 ring-amber-700/10',
  critical: 'bg-red-50 text-red-800 ring-red-700/10',
  neutral: 'bg-slate-100 text-slate-700 ring-slate-700/10',
  info: 'bg-bm-blue-100 text-bm-blue-700 ring-bm-blue-700/10',
}

export function StatusBadge({
  children,
  tone = 'neutral',
}: {
  children: ReactNode
  tone?: keyof typeof statusClasses
}) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset transition-colors duration-150 ${statusClasses[tone]}`}>
      {children}
    </span>
  )
}

export function LoadingState({ label = 'Loading data...' }: { label?: string }) {
  return (
    <div className="bm-card flex items-center justify-center gap-2 rounded-xl border border-bm-border bg-white p-8 text-sm text-bm-muted" role="status">
      <LoaderCircle aria-hidden="true" className="animate-spin text-bm-blue-700" size={18} />
      {label}
    </div>
  )
}

export function ErrorState({
  title = 'We could not load this information',
  message,
  onRetry,
}: {
  title?: string
  message: string
  onRetry?: () => void
}) {
  return (
    <section className="bm-card rounded-xl border border-red-200 bg-red-50 p-5" role="alert">
      <div className="flex items-start gap-3">
        <AlertCircle aria-hidden="true" className="mt-0.5 shrink-0 text-bm-critical" size={19} />
        <div>
          <h2 className="text-sm font-semibold text-red-900">{title}</h2>
          <p className="mt-1 text-sm leading-6 text-red-800">{message}</p>
          {onRetry && (
            <SecondaryButton className="mt-3 min-h-9 bg-white px-3 py-1.5" onClick={onRetry}>
              Try again
            </SecondaryButton>
          )}
        </div>
      </div>
    </section>
  )
}

export function ToastNotification({
  message,
  tone = 'success',
  onDismiss,
}: {
  message: string
  tone?: 'success' | 'error' | 'warning' | 'info'
  onDismiss: () => void
}) {
  const Icon =
    tone === 'success'
      ? CheckCircle2
      : tone === 'error'
        ? AlertCircle
        : tone === 'warning'
          ? AlertTriangle
          : Info
  const color =
    tone === 'success'
      ? 'text-bm-success'
      : tone === 'error'
        ? 'text-bm-critical'
        : tone === 'warning'
          ? 'text-bm-warning'
          : 'text-bm-blue-700'

  return (
    <motion.div
      animate={{ opacity: 1, y: 0 }}
      className="flex items-start gap-3 rounded-xl border border-bm-border bg-white p-4 shadow-lg"
      initial={{ opacity: 0, y: -8 }}
      role={tone === 'error' ? 'alert' : 'status'}
      transition={{ duration: 0.18, ease: BIZMIND_EASE }}
    >
      <Icon aria-hidden="true" className={`mt-0.5 shrink-0 ${color}`} size={18} />
      <p className="flex-1 text-sm leading-5 text-bm-text">{message}</p>
      <button
        aria-label="Dismiss notification"
        className="rounded-md p-1 text-bm-muted transition hover:bg-bm-canvas hover:text-bm-text"
        onClick={onDismiss}
        type="button"
      >
        <X aria-hidden="true" size={16} />
      </button>
    </motion.div>
  )
}
