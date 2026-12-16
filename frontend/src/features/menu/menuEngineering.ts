import type { MenuEngineeringQuadrant } from '../../api/types'

export const QUADRANT_META: Record<
  MenuEngineeringQuadrant,
  {
    label: string
    pluralLabel: string
    tone: 'success' | 'info' | 'warning' | 'critical' | 'neutral'
    guidance: string
  }
> = {
  star: {
    label: 'Star',
    pluralLabel: 'Stars',
    tone: 'success',
    guidance: 'High contribution margin & high popularity. Protect recipe consistency and feature prominently.',
  },
  plowhorse: {
    label: 'Plowhorse',
    pluralLabel: 'Plowhorses',
    tone: 'info',
    guidance: 'High popularity & below-average contribution. Review selling price or reduce ingredient cost.',
  },
  puzzle: {
    label: 'Puzzle',
    pluralLabel: 'Puzzles',
    tone: 'warning',
    guidance: 'High contribution & lower popularity. Improve menu placement, naming, or upsell visibility.',
  },
  dog: {
    label: 'Dog',
    pluralLabel: 'Dogs',
    tone: 'critical',
    guidance: 'Below-average contribution & lower popularity. Re-cost recipe, reprice, or consider replacing.',
  },
  uncosted: {
    label: 'Uncosted',
    pluralLabel: 'Uncosted',
    tone: 'neutral',
    guidance: 'Missing recipe ingredient lines. Link recipe ingredients to calculate cost and margin.',
  },
  unclassified: {
    label: 'Unclassified',
    pluralLabel: 'Unclassified',
    tone: 'neutral',
    guidance: 'Insufficient sales volume in the selected date range to benchmark popularity.',
  },
}

export function getQuadrantMeta(quadrant: MenuEngineeringQuadrant | string | null | undefined) {
  if (quadrant && quadrant in QUADRANT_META) {
    return QUADRANT_META[quadrant as MenuEngineeringQuadrant]
  }
  return QUADRANT_META.unclassified
}

export function formatMoney(currency: string, value: string | null | undefined) {
  if (value === null || value === undefined || value === '') return 'Unavailable'
  const num = Number(value)
  if (!Number.isFinite(num)) return `${currency} ${value}`
  return `${currency} ${num.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  })}`
}

export function formatDecimal(value: string | null | undefined, maxDecimals = 4) {
  if (value === null || value === undefined || value === '') return 'Unavailable'
  const num = Number(value)
  if (!Number.isFinite(num)) return value
  return num.toLocaleString(undefined, { maximumFractionDigits: maxDecimals })
}

export function formatPercent(value: string | null | undefined) {
  if (value === null || value === undefined || value === '') return 'Unavailable'
  const num = Number(value)
  if (!Number.isFinite(num)) return value
  return `${num.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}%`
}

export function isValidPositiveDecimal(value: string): boolean {
  const trimmed = value.trim()
  if (!/^\d+(\.\d{1,4})?$/.test(trimmed)) return false
  return Number(trimmed) > 0
}

export function isValidNonNegativeDecimal(value: string): boolean {
  const trimmed = value.trim()
  return /^\d+(\.\d{1,4})?$/.test(trimmed)
}
