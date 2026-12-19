import type { DateRangePreset } from '../../components/ui/filters'

export type DateRange = {
  startDate: string
  endDate: string
}

export function recentDateRange(days: number) {
  const end = new Date()
  const start = new Date(end)
  start.setDate(start.getDate() - (days - 1))
  return {
    startDate: start.toISOString().slice(0, 10),
    endDate: end.toISOString().slice(0, 10),
  }
}

function formatLocalDate(value: Date) {
  const year = value.getFullYear()
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function shiftUtcDate(value: Date, days: number) {
  return new Date(Date.UTC(value.getUTCFullYear(), value.getUTCMonth(), value.getUTCDate() + days))
}

export function dashboardDateRanges(preset: DateRangePreset, now = new Date()) {
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  let start: Date
  if (preset === 'today') {
    start = new Date(end.getFullYear(), end.getMonth(), end.getDate())
  } else if (preset === 'month') {
    start = new Date(end.getFullYear(), end.getMonth(), 1)
  } else if (preset === 'year') {
    start = new Date(end.getFullYear(), 0, 1)
  } else {
    const days = Number.parseInt(preset, 10)
    start = new Date(
      end.getFullYear(),
      end.getMonth(),
      end.getDate() - ((Number.isFinite(days) && days > 0 ? days : 30) - 1),
    )
  }

  const startUtc = new Date(Date.UTC(start.getFullYear(), start.getMonth(), start.getDate()))
  const endUtc = new Date(Date.UTC(end.getFullYear(), end.getMonth(), end.getDate()))
  const periodDays = Math.round((endUtc.getTime() - startUtc.getTime()) / 86_400_000) + 1
  const previousEnd = shiftUtcDate(startUtc, -1)
  const previousStart = shiftUtcDate(previousEnd, -(periodDays - 1))

  return {
    current: { startDate: formatLocalDate(start), endDate: formatLocalDate(end) },
    previous: {
      startDate: previousStart.toISOString().slice(0, 10),
      endDate: previousEnd.toISOString().slice(0, 10),
    },
  }
}
