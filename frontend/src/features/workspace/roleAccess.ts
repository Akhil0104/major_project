import type { Restaurant } from '../../api/types'

export type AppRole = Restaurant['role']

export type RoleMeta = {
  label: string
  badgeTone: 'info' | 'warning' | 'neutral'
  dashboardTitle: string
  dashboardSubtitle: string
}

export const ROLE_META: Record<AppRole, RoleMeta> = {
  owner: {
    label: 'OWNER',
    badgeTone: 'info',
    dashboardTitle: 'Owner Executive Overview',
    dashboardSubtitle:
      'Full workspace control across restaurants, branches, team permissions, and financial performance.',
  },
  manager: {
    label: 'MANAGER',
    badgeTone: 'warning',
    dashboardTitle: 'Manager Operations Overview',
    dashboardSubtitle:
      'Daily branch operations across menu, orders, sales, inventory, procurement, waste, and expenses.',
  },
  analyst: {
    label: 'ANALYST',
    badgeTone: 'neutral',
    dashboardTitle: 'Analyst Intelligence Overview',
    dashboardSubtitle:
      'Read-only business intelligence across revenue analytics, menu profitability, forecasts, and AI Copilot.',
  },
}

const MANAGER_ALLOWED_PREFIXES = [
  '/dashboard',
  '/branches',
  '/menu',
  '/menu-items',
  '/ingredients',
  '/orders',
  '/sales',
  '/data',
  '/inventory',
  '/suppliers',
  '/purchases',
  '/waste',
  '/expenses',
  '/analytics',
  '/menu-profitability',
  '/forecasts',
  '/demand',
  '/ingredient-planner',
  '/ai-insights',
  '/copilot',
  '/recommendations',
  '/reports',
  '/notifications',
  '/profile',
]

const ANALYST_ALLOWED_PREFIXES = [
  '/dashboard',
  '/menu-items',
  '/orders',
  '/sales',
  '/analytics',
  '/menu-profitability',
  '/forecasts',
  '/demand',
  '/ingredient-planner',
  '/ai-insights',
  '/copilot',
  '/recommendations',
  '/reports',
  '/notifications',
  '/profile',
]

export function isRouteAllowedForRole(pathname: string, role: AppRole): boolean {
  if (role === 'owner') return true
  const normalized = pathname === '/' ? '/dashboard' : pathname
  const allowed = role === 'manager' ? MANAGER_ALLOWED_PREFIXES : ANALYST_ALLOWED_PREFIXES
  return allowed.some(
    (prefix) => normalized === prefix || normalized.startsWith(`${prefix}/`),
  )
}
