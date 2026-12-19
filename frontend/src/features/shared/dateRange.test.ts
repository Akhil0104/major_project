import { expect, it } from 'vitest'
import { dashboardDateRanges } from './dateRange'

it('builds equal-length current and previous ranges for day presets', () => {
  const ranges = dashboardDateRanges('7d', new Date(2026, 11, 15, 12))

  expect(ranges).toEqual({
    current: { startDate: '2026-12-09', endDate: '2026-12-15' },
    previous: { startDate: '2026-12-02', endDate: '2026-12-08' },
  })
})

it('compares month-to-date with the immediately preceding equal-length period', () => {
  const ranges = dashboardDateRanges('month', new Date(2026, 11, 15, 12))

  expect(ranges).toEqual({
    current: { startDate: '2026-12-01', endDate: '2026-12-15' },
    previous: { startDate: '2026-11-16', endDate: '2026-11-30' },
  })
})

it('supports today, year-to-date, and trailing 12-month presets', () => {
  const ref = new Date(2026, 11, 15, 12)
  expect(dashboardDateRanges('today', ref)).toEqual({
    current: { startDate: '2026-12-15', endDate: '2026-12-15' },
    previous: { startDate: '2026-12-14', endDate: '2026-12-14' },
  })
  expect(dashboardDateRanges('year', ref).current).toEqual({
    startDate: '2026-01-01',
    endDate: '2026-12-15',
  })
  expect(dashboardDateRanges('365d', ref).current).toEqual({
    startDate: '2025-12-16',
    endDate: '2026-12-15',
  })
})
