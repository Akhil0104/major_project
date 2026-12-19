import { Suspense, useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { getBranches } from '../../api/branchApi'
import { getApiErrorMessage } from '../../api/client'
import { getInventoryAlerts } from '../../api/inventoryAlertsApi'
import { createRestaurant, getRestaurants } from '../../api/restaurantApi'
import type { Branch, Restaurant } from '../../api/types'
import { PageSkeleton } from '../../components/Skeletons'
import { FormInput, PrimaryButton } from '../../components/ui'
import type { DateRangePreset } from '../../components/ui/filters'
import { useAuth } from '../auth/useAuth'
import FloatingCopilot from '../copilot/FloatingCopilot'
import MainContent from './components/MainContent'
import Sidebar from './components/Sidebar'
import TopNavigation from './components/TopNavigation'
import { isRouteAllowedForRole, ROLE_META } from './roleAccess'
import { isKnownRoute } from './routeRegistry'
import {
  COMMON_TIMEZONES,
  validateRestaurantFields,
  type RestaurantFieldErrors,
} from './restaurantValidation'
import type { WorkspaceContext } from './useWorkspace'

function readStoredWorkspaceSelection(userId?: string | null): {
  restaurantId: string
  branchId: string
} {
  if (!userId || typeof window === 'undefined') {
    return { restaurantId: '', branchId: '' }
  }
  try {
    const raw = window.localStorage.getItem(`bizmind.workspace.${userId}`)
    if (!raw) return { restaurantId: '', branchId: '' }
    const parsed = JSON.parse(raw) as { restaurantId?: unknown; branchId?: unknown }
    return {
      restaurantId: typeof parsed.restaurantId === 'string' ? parsed.restaurantId : '',
      branchId: typeof parsed.branchId === 'string' ? parsed.branchId : '',
    }
  } catch {
    return { restaurantId: '', branchId: '' }
  }
}

function writeStoredWorkspaceSelection(
  userId: string | undefined | null,
  restaurantId: string,
  branchId: string,
) {
  if (!userId || typeof window === 'undefined') return
  try {
    if (!restaurantId) {
      window.localStorage.removeItem(`bizmind.workspace.${userId}`)
      return
    }
    window.localStorage.setItem(
      `bizmind.workspace.${userId}`,
      JSON.stringify({ restaurantId, branchId }),
    )
  } catch {
    // Ignore storage quota errors cleanly.
  }
}

function resolveSelectedBranchId(items: Branch[], currentBranchId: string): string {
  const activeBranches = items.filter((branch) => branch.is_active)
  if (activeBranches.length === 0) return ''
  if (currentBranchId && activeBranches.some((branch) => branch.id === currentBranchId)) {
    return currentBranchId
  }
  if (activeBranches.length === 1) {
    return activeBranches[0].id
  }
  return ''
}

function Workspace() {
  const { user, signOut } = useAuth()
  const { pathname } = useLocation()
  const storedSelection = readStoredWorkspaceSelection(user?.id)
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [selectedId, setSelectedId] = useState(() => storedSelection.restaurantId)
  const [branches, setBranches] = useState<Branch[]>([])
  const [branchesLoading, setBranchesLoading] = useState(false)
  const [branchesError, setBranchesError] = useState<string | null>(null)
  const [selectedBranchId, setSelectedBranchId] = useState(() => storedSelection.branchId)
  const [dateRangePreset, setDateRangePreset] = useState<DateRangePreset>('30d')
  const [mobileNavigationOpen, setMobileNavigationOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [unreadAlertCount, setUnreadAlertCount] = useState(0)
  const latestRestaurantIdRef = useRef('')

  useEffect(() => {
    latestRestaurantIdRef.current = selectedId
    writeStoredWorkspaceSelection(user?.id, selectedId, selectedBranchId)
  }, [selectedId, selectedBranchId, user?.id])

  const handleSelectRestaurant = useCallback(
    (nextRestaurantId: string) => {
      if (nextRestaurantId === selectedId) return
      latestRestaurantIdRef.current = nextRestaurantId
      setSelectedId(nextRestaurantId)
      setSelectedBranchId('')
      setBranches([])
      setBranchesError(null)
      setBranchesLoading(Boolean(nextRestaurantId))
    },
    [selectedId],
  )

  const handleSelectBranch = useCallback(
    (nextBranchId: string) => {
      if (!nextBranchId) {
        setSelectedBranchId('')
        return
      }
      const allowed = branches.some(
        (branch) => branch.id === nextBranchId && branch.is_active,
      )
      if (allowed) {
        setSelectedBranchId(nextBranchId)
      }
    },
    [branches],
  )

  const refreshBranches = useCallback(async () => {
    const targetId = latestRestaurantIdRef.current
    if (!targetId) {
      setBranches([])
      setSelectedBranchId('')
      setBranchesError(null)
      setBranchesLoading(false)
      return
    }
    setBranchesLoading(true)
    setBranchesError(null)
    try {
      const items = await getBranches(targetId)
      if (latestRestaurantIdRef.current !== targetId) return
      setBranches(items)
      setSelectedBranchId((current) => resolveSelectedBranchId(items, current))
      setBranchesError(null)
    } catch (requestError) {
      if (latestRestaurantIdRef.current !== targetId) return
      setBranches([])
      setSelectedBranchId('')
      setBranchesError(getApiErrorMessage(requestError))
    } finally {
      if (latestRestaurantIdRef.current === targetId) {
        setBranchesLoading(false)
      }
    }
  }, [])

  async function refreshRestaurants() {
    try {
      const data = await getRestaurants()
      setRestaurants(data)
      const fallbackId =
        data.find((restaurant) => isRouteAllowedForRole(pathname, restaurant.role))?.id ??
        data[0]?.id ??
        ''
      setSelectedId((current) => {
        const nextId = data.some((restaurant) => restaurant.id === current)
          ? current
          : fallbackId
        if (nextId !== current) {
          latestRestaurantIdRef.current = nextId
          setSelectedBranchId('')
          setBranches([])
          setBranchesError(null)
          setBranchesLoading(Boolean(nextId))
        }
        return nextId
      })
      setError(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    getRestaurants()
      .then((data) => {
        if (active) {
          setRestaurants(data)
          const saved = readStoredWorkspaceSelection(user?.id)
          const savedMatch = data.some((restaurant) => restaurant.id === saved.restaurantId)
            ? saved.restaurantId
            : ''
          const initialId = savedMatch || (data[0]?.id ?? '')
          setSelectedId((current) =>
            data.some((restaurant) => restaurant.id === current) ? current : initialId,
          )
          setBranchesLoading(Boolean(initialId))
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [user?.id])

  useEffect(() => {
    if (!selectedId) return
    let active = true
    getBranches(selectedId)
      .then((items) => {
        if (!active) return
        setBranches(items)
        setSelectedBranchId((current) => resolveSelectedBranchId(items, current))
        setBranchesError(null)
      })
      .catch((requestError: unknown) => {
        if (!active) return
        setBranches([])
        setSelectedBranchId('')
        setBranchesError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) {
          setBranchesLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [selectedId])

  const selectedRestaurant = restaurants.find((restaurant) => restaurant.id === selectedId)
  const selectedBranch =
    branches.find((branch) => branch.id === selectedBranchId && branch.is_active) ?? null

  useEffect(() => {
    if (!selectedRestaurant || selectedRestaurant.role === 'analyst') {
      return
    }
    let active = true
    getInventoryAlerts(selectedRestaurant.id, { status: 'open' })
      .then((res) => {
        if (active) setUnreadAlertCount(res.unread_count)
      })
      .catch(() => {
        if (active) setUnreadAlertCount(0)
      })
    return () => {
      active = false
    }
  }, [selectedRestaurant])

  return (
    <div
      className={`min-h-screen bg-bm-canvas transition-[padding] duration-200 ${
        sidebarCollapsed ? 'lg:pl-20' : 'lg:pl-72'
      }`}
    >
      <a
        className="sr-only z-[60] rounded-md bg-white px-4 py-2 text-sm font-semibold text-bm-navy-950 focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
        href="#main-content"
      >
        Skip to content
      </a>
      <Sidebar
        activeRole={selectedRestaurant?.role}
        collapsed={sidebarCollapsed}
        mobileOpen={mobileNavigationOpen}
        onClose={() => setMobileNavigationOpen(false)}
        onSignOut={signOut}
        onToggleCollapse={() => setSidebarCollapsed((current) => !current)}
        userEmail={user?.email}
      />
      <div className="min-h-screen min-w-0">
        <TopNavigation
          branches={branches}
          branchesError={branchesError}
          branchesLoading={branchesLoading}
          dateRangePreset={dateRangePreset}
          onBranchChange={handleSelectBranch}
          onDateRangeChange={setDateRangePreset}
          onMenuClick={() => setMobileNavigationOpen(true)}
          onRestaurantChange={handleSelectRestaurant}
          onSignOut={signOut}
          restaurants={restaurants}
          selectedBranchId={selectedBranch?.id ?? ''}
          selectedRestaurantId={selectedId}
          unreadAlertCount={selectedRestaurant?.role === 'analyst' ? 0 : unreadAlertCount}
          userEmail={user?.email}
        />
        <MainContent>
          {loading ? (
            <p className="text-sm text-bm-muted" role="status">Loading your restaurants...</p>
          ) : error ? (
            <div
              className="rounded-xl border border-red-200 bg-red-50 p-5 text-sm text-red-800"
              role="alert"
            >
              {error}
              <button
                className="ml-3 font-semibold underline"
                onClick={() => void refreshRestaurants()}
                type="button"
              >
                Retry
              </button>
            </div>
          ) : selectedRestaurant ? (
            !isRouteAllowedForRole(pathname, selectedRestaurant.role) &&
            isKnownRoute(pathname) ? (
              <section
                className="mx-auto max-w-xl rounded-2xl border border-amber-200 bg-white p-7 shadow-sm"
                role="alert"
              >
                <p className="text-xs font-semibold uppercase tracking-[0.14em] text-amber-700">
                  Access restricted ({ROLE_META[selectedRestaurant.role].label})
                </p>
                <h2 className="mt-2 text-xl font-semibold text-bm-text">
                  You do not have permission to view this page
                </h2>
                <p className="mt-2 text-sm leading-6 text-bm-muted">
                  Your assigned role for {selectedRestaurant.name} is{' '}
                  <span className="font-semibold text-bm-text">
                    {ROLE_META[selectedRestaurant.role].label}
                  </span>
                  . Contact a restaurant Owner if you need different workspace permissions.
                </p>
                <Link
                  className="mt-5 inline-flex items-center rounded-xl bg-bm-navy-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-bm-navy-800"
                  to="/dashboard"
                >
                  Return to Dashboard
                </Link>
              </section>
            ) : (
              <Suspense fallback={<PageSkeleton label="Loading page..." />}>
                <Outlet
                  context={{
                    restaurant: selectedRestaurant,
                    restaurants,
                    selectedRestaurantId: selectedId,
                    selectRestaurant: handleSelectRestaurant,
                    refreshRestaurants,
                    branches,
                    branchesLoading,
                    branchesError,
                    selectedBranch,
                    selectedBranchId: selectedBranch?.id ?? '',
                    selectBranch: handleSelectBranch,
                    refreshBranches,
                    dateRangePreset,
                    setDateRangePreset,
                  } satisfies WorkspaceContext}
                />
              </Suspense>
            )
          ) : (
            <RestaurantSetup onCreated={refreshRestaurants} />
          )}
        </MainContent>
      </div>
      <FloatingCopilot
        dateRangePreset={dateRangePreset}
        restaurant={selectedRestaurant ?? null}
        selectedBranch={selectedBranch}
      />
    </div>
  )
}

function RestaurantSetup({ onCreated }: { onCreated: () => Promise<void> }) {
  const [name, setName] = useState('')
  const [timezone, setTimezone] = useState('UTC')
  const [currency, setCurrency] = useState('USD')
  const [fieldErrors, setFieldErrors] = useState<RestaurantFieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return

    const trimmedName = name.trim()
    const trimmedTimezone = timezone.trim()
    const normalizedCurrency = currency.trim().toUpperCase()
    const errors = validateRestaurantFields({
      name: trimmedName,
      timezone: trimmedTimezone,
      currency: normalizedCurrency,
    })
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      setError(null)
      return
    }

    setSaving(true)
    setFieldErrors({})
    setError(null)
    try {
      await createRestaurant({
        name: trimmedName,
        timezone: trimmedTimezone,
        currency: normalizedCurrency,
      })
      await onCreated()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="mx-auto max-w-xl rounded-2xl border border-bm-border bg-white p-7 shadow-sm sm:p-9">
      <p className="text-sm font-semibold text-bm-blue-700">First step</p>
      <h2 className="mt-2 text-2xl font-semibold tracking-tight text-bm-text">Add your restaurant</h2>
      <p className="mt-2 text-sm leading-6 text-bm-muted">
        Set the business timezone and reporting currency before adding sales data.
      </p>
      <form className="mt-7 space-y-4" noValidate onSubmit={handleSubmit}>
        <FormInput
          disabled={saving}
          error={fieldErrors.name}
          label="Restaurant name"
          maxLength={160}
          onChange={(event) => {
            setName(event.target.value)
            if (fieldErrors.name) setFieldErrors((current) => ({ ...current, name: undefined }))
          }}
          required
          value={name}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <FormInput
            disabled={saving}
            error={fieldErrors.timezone}
            label="IANA timezone"
            list="setup-timezone-options"
            maxLength={64}
            onChange={(event) => {
              setTimezone(event.target.value)
              if (fieldErrors.timezone) {
                setFieldErrors((current) => ({ ...current, timezone: undefined }))
              }
            }}
            placeholder="America/New_York"
            required
            value={timezone}
          />
          <datalist id="setup-timezone-options">
            {COMMON_TIMEZONES.map((zone) => (
              <option key={zone} value={zone} />
            ))}
          </datalist>
          <FormInput
            className="uppercase"
            disabled={saving}
            error={fieldErrors.currency}
            label="Currency code"
            maxLength={3}
            onChange={(event) => {
              setCurrency(event.target.value.toUpperCase())
              if (fieldErrors.currency) {
                setFieldErrors((current) => ({ ...current, currency: undefined }))
              }
            }}
            required
            value={currency}
          />
        </div>
        {error && (
          <p className="text-sm text-bm-critical" role="alert">
            {error}
          </p>
        )}
        <PrimaryButton disabled={saving} type="submit">
          {saving ? 'Saving...' : 'Create restaurant'}
        </PrimaryButton>
      </form>
    </section>
  )
}

export default Workspace
