import {
  isRouteAllowedForRole as isRegistryRouteAllowed,
  type AppRole,
} from './routeRegistry'

export type { AppRole } from './routeRegistry'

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

export function isRouteAllowedForRole(pathname: string, role: AppRole): boolean {
  return isRegistryRouteAllowed(pathname, role)
}
