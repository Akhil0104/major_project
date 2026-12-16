import {
  AnimatePresence,
  MotionConfig as FramerMotionConfig,
  animate,
  motion,
  useReducedMotion,
} from 'framer-motion'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { BIZMIND_EASE } from './motionConfig'

export function MotionConfig({ children }: { children: ReactNode }) {
  return (
    <FramerMotionConfig reducedMotion="user" transition={{ ease: BIZMIND_EASE, duration: 0.2 }}>
      {children}
    </FramerMotionConfig>
  )
}

export function PageTransition({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <motion.div
      animate={{ opacity: 1, y: 0 }}
      className={className}
      initial={{ opacity: 0, y: 8 }}
      transition={{ duration: 0.2, ease: BIZMIND_EASE }}
    >
      {children}
    </motion.div>
  )
}

export function StaggerContainer({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <motion.div
      animate="visible"
      className={className}
      initial="hidden"
      variants={{
        hidden: {},
        visible: {
          transition: {
            staggerChildren: 0.04,
          },
        },
      }}
    >
      {children}
    </motion.div>
  )
}

export function StaggerItem({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <motion.div
      className={className}
      variants={{
        hidden: { opacity: 0, y: 8 },
        visible: {
          opacity: 1,
          y: 0,
          transition: { duration: 0.2, ease: BIZMIND_EASE },
        },
      }}
    >
      {children}
    </motion.div>
  )
}

function parseNumericDisplay(raw: string): {
  prefix: string
  target: number
  decimals: number
  suffix: string
} | null {
  const match = raw.match(/^([^-\d+]*?)([+-]?\d[\d,]*(?:\.\d+)?)(.*)$/)
  if (!match) return null
  const [, prefix, numStr, suffix] = match
  const clean = numStr.replace(/,/g, '')
  const target = Number(clean)
  if (!Number.isFinite(target)) return null
  const dotIdx = clean.indexOf('.')
  const decimals = dotIdx >= 0 ? clean.length - dotIdx - 1 : 0
  return { prefix, target, decimals, suffix }
}

export function AnimatedNumber({
  value,
  className = '',
}: {
  value: string | number
  className?: string
}) {
  const shouldReduceMotion = useReducedMotion()
  const raw = String(value)
  const parsed = parseNumericDisplay(raw)
  const prevTargetRef = useRef(0)
  const [animatedState, setAnimatedState] = useState<{ raw: string; text: string } | null>(null)

  useEffect(() => {
    if (shouldReduceMotion || !parsed) return
    const { prefix, target, decimals, suffix } = parsed
    const startVal = prevTargetRef.current
    prevTargetRef.current = target
    const controls = animate(startVal, target, {
      duration: 0.5,
      ease: BIZMIND_EASE,
      onUpdate(latest) {
        const formatted = latest.toLocaleString('en-US', {
          minimumFractionDigits: decimals,
          maximumFractionDigits: decimals,
        })
        setAnimatedState({ raw, text: `${prefix}${formatted}${suffix}` })
      },
      onComplete() {
        setAnimatedState({ raw, text: raw })
      },
    })
    return () => controls.stop()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [raw, shouldReduceMotion])

  const display =
    shouldReduceMotion || !parsed || animatedState?.raw !== raw ? raw : animatedState.text

  return <span className={`tabular-nums ${className}`}>{display}</span>
}

export function InteractiveCard({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <motion.div
      className={`transition-colors hover:border-bm-blue-600/35 ${className}`}
      transition={{ duration: 0.16, ease: BIZMIND_EASE }}
      whileHover={{ y: -2 }}
    >
      {children}
    </motion.div>
  )
}

export function AnimatedModal({
  open,
  children,
}: {
  open: boolean
  children: ReactNode
}) {
  return (
    <AnimatePresence>
      {open && (
        <motion.div
          animate={{ opacity: 1, scale: 1 }}
          exit={{ opacity: 0, scale: 0.98 }}
          initial={{ opacity: 0, scale: 0.97 }}
          transition={{ duration: 0.16, ease: BIZMIND_EASE }}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function AnimatedList({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <AnimatePresence initial={false}>
      <div className={className}>{children}</div>
    </AnimatePresence>
  )
}
