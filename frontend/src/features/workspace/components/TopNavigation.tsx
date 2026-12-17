import { type ReactNode } from 'react'
import {
  Bell,
  Building2,
  ChevronDown,
  LogOut,
  Menu,
  MapPin,
  UserRound,
  type LucideIcon,
} from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import type { Branch, Restaurant } from '../../../api/types'
import { Breadcrumbs, DateRangeSelector, StatusBadge, type DateRangePreset } from '../../../components/ui'
import { ROLE_META, type AppRole } from '../roleAccess'

type TopNavigationProps = {
  restaurants: Restaurant[]
  selectedRestaurantId: string
  onRestaurantChange: (restaurantId: string) => void
  branches?: Branch[]
  branchesLoading?: boolean
  branchesError?: string | null
  selectedBranchId?: string
  onBranchChange?: (branchId: string) => void
  dateRangePreset: DateRangePreset
  onDateRangeChange: (preset: DateRangePreset) => void
  userEmail?: string
  unreadAlertCount?: number
  onSignOut: () => void
  onMenuClick: () => void
}

const routeLabels: Record<string, string> = {
  '/': 'Dashboard',
  '/dashboard': 'Dashboard',
  '/restaurants': 'Restaurants',
  '/branches': 'Branches',
  '/menu': 'Menu Management',
  '/ingredients': 'Ingredients',
  '/orders': 'Orders',
  '/sales': 'Sales Management',
  '/data': 'Sales Management',
  '/inventory': 'Inventory',
  '/suppliers': 'Suppliers',
  '/purchases': 'Purchases',
  '/waste': 'Food Waste',
  '/expenses': 'Expenses',
  '/analytics': 'Analytics',
  '/menu-profitability': 'Menu Profitability',
  '/forecasts': 'Demand Forecasting',
  '/demand': 'Demand Forecasting',
  '/ingredient-planner': 'Ingredient Planner',
  '/ai-insights': 'Intelligence Radar',
  '/copilot': 'AI Copilot',
  '/recommendations': 'Recommendations',
  '/reports': 'Reports',
  '/users': 'Users',
  '/notifications': 'Notifications',
  '/settings': 'Settings',
  '/profile': 'Profile',
}

function SelectControl({
  icon: Icon,
  label,
  value,
  onChange,
  children,
  disabled = false,
}: {
  icon: LucideIcon
  label: string
  value: string
  onChange?: (value: string) => void
  children: ReactNode
  disabled?: boolean
}) {
  return (
    <label className="flex min-w-0 items-center gap-2 rounded-lg border border-bm-border bg-white px-2.5 py-2 text-bm-muted shadow-sm transition focus-within:border-bm-blue-600 focus-within:ring-2 focus-within:ring-bm-blue-100 sm:px-3">
      <Icon aria-hidden="true" className="shrink-0 text-bm-blue-700" size={16} strokeWidth={1.9} />
      <span className="sr-only">{label}</span>
      <select
        aria-label={label}
        className="min-w-0 flex-1 cursor-pointer appearance-none bg-transparent text-xs font-medium text-bm-text outline-none disabled:cursor-not-allowed disabled:text-bm-muted sm:text-[13px]"
        disabled={disabled}
        onChange={(event) => onChange?.(event.target.value)}
        value={value}
      >
        {children}
      </select>
      <ChevronDown aria-hidden="true" className="shrink-0 text-slate-400" size={14} />
    </label>
  )
}

export default function TopNavigation({
  restaurants,
  selectedRestaurantId,
  onRestaurantChange,
  branches = [],
  branchesLoading = false,
  branchesError = null,
  selectedBranchId = '',
  onBranchChange,
  dateRangePreset,
  onDateRangeChange,
  userEmail,
  unreadAlertCount = 0,
  onSignOut,
  onMenuClick,
}: TopNavigationProps) {
  const { pathname } = useLocation()
  const pageTitle =
    routeLabels[pathname] ??
    (pathname.startsWith('/restaurants/')
      ? 'Restaurant Details'
      : pathname.startsWith('/branches/')
        ? 'Branch Details'
        : pathname.startsWith('/menu-items/')
          ? 'Menu Item Details'
          : 'Workspace')

  const activeRestaurant = restaurants.find((item) => item.id === selectedRestaurantId) ?? null
  const activeRole: AppRole | null = activeRestaurant?.role ?? null
  const activeBranches = branches.filter((branch) => branch.is_active)
  const branchSelectorDisabled =
    !selectedRestaurantId ||
    branchesLoading ||
    Boolean(branchesError) ||
    activeBranches.length === 0 ||
    Boolean(activeRestaurant?.assigned_branch_id)
  const branchValue = branchSelectorDisabled
    ? ''
    : activeBranches.length === 1
      ? activeBranches[0].id
      : selectedBranchId

  return (
    <header className="sticky top-0 z-30 border-b border-bm-border bg-white/95 shadow-sm backdrop-blur">
      <div className="flex min-h-[4.25rem] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            aria-label="Open navigation"
            className="inline-flex size-9 shrink-0 items-center justify-center rounded-lg border border-bm-border text-bm-navy-900 transition hover:bg-bm-canvas focus-visible:outline-bm-blue-600 lg:hidden"
            onClick={onMenuClick}
            type="button"
          >
            <Menu aria-hidden="true" size={19} />
          </button>
          <div className="min-w-0">
            <Breadcrumbs items={[{ label: 'Workspace', to: '/dashboard' }, { label: pageTitle }]} />
            <h1 className="sr-only">{pageTitle}</h1>
            <div className="mt-0.5 hidden items-center gap-2 sm:flex">
              <p className="text-[11px] text-bm-muted">Restaurant intelligence workspace</p>
              {activeRole && (
                <StatusBadge tone={ROLE_META[activeRole].badgeTone}>
                  {ROLE_META[activeRole].label}
                </StatusBadge>
              )}
            </div>
          </div>
        </div>

        <div className="flex w-full items-center gap-2 sm:w-auto sm:gap-2.5">
          <div className="grid min-w-0 flex-1 grid-cols-2 gap-2 sm:flex sm:flex-none">
            <SelectControl
              icon={Building2}
              label="Restaurant"
              onChange={onRestaurantChange}
              value={selectedRestaurantId}
            >
              {restaurants.length === 0 ? (
                <option value="">No restaurants yet</option>
              ) : (
                restaurants.map((restaurant) => (
                  <option key={restaurant.id} value={restaurant.id}>
                    {restaurants.length > 1
                      ? `${restaurant.name} (${ROLE_META[restaurant.role].label})`
                      : restaurant.name}
                  </option>
                ))
              )}
            </SelectControl>
            <div className="relative flex min-w-0 items-center">
              {!branchSelectorDisabled && branchValue && (
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute -top-1 right-2 z-10 size-2 rounded-full bg-emerald-500 ring-2 ring-white"
                  title="Active branch selected"
                />
              )}
              <SelectControl
                disabled={branchSelectorDisabled}
                icon={MapPin}
                label="Branch"
                onChange={onBranchChange}
                value={branchValue}
              >
                {branchesLoading ? (
                  <option value="">Loading branches...</option>
                ) : branchesError ? (
                  <option value="">Branches unavailable</option>
                ) : activeBranches.length === 0 ? (
                  <option value="">
                    {branches.length === 0 ? 'No branches yet' : 'No active branches'}
                  </option>
                ) : activeBranches.length === 1 ? (
                  <option value={activeBranches[0].id}>{activeBranches[0].name}</option>
                ) : (
                  <>
                    <option value="">All branches</option>
                    {activeBranches.map((branch) => (
                      <option key={branch.id} value={branch.id}>
                        {branch.name}
                      </option>
                    ))}
                  </>
                )}
              </SelectControl>
            </div>
            <DateRangeSelector
              label="Default date range"
              onChange={onDateRangeChange}
              value={dateRangePreset}
            />
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {activeRole && activeRole !== 'analyst' ? (
              <Link
                aria-label={
                  unreadAlertCount > 0
                    ? `Notifications (${unreadAlertCount} unread alerts)`
                    : 'Notifications'
                }
                className="relative inline-flex size-9 items-center justify-center rounded-lg text-bm-muted transition hover:bg-bm-canvas hover:text-bm-navy-900"
                title="Low-stock & operational notifications"
                to="/notifications"
              >
                <Bell aria-hidden="true" size={19} strokeWidth={1.8} />
                {unreadAlertCount > 0 && (
                  <span className="absolute -right-0.5 -top-0.5 inline-flex min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold leading-4 text-white">
                    {unreadAlertCount > 99 ? '99+' : unreadAlertCount}
                  </span>
                )}
              </Link>
            ) : (
              <button
                aria-label="Notifications (operational alerts restricted)"
                className="relative inline-flex size-9 items-center justify-center rounded-lg text-bm-muted opacity-50 disabled:cursor-not-allowed"
                disabled
                title="Operational stock alerts are available to Owners and Managers"
                type="button"
              >
                <Bell aria-hidden="true" size={19} strokeWidth={1.8} />
              </button>
            )}

            <details className="group relative">
              <summary className="flex min-h-9 cursor-pointer list-none items-center gap-2 rounded-lg px-2 transition hover:bg-bm-canvas focus-visible:outline-bm-blue-600 [&::-webkit-details-marker]:hidden">
                <span className="flex size-8 items-center justify-center rounded-full bg-bm-blue-100 text-bm-blue-700">
                  <UserRound aria-hidden="true" size={16} />
                </span>
                <span className="hidden max-w-36 truncate text-left text-xs font-medium text-bm-text xl:block">
                  {userEmail ?? 'Account'}
                </span>
                <ChevronDown
                  aria-hidden="true"
                  className="hidden text-slate-400 transition-transform group-open:rotate-180 sm:block"
                  size={14}
                />
              </summary>
              <div className="absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border border-bm-border bg-white p-2 shadow-xl">
                <div className="border-b border-bm-border px-3 py-2">
                  <p className="text-[11px] font-medium uppercase tracking-wide text-bm-muted">
                    Signed in as
                  </p>
                  <p className="mt-1 truncate text-sm font-semibold text-bm-text">
                    {userEmail ?? 'Account'}
                  </p>
                </div>
                <button
                  className="mt-1 flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left text-sm font-medium text-bm-text transition hover:bg-bm-canvas"
                  onClick={onSignOut}
                  type="button"
                >
                  <LogOut aria-hidden="true" size={16} />
                  Sign out
                </button>
              </div>
            </details>
          </div>
        </div>
      </div>
    </header>
  )
}
