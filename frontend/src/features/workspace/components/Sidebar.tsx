import {
  BarChart3,
  Boxes,
  BrainCircuit,
  ChevronDown,
  CircleDollarSign,
  FileUp,
  FolderTree,
  LayoutDashboard,
  MenuSquare,
  PackageOpen,
  PanelLeftClose,
  PanelLeftOpen,
  Receipt,
  ShoppingBasket,
  Sparkles,
  Store,
  Truck,
  UsersRound,
  Utensils,
  UserRound,
  Bell,
  Settings2,
  ClipboardList,
  GitBranch,
  Lightbulb,
  X,
  type LucideIcon,
} from 'lucide-react'
import { AnimatePresence, motion } from 'framer-motion'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { BIZMIND_EASE } from '../../../components/motionConfig'

type SidebarProps = {
  mobileOpen: boolean
  onClose: () => void
  collapsed: boolean
  onToggleCollapse: () => void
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

const navigationSections: NavigationSection[] = [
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
      { label: 'Menu Categories', to: '/menu-categories', icon: FolderTree },
      { label: 'Menu Management', to: '/menu', icon: Utensils },
      { label: 'Recipes', to: '/recipes', icon: ClipboardList },
      { label: 'Ingredients', to: '/ingredients', icon: Boxes },
      { label: 'Orders', to: '/orders', icon: ShoppingBasket },
      { label: 'Sales', to: '/sales', icon: CircleDollarSign },
      { label: 'Sales Import', to: '/data', icon: FileUp },
      { label: 'Inventory', to: '/inventory', icon: Boxes },
      { label: 'Suppliers', to: '/suppliers', icon: Truck },
      { label: 'Purchases', to: '/purchases', icon: PackageOpen },
      { label: 'Food Waste', to: '/waste', icon: MenuSquare },
      { label: 'Expenses', to: '/expenses', icon: Receipt },
    ],
  },
  {
    label: 'Business Intelligence',
    icon: BarChart3,
    items: [
      { label: 'Analytics', to: '/analytics', icon: BarChart3 },
      { label: 'Menu Profitability', to: '/menu-profitability', icon: CircleDollarSign },
      { label: 'Demand Forecasting', to: '/forecasts', icon: ClipboardList },
      { label: 'Ingredient Planner', to: '/ingredient-planner', icon: Boxes },
      { label: 'Reports', to: '/reports', icon: FileUp },
    ],
  },
  {
    label: 'AI Intelligence',
    icon: BrainCircuit,
    items: [
      { label: 'Intelligence Radar', to: '/ai-insights', icon: BrainCircuit },
      { label: 'AI Copilot', to: '/copilot', icon: Sparkles },
      { label: 'Recommendations', to: '/recommendations', icon: Lightbulb },
    ],
  },
  {
    label: 'Administration',
    icon: Settings2,
    items: [
      { label: 'Users', to: '/users', icon: UsersRound },
      { label: 'Notifications', to: '/notifications', icon: Bell },
      { label: 'Settings', to: '/settings', icon: Settings2 },
      { label: 'Profile', to: '/profile', icon: UserRound },
    ],
  },
]

function NavigationContent({
  collapsed,
  onNavigate,
  pillLayoutId,
}: {
  collapsed: boolean
  onNavigate?: () => void
  pillLayoutId: string
}) {
  const { pathname } = useLocation()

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
              RESTAURANT INTELLIGENCE
            </span>
          </span>
        )}
      </Link>

      <nav
        aria-label="Main navigation"
        className={`mt-7 flex-1 space-y-3 overflow-y-auto pb-5 ${collapsed ? 'overflow-x-visible' : ''
          }`}
      >
        {navigationSections.map(({ label, icon: SectionIcon, items }) => (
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
}: SidebarProps) {
  const widthClass = collapsed ? 'w-20 px-2' : 'w-72 px-4'

  return (
    <>
      <aside
        className={`fixed inset-y-0 left-0 z-40 hidden flex-col bg-bm-navy-950 py-5 text-white shadow-xl transition-[width] duration-200 lg:flex ${widthClass}`}
      >
        <NavigationContent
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
