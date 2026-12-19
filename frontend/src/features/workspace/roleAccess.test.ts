import { describe, expect, it } from 'vitest'
import { isRouteAllowedForRole } from './roleAccess'

describe('isRouteAllowedForRole', () => {
  it.each([
    '/dashboard',
    '/analytics',
    '/menu-profitability',
    '/forecasts',
    '/demand',
    '/ingredient-planner',
    '/ai-insights',
    '/recommendations',
    '/reports',
    '/sales',
    '/orders',
    '/menu-items/menu-1',
    '/menu',
    '/ingredients',
    '/inventory',
    '/suppliers',
    '/purchases',
    '/waste',
    '/expenses',
  ])('allows analyst read and analysis route %s', (pathname) => {
    expect(isRouteAllowedForRole(pathname, 'analyst')).toBe(true)
  })

  it.each([
    '/restaurants',
    '/users',
    '/settings',
    '/data',
  ])('blocks analyst write or administration route %s', (pathname) => {
    expect(isRouteAllowedForRole(pathname, 'analyst')).toBe(false)
  })
})
