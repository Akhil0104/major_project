import type { Restaurant } from '../../api/types'

export type AppRole = Restaurant['role']

export type RouteDefinition = {
  path: string
  label: string
  roles: AppRole[]
}

const ALL_ROLES: AppRole[] = ['owner', 'manager', 'analyst']

export const ROUTE_REGISTRY: RouteDefinition[] = [
  { path: '/dashboard', label: 'Dashboard', roles: ALL_ROLES },
  { path: '/restaurants', label: 'Restaurants', roles: ['owner'] },
  { path: '/branches', label: 'Branches', roles: ['owner', 'manager', 'analyst'] },
  { path: '/menu', label: 'Menu Management', roles: ['owner', 'manager', 'analyst'] },
  { path: '/menu-categories', label: 'Menu Categories', roles: ALL_ROLES },
  { path: '/menu-items', label: 'Menu Item Details', roles: ALL_ROLES },
  { path: '/ingredients', label: 'Ingredients', roles: ['owner', 'manager', 'analyst'] },
  { path: '/orders', label: 'Orders', roles: ALL_ROLES },
  { path: '/sales', label: 'Sales Management', roles: ALL_ROLES },
  { path: '/data', label: 'Sales Import', roles: ['owner', 'manager'] },
  { path: '/inventory', label: 'Inventory', roles: ['owner', 'manager', 'analyst'] },
  { path: '/suppliers', label: 'Suppliers', roles: ['owner', 'manager', 'analyst'] },
  { path: '/purchases', label: 'Purchases', roles: ['owner', 'manager', 'analyst'] },
  { path: '/waste', label: 'Food Waste', roles: ['owner', 'manager', 'analyst'] },
  { path: '/expenses', label: 'Expenses', roles: ['owner', 'manager', 'analyst'] },
  { path: '/analytics', label: 'Analytics', roles: ALL_ROLES },
  { path: '/menu-profitability', label: 'Menu Profitability', roles: ALL_ROLES },
  { path: '/forecasts', label: 'Demand Forecasting', roles: ALL_ROLES },
  { path: '/demand', label: 'Demand Forecasting', roles: ALL_ROLES },
  { path: '/ingredient-planner', label: 'Ingredient Planner', roles: ALL_ROLES },
  { path: '/ai-insights', label: 'Intelligence Radar', roles: ALL_ROLES },
  { path: '/recommendations', label: 'Recommendations', roles: ALL_ROLES },
  { path: '/reports', label: 'Reports', roles: ALL_ROLES },
  { path: '/users', label: 'Users & Roles', roles: ['owner'] },
  { path: '/notifications', label: 'Notifications', roles: ALL_ROLES },
  { path: '/settings', label: 'Settings', roles: ['owner'] },
  { path: '/profile', label: 'Profile', roles: ALL_ROLES },
]

export function isRouteAllowedForRole(pathname: string, role: AppRole): boolean {
  if (role === 'owner') return true
  const normalized = pathname === '/' ? '/dashboard' : pathname
  return ROUTE_REGISTRY.some(
    (route) =>
      route.roles.includes(role) &&
      (normalized === route.path || normalized.startsWith(`${route.path}/`)),
  )
}

export function isKnownRoute(pathname: string): boolean {
  const normalized = pathname === '/' ? '/dashboard' : pathname
  return ROUTE_REGISTRY.some(
    (route) =>
      normalized === route.path || normalized.startsWith(`${route.path}/`),
  )
}

export function getRouteLabel(pathname: string): string {
  if (pathname.startsWith('/restaurants/')) return 'Restaurant Details'
  if (pathname.startsWith('/branches/')) return 'Branch Details'
  if (pathname.startsWith('/menu-items/')) return 'Menu Item Details'
  if (pathname.startsWith('/orders/')) return 'Order Details'
  const exact = ROUTE_REGISTRY.find((route) => pathname === route.path)
  if (exact) return exact.label
  const prefix = ROUTE_REGISTRY.find(
    (route) => pathname.startsWith(`${route.path}/`) && route.path !== '/dashboard',
  )
  if (prefix) return prefix.label
  if (pathname === '/') return 'Dashboard'
  return 'Workspace'
}
