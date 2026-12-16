import { Info, type LucideIcon } from 'lucide-react'
import { motion } from 'framer-motion'
import type { ReactNode } from 'react'
import { BIZMIND_EASE } from './motionConfig'

export function EmptyState({
  title,
  description,
  action,
  secondaryAction,
  icon: Icon = Info,
}: {
  title: string
  description: string
  action?: ReactNode
  secondaryAction?: ReactNode
  icon?: LucideIcon
}) {
  return (
    <motion.section
      animate={{ opacity: 1, y: 0 }}
      className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-10 text-center"
      initial={{ opacity: 0, y: 6 }}
      transition={{ duration: 0.2, ease: BIZMIND_EASE }}
    >
      <span className="mx-auto flex size-11 items-center justify-center rounded-full bg-bm-blue-100 text-bm-blue-700">
        <Icon aria-hidden="true" size={21} />
      </span>
      <h2 className="mt-4 text-base font-semibold text-bm-text">{title}</h2>
      <p className="mx-auto mt-2 max-w-lg text-sm leading-6 text-bm-muted">{description}</p>
      {(action || secondaryAction) && (
        <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
          {action}
          {secondaryAction}
        </div>
      )}
    </motion.section>
  )
}

export default EmptyState
