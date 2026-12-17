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
  Sparkles,
  Store,
  UsersRound,
  Utensils,
  UserRound,
  Settings2,
  GitBranch,
  X,
  type LucideIcon,
} from 'lucide-react'
import { AnimatePresence, motion } from 'framer-motion'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { BIZMIND_EASE } from '../../../components/motionConfig'
import { isRouteAllowedForRole, ROLE_META, type AppRole } from '../roleAccess'

type SidebarProps = {
  mobileOpen: boolean
  onClose: () => void
  collapsed: boolean
  onToggleCollapse: () => void
  activeRole?: AppRole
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
    items: [
      { label: 'Intelligence Radar', to: '/ai-insights', icon: BrainCircuit },
      { label: 'AI Copilot', to: '/copilot', icon: Sparkles },
    ],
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
    items: [
      { label: 'Intelligence Radar', to: '/ai-insights', icon: BrainCircuit },
      { label: 'AI Copilot', to: '/copilot', icon: Sparkles },
    ],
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
    ],
  },
  {
    label: 'AI Intelligence',
    icon: BrainCircuit,
    items: [
      { label: 'Intelligence Radar', to: '/ai-insights', icon: BrainCircuit },
      { label: 'AI Copilot', to: '/copilot', icon: Sparkles },
    ],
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

function NavigationContent({
  collapsed,
  onNavigate,
  pillLayoutId,
  activeRole = 'owner',
}: {
  collapsed: boolean
  onNavigate?: () => void
  pillLayoutId: string
  activeRole?: AppRole
}) {
  const { pathname } = useLocation()
  const visibleSections = SECTIONS_BY_ROLE[activeRole]
    .map((section) => ({
      ...section,
      items: section.items.filter((item) => isRouteAllowedForRole(item.to, activeRole)),
    }))
    .filter((section) => section.items.length > 0)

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
        className={`mt-7 flex-1 space-y-3 overflow-y-auto pb-5 ${collapsed ? 'overflow-x-visible' : ''
          }`}
      >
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
                      return `group/nav-item relative flex min-h-9 items-center rounded-lg text-[13px] font-medium transition-colors ${collapsed ? 'justify-center px-0' : 'gap-3 px-3'
                      } ${active
                        ? 'text-white'
                        : 'text-slate-300 hover:bg-white/5 hover:text-white'
                      }`
                    }}
                    end={to === '/dashboard'}
                    onClick={onNavigate}
                    title={collapsed ? itemLabel : undefined}
                    to={to}
                  >
                    {({ isActive }) => {
                      const active = isRouteActive(to, isActive)
                      return (
                        <>
                          {active && (
                            <motion.span
                              aria-hidden="true"
                              className="absolute inset-0 rounded-lg bg-white/12 shadow-sm"
                              layoutId={pillLayoutId}
                              transition={{ duration: 0.2, ease: BIZMIND_EASE }}
                            />
                          )}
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
}: SidebarProps) {
  const widthClass = collapsed ? 'w-20 px-2' : 'w-72 px-4'

  return (
    <>
      <aside
        className={`fixed inset-y-0 left-0 z-40 hidden flex-col bg-bm-navy-950 py-5 text-white shadow-xl transition-[width] duration-200 lg:flex ${widthClass}`}
      >
        <NavigationContent
          activeRole={activeRole}
          collapsed={collapsed}
          pillLayoutId={mobileOpen ? 'desktopNavPill' : 'activeNavPill'}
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

      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            animate={{ opacity: 1 }}
            className="fixed inset-0 z-50 lg:hidden"
            exit={{ opacity: 0 }}
            initial={{ opacity: 0 }}
            transition={{ duration: 0.18, ease: BIZMIND_EASE }}
          >
            <button
              aria-label="Close navigation"
              className="absolute inset-0 cursor-default bg-bm-navy-950/55"
              onClick={onClose}
              type="button"
            />
            <motion.aside
              animate={{ x: 0 }}
              aria-label="Mobile navigation"
              className="relative flex h-full w-[min(20rem,88vw)] flex-col bg-bm-navy-950 px-4 py-5 text-white shadow-2xl"
              exit={{ x: -320 }}
              initial={{ x: -320 }}
              transition={{ duration: 0.22, ease: BIZMIND_EASE }}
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
                pillLayoutId="mobileNavPill"
              />
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}
