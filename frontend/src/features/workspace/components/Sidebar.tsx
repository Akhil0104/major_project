import {
  BarChart3,
  Boxes,
  BrainCircuit,
  ChevronDown,
  CircleDollarSign,
  LayoutDashboard,
  PackageOpen,
  PanelLeftClose,
  PanelLeftOpen,
  Receipt,
  Store,
  UsersRound,
  Utensils,
  UserRound,
  Settings2,
  GitBranch,
  Moon,
  Sun,
  X,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { isRouteAllowedForRole, ROLE_META, type AppRole } from '../roleAccess'

type SidebarProps = {
  mobileOpen: boolean
  onClose: () => void
  collapsed: boolean
  onToggleCollapse: () => void
  activeRole?: AppRole
  userEmail?: string
  onSignOut?: () => void
}

type NavigationItem = {
  label: string
  to: string
  icon: LucideIcon
}

type NavigationSection = {
  label: string
  icon: LucideIcon
  items: NavigationItem[]
}

const OWNER_SECTIONS: NavigationSection[] = [
  {
    label: 'Overview',
    icon: LayoutDashboard,
    items: [{ label: 'Dashboard', to: '/dashboard', icon: LayoutDashboard }],
  },
  {
    label: 'Restaurant Operations',
    icon: Store,
    items: [
      { label: 'Restaurants', to: '/restaurants', icon: Store },
      { label: 'Branches', to: '/branches', icon: GitBranch },
      { label: 'Menu Management', to: '/menu', icon: Utensils },
      { label: 'Sales', to: '/sales', icon: CircleDollarSign },
      { label: 'Inventory', to: '/inventory', icon: Boxes },
      { label: 'Suppliers & Procurement', to: '/purchases', icon: PackageOpen },
      { label: 'Waste & Expenses', to: '/expenses', icon: Receipt },
    ],
  },
  {
    label: 'Business Intelligence',
    icon: BarChart3,
    items: [{ label: 'Analytics', to: '/analytics', icon: BarChart3 }],
  },
  {
    label: 'AI Intelligence',
    icon: BrainCircuit,
    items: [{ label: 'Intelligence Radar', to: '/ai-insights', icon: BrainCircuit }],
  },
  {
    label: 'Administration',
    icon: Settings2,
    items: [
      { label: 'Users & Roles', to: '/users', icon: UsersRound },
      { label: 'Settings', to: '/settings', icon: Settings2 },
      { label: 'Profile', to: '/profile', icon: UserRound },
    ],
  },
]

const MANAGER_SECTIONS: NavigationSection[] = [
  {
    label: 'Overview',
    icon: LayoutDashboard,
    items: [{ label: 'Dashboard', to: '/dashboard', icon: LayoutDashboard }],
  },
  {
    label: 'Restaurant Operations',
    icon: Store,
    items: [
      { label: 'Menu Management', to: '/menu', icon: Utensils },
      { label: 'Sales Management', to: '/sales', icon: CircleDollarSign },
      { label: 'Inventory', to: '/inventory', icon: Boxes },
      { label: 'Suppliers & Procurement', to: '/purchases', icon: PackageOpen },
      { label: 'Waste & Expenses', to: '/expenses', icon: Receipt },
    ],
  },
  {
    label: 'Business Intelligence',
    icon: BarChart3,
    items: [{ label: 'Analytics', to: '/analytics', icon: BarChart3 }],
  },
  {
    label: 'AI Intelligence',
    icon: BrainCircuit,
    items: [{ label: 'Intelligence Radar', to: '/ai-insights', icon: BrainCircuit }],
  },
  {
    label: 'Account',
    icon: UserRound,
    items: [{ label: 'Profile', to: '/profile', icon: UserRound }],
  },
]

const ANALYST_SECTIONS: NavigationSection[] = [
  {
    label: 'Overview',
    icon: LayoutDashboard,
    items: [{ label: 'Dashboard', to: '/dashboard', icon: LayoutDashboard }],
  },
  {
    label: 'Business Intelligence',
    icon: BarChart3,
    items: [
      { label: 'Sales Overview', to: '/sales', icon: CircleDollarSign },
      { label: 'Analytics', to: '/analytics', icon: BarChart3 },
      { label: 'Menu Profitability', to: '/menu-profitability', icon: Utensils },
      { label: 'Demand Forecasting', to: '/forecasts', icon: PackageOpen },
      { label: 'Reports', to: '/reports', icon: Receipt },
      { label: 'Ingredient Planning', to: '/ingredient-planner', icon: Boxes },
    ],
  },
  {
    label: 'AI Intelligence',
    icon: BrainCircuit,
    items: [{ label: 'Intelligence Radar', to: '/ai-insights', icon: BrainCircuit }],
  },
  {
    label: 'Account',
    icon: UserRound,
    items: [{ label: 'Profile', to: '/profile', icon: UserRound }],
  },
]

const SECTIONS_BY_ROLE: Record<AppRole, NavigationSection[]> = {
  owner: OWNER_SECTIONS,
  manager: MANAGER_SECTIONS,
  analyst: ANALYST_SECTIONS,
}

type Theme = 'light' | 'dark'

function readTheme(): Theme {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

function ThemeToggle({ collapsed }: { collapsed: boolean }) {
  const [theme, setTheme] = useState<Theme>(readTheme)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    document.documentElement.style.colorScheme = theme
    localStorage.setItem('bizmind-theme', theme)
  }, [theme])

  const nextTheme = theme === 'dark' ? 'light' : 'dark'
  const label = `Switch to ${nextTheme} theme`

  return (
    <button
      aria-label={label}
      aria-pressed={theme === 'dark'}
      className={`bm-theme-toggle flex min-h-10 items-center rounded-lg text-sm font-medium text-slate-300 transition hover:bg-white/10 hover:text-white ${collapsed ? 'justify-center' : 'gap-3 px-3'
        }`}
      onClick={() => setTheme(nextTheme)}
      title={label}
      type="button"
    >
      {theme === 'dark' ? (
        <Sun aria-hidden="true" size={18} />
      ) : (
        <Moon aria-hidden="true" size={18} />
      )}
      {!collapsed && <span>{theme === 'dark' ? 'Light theme' : 'Dark theme'}</span>}
    </button>
  )
}

function AccountProfile({
  collapsed,
  activeRole,
  userEmail,
  onSignOut,
  onNavigate,
}: {
  collapsed: boolean
  activeRole: AppRole
  userEmail?: string
  onSignOut?: () => void
  onNavigate?: () => void
}) {
  const initials =
    userEmail
      ?.split('@')[0]
      .split(/[._-]/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join('') || 'BM'

  return (
    <div
      className={`mt-3 border-t border-white/10 pt-3 ${collapsed ? 'flex justify-center' : ''}`}
    >
      <Link
        aria-label="Open profile"
        className={`flex min-h-12 items-center rounded-xl text-white transition hover:bg-white/10 ${collapsed ? 'justify-center' : 'gap-3 px-3'
          }`}
          onClick={onNavigate}
        to="/profile"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-bm-blue-600 text-xs font-bold text-white">
          {initials}
        </span>
        {!collapsed && (
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-semibold">
              {userEmail ?? 'BizMind account'}
            </span>
            <span className="mt-0.5 block text-[10px] font-semibold tracking-wide text-slate-400">
              {ROLE_META[activeRole].label} · PROFILE
            </span>
          </span>
        )}
      </Link>
      {!collapsed && onSignOut && (
        <button
          className="mt-1 w-full rounded-lg px-3 py-2 text-left text-xs font-medium text-slate-400 transition hover:bg-white/10 hover:text-white"
          onClick={() => {
            onSignOut?.()
            onNavigate?.()
          }}
          type="button"
        >
          Sign out
        </button>
      )}
    </div>
  )
}

function NavigationContent({
  collapsed,
  onNavigate,
  activeRole = 'owner',
  userEmail,
  onSignOut,
}: {
  collapsed: boolean
  onNavigate?: () => void
  activeRole?: AppRole
  userEmail?: string
  onSignOut?: () => void
}) {
  const { pathname } = useLocation()
  const navRef = useRef<HTMLElement>(null)
  const activeLinkRef = useRef<HTMLAnchorElement | null>(null)
  const indicatorRef = useRef<HTMLSpanElement>(null)
  const visibleSections = SECTIONS_BY_ROLE[activeRole]
    .map((section) => ({
      ...section,
      items: section.items.filter((item) => isRouteAllowedForRole(item.to, activeRole)),
    }))
    .filter((section) => section.items.length > 0)

  useEffect(() => {
    const nav = navRef.current
    if (!nav) return

    let frameId = 0
    const positionIndicator = () => {
      const activeLink = activeLinkRef.current
      const indicator = indicatorRef.current
      if (!activeLink || !indicator) return

      const navRect = nav.getBoundingClientRect()
      const linkRect = activeLink.getBoundingClientRect()
      indicator.style.setProperty('--indicator-left', `${linkRect.left - navRect.left}px`)
      indicator.style.setProperty(
        '--indicator-y',
        `${linkRect.top - navRect.top + nav.scrollTop}px`,
      )
      indicator.style.setProperty('--indicator-width', `${linkRect.width}px`)
      indicator.style.setProperty('--indicator-height', `${linkRect.height}px`)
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
    nav.addEventListener('scroll', scheduleIndicator)
    return () => {
      window.removeEventListener('resize', scheduleIndicator)
      nav.removeEventListener('scroll', scheduleIndicator)
      if (frameId) window.cancelAnimationFrame(frameId)
    }
  }, [activeRole, collapsed, pathname])

  function isRouteActive(to: string, navLinkActive: boolean) {
    if (navLinkActive) return true
    if (to === '/menu' && pathname.startsWith('/menu-items/')) return true
    return false
  }
  return (
    <>
      <Link
        aria-label="BizMind dashboard"
        className={`flex items-center rounded-xl py-2 text-white focus-visible:outline-white ${collapsed ? 'justify-center px-0' : 'gap-3 px-2'
          }`}
        onClick={onNavigate}
        to="/dashboard"
      >
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-bm-blue-600 text-white shadow-sm">
          <BrainCircuit aria-hidden="true" size={23} strokeWidth={1.8} />
        </span>
        {!collapsed && (
          <span className="min-w-0">
            <span className="block text-lg font-semibold tracking-tight">BizMind</span>
            <span className="block text-[10px] font-medium tracking-wide text-slate-400">
              {ROLE_META[activeRole].label} WORKSPACE
            </span>
          </span>
        )}
      </Link>

      <nav
        aria-label="Main navigation"
        className={`bm-shell-nav mt-7 flex-1 space-y-3 overflow-y-auto pb-5 ${collapsed ? 'overflow-x-visible' : ''
          }`}
        ref={navRef}
      >
        <span aria-hidden="true" className="bm-active-indicator" ref={indicatorRef} />
        {visibleSections.map(({ label, icon: SectionIcon, items }) => (
          <details className="group/nav-section" key={label} open>
            <summary
              aria-label={collapsed ? label : undefined}
              className={`flex min-h-9 cursor-pointer list-none items-center rounded-lg text-[10px] font-semibold uppercase tracking-[0.13em] text-slate-400 transition hover:bg-white/5 hover:text-slate-200 [&::-webkit-details-marker]:hidden ${collapsed ? 'justify-center px-0' : 'gap-2 px-3'
                }`}
              title={collapsed ? label : undefined}
            >
              <SectionIcon aria-hidden="true" className="shrink-0" size={16} />
              {!collapsed && <span className="min-w-0 flex-1 truncate">{label}</span>}
              {!collapsed && (
                <ChevronDown
                  aria-hidden="true"
                  className="shrink-0 transition-transform group-open/nav-section:rotate-180"
                  size={13}
                />
              )}
            </summary>
            <ul className={`mt-1 space-y-0.5 ${collapsed ? '' : 'pl-1'}`}>
              {items.map(({ label: itemLabel, to, icon: Icon }) => (
                <li key={to}>
                  <NavLink
                    aria-label={collapsed ? itemLabel : undefined}
                    className={({ isActive }) => {
                      const active = isRouteActive(to, isActive)
                      return `group/nav-item relative z-10 flex min-h-9 items-center rounded-lg text-[13px] font-medium transition-colors ${collapsed ? 'justify-center px-0' : 'gap-3 px-3'
                      } ${active
                        ? 'text-white'
                        : 'text-slate-300 hover:bg-white/5 hover:text-white'
                      }`
                    }}
                    end={to === '/dashboard'}
                    onClick={onNavigate}
                    ref={(element) => {
                      if (isRouteActive(to, Boolean(element?.getAttribute('aria-current')))) {
                        activeLinkRef.current = element
                      }
                    }}
                    title={collapsed ? itemLabel : undefined}
                    to={to}
                  >
                    {({ isActive }) => {
                      const active = isRouteActive(to, isActive)
                      return (
                        <>
                          <Icon
                            aria-hidden="true"
                            className="relative z-10 shrink-0"
                            size={17}
                            strokeWidth={1.8}
                          />
                          {!collapsed && (
                            <span className="relative z-10 min-w-0 flex-1 truncate">
                              {itemLabel}
                            </span>
                          )}
                          {!collapsed && (
                            <ChevronDown
                              aria-hidden="true"
                              className={`relative z-10 rotate-[-90deg] transition ${active ? 'opacity-70' : 'opacity-0'}`}
                              size={13}
                            />
                          )}
                        </>
                      )
                    }}
                  </NavLink>
                </li>
              ))}
            </ul>
          </details>
        ))}
      </nav>

      <div className={`border-t border-white/10 pt-3 ${collapsed ? 'text-center' : ''}`}>
        <ThemeToggle collapsed={collapsed} />
        <AccountProfile
          activeRole={activeRole}
          collapsed={collapsed}
          onNavigate={onNavigate}
          onSignOut={onSignOut}
          userEmail={userEmail}
        />
        {!collapsed && (
          <p className="px-3 py-2 text-[11px] leading-5 text-slate-500">
            Decisions grounded in your data
          </p>
        )}
      </div>
    </>
  )
}

export default function Sidebar({
  mobileOpen,
  onClose,
  collapsed,
  onToggleCollapse,
  activeRole = 'owner',
  userEmail,
  onSignOut,
}: SidebarProps) {
  const widthClass = collapsed ? 'w-20 px-2' : 'w-72 px-4'

  return (
    <>
      <aside
        className={`bm-shell-sidebar fixed inset-y-0 left-0 z-40 hidden flex-col py-5 text-white shadow-xl transition-[width] duration-200 lg:flex ${widthClass}`}
      >
        <NavigationContent
          activeRole={activeRole}
          collapsed={collapsed}
          onSignOut={onSignOut}
          userEmail={userEmail}
        />
        <button
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className={`mt-2 flex min-h-10 items-center rounded-lg text-sm font-medium text-slate-300 transition hover:bg-white/5 hover:text-white ${collapsed ? 'justify-center' : 'gap-3 px-3'
            }`}
          onClick={onToggleCollapse}
          type="button"
        >
          {collapsed ? (
            <PanelLeftOpen aria-hidden="true" size={18} />
          ) : (
            <PanelLeftClose aria-hidden="true" size={18} />
          )}
          {!collapsed && <span>Collapse sidebar</span>}
        </button>
      </aside>

      {mobileOpen && (
          <div className="bm-mobile-overlay fixed inset-0 z-50 lg:hidden">
            <button
              aria-label="Close navigation"
              className="absolute inset-0 cursor-default bg-bm-navy-950/55"
              onClick={onClose}
              type="button"
            />
            <aside
              aria-label="Mobile navigation"
              className="bm-shell-sidebar bm-mobile-sidebar relative flex h-full w-[min(20rem,88vw)] flex-col px-4 py-5 text-white shadow-2xl"
            >
              <div className="mb-3 flex items-center justify-end">
                <button
                  aria-label="Close navigation"
                  className="rounded-lg p-2 text-slate-300 transition hover:bg-white/10 hover:text-white"
                  onClick={onClose}
                  type="button"
                >
                  <X aria-hidden="true" size={20} />
                </button>
              </div>
              <NavigationContent
                activeRole={activeRole}
                collapsed={false}
                onNavigate={onClose}
                onSignOut={onSignOut}
                userEmail={userEmail}
              />
            </aside>
          </div>
        )}
    </>
  )
}
