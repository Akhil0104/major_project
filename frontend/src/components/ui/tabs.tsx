import { useEffect, useRef } from 'react'

export type TabOption<T extends string> = {
  id: T
  label: string
}

export function Tabs<T extends string>({
  label,
  options,
  value,
  onChange,
  className = '',
}: {
  label: string
  options: Array<TabOption<T>>
  value: T
  onChange: (value: T) => void
  className?: string
}) {
  const tabListRef = useRef<HTMLDivElement>(null)
  const indicatorRef = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    const tabList = tabListRef.current
    const indicator = indicatorRef.current
    if (!tabList || !indicator) return

    let frameId = 0
    const positionIndicator = () => {
      const activeTab = tabList.querySelector<HTMLElement>('[aria-selected="true"]')
      if (!activeTab) return
      const listRect = tabList.getBoundingClientRect()
      const tabRect = activeTab.getBoundingClientRect()
      indicator.style.setProperty('--tab-left', `${tabRect.left - listRect.left}px`)
      indicator.style.setProperty('--tab-top', `${tabRect.top - listRect.top}px`)
      indicator.style.setProperty('--tab-width', `${tabRect.width}px`)
      indicator.style.setProperty('--tab-height', `${tabRect.height}px`)
    }

    const scheduleIndicator = () => {
      if (typeof window.requestAnimationFrame !== 'function') {
        positionIndicator()
        return
      }
      if (frameId) window.cancelAnimationFrame(frameId)
      frameId = window.requestAnimationFrame(positionIndicator)
    }

    scheduleIndicator()
    window.addEventListener('resize', scheduleIndicator)
    return () => {
      window.removeEventListener('resize', scheduleIndicator)
      if (frameId) window.cancelAnimationFrame(frameId)
    }
  }, [value])

  return (
    <div
      aria-label={label}
      className={`bm-sliding-tabs relative flex flex-wrap gap-2 ${className}`}
      ref={tabListRef}
      role="tablist"
    >
      <span aria-hidden="true" className="bm-tab-indicator" ref={indicatorRef} />
      {options.map((option) => (
        <button
          aria-selected={value === option.id}
          className={`relative z-10 rounded-xl px-4 py-2 text-sm font-semibold transition ${
            value === option.id
              ? 'text-white'
              : 'border border-bm-border bg-white text-bm-muted hover:text-bm-text'
          }`}
          key={option.id}
          onClick={() => onChange(option.id)}
          role="tab"
          type="button"
        >
          {option.label}
        </button>
      ))}
    </div>
  )
}
