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
