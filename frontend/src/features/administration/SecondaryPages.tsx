import {
  AlertTriangle,
  Bell,
  BrainCircuit,
  CheckCircle2,
  GitBranch,
  Info,
  MailCheck,
  RefreshCw,
  Settings2,
  ShieldCheck,
  UserRound,
  UsersRound,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getSystemReadiness, type HealthStatusResponse } from '../../api/healthApi'
import { getIntelligenceRadar } from '../../api/intelligenceApi'
import {
  getInventoryAlerts,
  markInventoryAlertRead,
  type InventoryAlertRecord,
} from '../../api/inventoryAlertsApi'
import {
  assignMembership,
  getMemberships,
  removeMembership,
  updateMembership,
} from '../../api/membershipApi'
import { updateRestaurant } from '../../api/restaurantApi'
import type {
  Branch,
  IntelligenceRadar,
  IntelligenceSignal,
  Restaurant,
  SignalSeverity,
  TeamMembership,
} from '../../api/types'
import { InteractiveCard, StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { KpiCardSkeleton, TableSkeleton } from '../../components/Skeletons'
import {
  DataTable,
  DateRangeSelector,
  EmptyState,
  ErrorState,
  FilterDropdown,
  FormInput,
  Modal,
  PageHeader,
  PrimaryButton,
  RoleBanner,
  SecondaryButton,
  StatCard,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
  type DateRangePreset,
} from '../../components/ui'
import {
  disableTwoFactor,
  enableTwoFactor,
  fetchCurrentUser,
  regenerateRecoveryCodes,
  sendEmailVerification,
  updateProfile,
  verifyEmailCode,
} from '../auth/authApi'
import { OtpCodeInput } from '../auth/OtpCodeInput'
import { useAuth } from '../auth/useAuth'
import { dashboardDateRanges } from '../shared/dateRange'
import {
  COMMON_TIMEZONES,
  validateRestaurantFields,
  type RestaurantFieldErrors,
} from '../workspace/restaurantValidation'
import { useWorkspace } from '../workspace/useWorkspace'

type RoleDefinitionRow = {
  key: 'owner' | 'manager' | 'analyst'
  name: string
  scope: string
  permissionsNote: string
}

const BACKEND_ROLE_DEFINITIONS: RoleDefinitionRow[] = [
  {
    key: 'owner',
    name: 'Owner',
    scope: 'Full restaurant control',
    permissionsNote:
      'Can edit restaurant settings, manage branches, approve purchase orders, and modify operational records.',
  },
  {
    key: 'manager',
    name: 'Manager',
    scope: 'Operational management',
    permissionsNote:
      'Can manage menu, recipes, inventory, suppliers, purchases, orders, sales, waste, and expenses; cannot edit restaurant settings.',
  },
  {
    key: 'analyst',
    name: 'Analyst',
    scope: 'Read-only intelligence',
    permissionsNote:
      'Can view dashboards, sales analytics, forecasts, Intelligence Radar, reports, and Copilot insights without write access.',
  },
]

function roleTone(role: string) {
  if (role === 'owner') return 'success' as const
  if (role === 'manager') return 'info' as const
  return 'neutral' as const
}

function severityTone(severity: SignalSeverity) {
  if (severity === 'critical') return 'critical' as const
  if (severity === 'warning') return 'warning' as const
  return 'info' as const
}

export function ProfilePage() {
  const { user, updateUser, signOut } = useAuth()
  const {
    restaurant,
    restaurants,
    selectedRestaurantId,
    selectRestaurant,
    selectedBranch,
  } = useWorkspace()

  const [otpSent, setOtpSent] = useState(false)
  const [otpCode, setOtpCode] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const [securityBusy, setSecurityBusy] = useState(false)
  const [securityError, setSecurityError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  const [disableModalOpen, setDisableModalOpen] = useState(false)
  const [disablePassword, setDisablePassword] = useState('')
  const [disableError, setDisableError] = useState<string | null>(null)
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([])

  const [editingProfile, setEditingProfile] = useState(false)
  const [profileFullName, setProfileFullName] = useState(user?.full_name ?? '')
  const [profilePhone, setProfilePhone] = useState(user?.phone ?? '')
  const [profileError, setProfileError] = useState<string | null>(null)
  const [profileSaving, setProfileSaving] = useState(false)

  function openEditProfile() {
    setProfileFullName(user?.full_name ?? '')
    setProfilePhone(user?.phone ?? '')
    setProfileError(null)
    setEditingProfile(true)
  }

  async function handleSaveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmedName = profileFullName.trim()
    const trimmedPhone = profilePhone.trim()
    if (trimmedName && trimmedName.length < 2) {
      setProfileError('Full name must be at least 2 characters.')
      return
    }
    if (trimmedPhone && trimmedPhone.length < 7) {
      setProfileError('Phone number must be at least 7 characters.')
      return
    }
    setProfileError(null)
    setProfileSaving(true)
    try {
      const updated = await updateProfile({
        full_name: trimmedName || null,
        phone: trimmedPhone || null,
      })
      updateUser?.(updated)
      const fresh = await fetchCurrentUser().catch(() => updated)
      updateUser?.(fresh)
      setEditingProfile(false)
      setToast('Profile updated.')
    } catch (requestError) {
      setProfileError(getApiErrorMessage(requestError))
    } finally {
      setProfileSaving(false)
    }
  }

  useEffect(() => {
    let active = true
    fetchCurrentUser()
      .then((freshUser) => {
        if (active) updateUser?.(freshUser)
      })
      .catch(() => {
        // Keep existing auth context user when /auth/me is unavailable in mocks
      })
    return () => {
      active = false
    }
  }, [updateUser])

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = window.setTimeout(() => setCooldown((c) => Math.max(0, c - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [cooldown])

  async function handleSendVerification() {
    setSecurityError(null)
    setSecurityBusy(true)
    try {
      const res = await sendEmailVerification()
      setOtpSent(true)
      setCooldown(res.cooldown_seconds)
      setToast(res.detail)
    } catch (requestError) {
      setSecurityError(getApiErrorMessage(requestError))
    } finally {
      setSecurityBusy(false)
    }
  }

  async function handleVerifyEmail(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (otpCode.length !== 6) return
    setSecurityError(null)
    setSecurityBusy(true)
    try {
      const updated = await verifyEmailCode(otpCode)
      updateUser?.(updated)
      setOtpSent(false)
      setOtpCode('')
      setToast('Email address verified.')
    } catch (requestError) {
      setSecurityError(getApiErrorMessage(requestError))
    } finally {
      setSecurityBusy(false)
    }
  }

  async function handleEnableTwoFactor() {
    setSecurityError(null)
    setSecurityBusy(true)
    try {
      const updated = await enableTwoFactor()
      updateUser?.(updated)
      setRecoveryCodes(updated.recovery_codes ?? [])
      setToast('Two-step verification enabled.')
    } catch (requestError) {
      setSecurityError(getApiErrorMessage(requestError))
    } finally {
      setSecurityBusy(false)
    }
  }

  async function handleRegenerateRecoveryCodes() {
    setSecurityError(null)
    setSecurityBusy(true)
    try {
      const res = await regenerateRecoveryCodes()
      setRecoveryCodes(res.recovery_codes)
      setToast('Generated 8 new backup recovery codes.')
    } catch (requestError) {
      setSecurityError(getApiErrorMessage(requestError))
    } finally {
      setSecurityBusy(false)
    }
  }

  async function handleDisableTwoFactor(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!disablePassword) return
    setDisableError(null)
    setSecurityBusy(true)
    try {
      const updated = await disableTwoFactor(disablePassword)
      updateUser?.(updated)
      setDisableModalOpen(false)
      setDisablePassword('')
      setRecoveryCodes([])
      setToast('Two-step verification disabled.')
    } catch (requestError) {
      setDisableError(getApiErrorMessage(requestError))
    } finally {
      setSecurityBusy(false)
    }
  }

  const emailVerified = Boolean(user?.email_verified)
  const twoFactorEnabled = Boolean(user?.two_factor_enabled)

  const membershipColumns: Array<DataTableColumn<Restaurant>> = [
    {
      key: 'name',
      header: 'Restaurant',
      render: (item) => (
        <div className="flex items-center gap-2">
          <span className="font-medium text-bm-text">{item.name}</span>
          {item.id === selectedRestaurantId && <StatusBadge tone="info">Active</StatusBadge>}
        </div>
      ),
    },
    {
      key: 'role',
      header: 'Role',
      render: (item) => <StatusBadge tone={roleTone(item.role)}>{item.role}</StatusBadge>,
    },
    {
      key: 'currency',
      header: 'Currency',
      render: (item) => item.currency,
    },
    {
      key: 'timezone',
      header: 'Timezone',
      render: (item) => item.timezone,
    },
    {
      key: 'action',
      header: 'Workspace',
      render: (item) =>
        item.id === selectedRestaurantId ? (
          <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/dashboard">
            Open dashboard
          </Link>
        ) : (
          <SecondaryButton
            className="min-h-8 px-3 py-1 text-xs"
            onClick={() => selectRestaurant(item.id)}
            type="button"
          >
            Switch
          </SecondaryButton>
        ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <SecondaryButton onClick={signOut} type="button">
            Sign out
          </SecondaryButton>
        }
        description="Authenticated account details, security session behavior, and restaurant memberships."
        eyebrow="Administration"
        title="Profile"
      />

      <RoleBanner role={restaurant.role}>
        Account and security actions are available to every signed-in role.
      </RoleBanner>

      {toast && <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />}

      <StaggerContainer className="grid gap-4 md:grid-cols-2">
        <StaggerItem>
          <InteractiveCard className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="flex size-10 items-center justify-center rounded-xl bg-bm-blue-100 text-bm-blue-700">
                  <UserRound aria-hidden="true" size={20} />
                </span>
                <div>
                  <h2 className="text-base font-semibold text-bm-text">Account identity</h2>
                  <p className="text-xs text-bm-muted">Authenticated session details</p>
                </div>
              </div>
              {!editingProfile && (
                <SecondaryButton
                  className="min-h-8 px-3 py-1 text-xs"
                  onClick={openEditProfile}
                  type="button"
                >
                  Edit Profile
                </SecondaryButton>
              )}
            </div>
            {editingProfile ? (
              <form className="mt-5 space-y-3" onSubmit={handleSaveProfile}>
                {profileError && (
                  <div
                    className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
                    role="alert"
                  >
                    {profileError}
                  </div>
                )}
                <FormInput
                  label="Full name"
                  onChange={(e) => setProfileFullName(e.target.value)}
                  placeholder="Your full name"
                  value={profileFullName}
                />
                <FormInput
                  label="Phone number"
                  onChange={(e) => setProfilePhone(e.target.value)}
                  placeholder="+1-555-0100"
                  value={profilePhone}
                />
                <div className="flex justify-end gap-2 pt-1">
                  <SecondaryButton
                    onClick={() => {
                      setEditingProfile(false)
                      setProfileError(null)
                    }}
                    type="button"
                  >
                    Cancel
                  </SecondaryButton>
                  <PrimaryButton disabled={profileSaving} type="submit">
                    {profileSaving ? 'Saving...' : 'Save'}
                  </PrimaryButton>
                </div>
              </form>
            ) : (
              <dl className="mt-5 space-y-3 text-sm">
                <div className="flex items-center justify-between gap-4 border-b border-bm-border pb-2.5">
                  <dt className="text-bm-muted">Full name</dt>
                  <dd className="font-medium text-bm-text">{user?.full_name || 'Not set'}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 border-b border-bm-border pb-2.5">
                  <dt className="text-bm-muted">Phone</dt>
                  <dd className="font-medium text-bm-text">{user?.phone || 'Not set'}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 border-b border-bm-border pb-2.5">
                  <dt className="text-bm-muted">Email</dt>
                  <dd className="font-medium text-bm-text">{user?.email ?? 'Authenticated user'}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 border-b border-bm-border pb-2.5">
                  <dt className="text-bm-muted">Account ID</dt>
                  <dd className="font-mono text-xs text-bm-text">{user?.id ?? 'Unavailable'}</dd>
                </div>
                <div className="flex items-center justify-between gap-4">
                  <dt className="text-bm-muted">Session security</dt>
                  <dd>
                    <StatusBadge tone="info">In-memory bearer session</StatusBadge>
                  </dd>
                </div>
              </dl>
            )}
            <p className="mt-4 text-xs leading-5 text-bm-muted">
              Sessions renew automatically using rotating HttpOnly cookies. Raw tokens are never exposed.
            </p>
          </InteractiveCard>
        </StaggerItem>

        <StaggerItem>
          <InteractiveCard className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
            <div className="flex items-center gap-3">
              <span className="flex size-10 items-center justify-center rounded-xl bg-emerald-50 text-bm-success">
                <ShieldCheck aria-hidden="true" size={20} />
              </span>
              <div>
                <h2 className="text-base font-semibold text-bm-text">Active workspace role</h2>
                <p className="text-xs text-bm-muted">Current restaurant and branch isolation scope</p>
              </div>
            </div>
            <dl className="mt-5 space-y-3 text-sm">
              <div className="flex items-center justify-between gap-4 border-b border-bm-border pb-2.5">
                <dt className="text-bm-muted">Restaurant</dt>
                <dd className="font-medium text-bm-text">{restaurant.name}</dd>
              </div>
              <div className="flex items-center justify-between gap-4 border-b border-bm-border pb-2.5">
                <dt className="text-bm-muted">Assigned role</dt>
                <dd>
                  <StatusBadge tone={roleTone(restaurant.role)}>{restaurant.role}</StatusBadge>
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-bm-muted">Selected branch</dt>
                <dd className="text-bm-text">{selectedBranch?.name ?? 'All active branches'}</dd>
              </div>
            </dl>
          </InteractiveCard>
        </StaggerItem>
      </StaggerContainer>

      <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-bm-text">Account security</h2>
            <p className="text-xs text-bm-muted">
              Verify your email address and manage optional email-based two-step verification.
            </p>
          </div>
        </div>

        {securityError && (
          <div className="mb-4">
            <ErrorState message={securityError} title="Security update failed" />
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-bm-border bg-slate-50/70 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <MailCheck aria-hidden="true" className="text-bm-blue-700" size={18} />
                <h3 className="text-sm font-semibold text-bm-text">Email verification</h3>
              </div>
              <StatusBadge tone={emailVerified ? 'success' : 'warning'}>
                {emailVerified ? 'Verified' : 'Unverified'}
              </StatusBadge>
            </div>
            <p className="mt-2 text-xs leading-5 text-bm-muted">
              {emailVerified
                ? 'Your email address is verified for account recovery and two-step verification.'
                : 'Verify your email address with a 6-digit one-time code to unlock account recovery and two-step verification.'}
            </p>
            {!emailVerified && (
              <div className="mt-4 space-y-3">
                <SecondaryButton
                  disabled={securityBusy || cooldown > 0}
                  onClick={() => void handleSendVerification()}
                  type="button"
                >
                  {cooldown > 0
                    ? `Resend code in ${cooldown}s`
                    : otpSent
                      ? 'Resend verification code'
                      : 'Send verification code'}
                </SecondaryButton>

                {otpSent && (
                  <form className="space-y-3" onSubmit={(e) => void handleVerifyEmail(e)}>
                    <OtpCodeInput
                      disabled={securityBusy}
                      label="Enter 6-digit verification code"
                      onChange={setOtpCode}
                      value={otpCode}
                    />
                    <PrimaryButton disabled={securityBusy || otpCode.length !== 6} type="submit">
                      Verify email
                    </PrimaryButton>
                  </form>
                )}
              </div>
            )}
          </div>

          <div className="rounded-xl border border-bm-border bg-slate-50/70 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck aria-hidden="true" className="text-bm-blue-700" size={18} />
                <h3 className="text-sm font-semibold text-bm-text">Two-step verification</h3>
              </div>
              <StatusBadge tone={twoFactorEnabled ? 'success' : 'neutral'}>
                {twoFactorEnabled ? 'Enabled' : 'Disabled'}
              </StatusBadge>
            </div>
            <p className="mt-2 text-xs leading-5 text-bm-muted">
              Requires a single-use email verification code after your password before issuing a workspace access token.
            </p>
            <div className="mt-4 space-y-3">
              {twoFactorEnabled ? (
                <div className="flex flex-wrap gap-2">
                  <SecondaryButton
                    disabled={securityBusy}
                    onClick={() => void handleRegenerateRecoveryCodes()}
                    type="button"
                  >
                    Regenerate recovery codes
                  </SecondaryButton>
                  <SecondaryButton
                    disabled={securityBusy}
                    onClick={() => {
                      setDisableError(null)
                      setDisablePassword('')
                      setDisableModalOpen(true)
                    }}
                    type="button"
                  >
                    Disable two-step verification
                  </SecondaryButton>
                </div>
              ) : (
                <PrimaryButton
                  disabled={securityBusy || !emailVerified || user?.smtp_configured === false}
                  onClick={() => void handleEnableTwoFactor()}
                  type="button"
                >
                  Enable two-step verification
                </PrimaryButton>
              )}
              {!emailVerified && !twoFactorEnabled && (
                <p className="mt-2 text-[11px] text-bm-muted">
                  Verify your email address first to enable two-step verification.
                </p>
              )}
              {user?.smtp_configured === false && !twoFactorEnabled && (
                <p className="mt-2 text-[11px] text-amber-800">
                  SMTP email delivery is not configured on the server; configure MAIL_SERVER / MAIL_USERNAME / MAIL_PASSWORD before enabling two-step verification.
                </p>
              )}
              {recoveryCodes.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-semibold text-amber-950">
                      Save your backup recovery codes (shown once)
                    </p>
                    <button
                      className="text-[11px] font-semibold text-amber-900 hover:underline"
                      onClick={() => setRecoveryCodes([])}
                      type="button"
                    >
                      Dismiss
                    </button>
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-1.5 font-mono text-[11px] text-amber-950">
                    {recoveryCodes.map((code) => (
                      <span className="rounded bg-white px-2 py-1 text-center shadow-sm" key={code}>
                        {code}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      <Modal
        description="Confirm your account password to disable two-step verification."
        onClose={() => setDisableModalOpen(false)}
        open={disableModalOpen}
        title="Disable two-step verification"
      >
        <form className="space-y-4" onSubmit={(e) => void handleDisableTwoFactor(e)}>
          {disableError && <ErrorState message={disableError} title="Verification failed" />}
          <FormInput
            autoComplete="current-password"
            label="Current password"
            onChange={(event) => setDisablePassword(event.target.value)}
            required
            type="password"
            value={disablePassword}
          />
          <div className="flex justify-end gap-2">
            <SecondaryButton onClick={() => setDisableModalOpen(false)} type="button">
              Cancel
            </SecondaryButton>
            <PrimaryButton disabled={securityBusy || !disablePassword} type="submit">
              {securityBusy ? 'Disabling...' : 'Confirm disable'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-bm-text">Workspace memberships</h2>
            <p className="text-xs text-bm-muted">
              Restaurants and roles authorized for your authenticated account.
            </p>
          </div>
          <StatusBadge tone="neutral">
            {restaurants.length} {restaurants.length === 1 ? 'workspace' : 'workspaces'}
          </StatusBadge>
        </div>
        <DataTable
          columns={membershipColumns}
          emptyDescription="Create or join a restaurant workspace to manage operations."
          emptyTitle="No restaurant memberships"
          getRowKey={(row) => row.id}
          rows={restaurants}
        />
      </section>
    </div>
  )
}

export function UsersPage() {
  const { user } = useAuth()
  const { restaurant, branches } = useWorkspace()
  const isOwner = restaurant.role === 'owner'

  const [members, setMembers] = useState<TeamMembership[]>([])
  const [membersLoading, setMembersLoading] = useState(isOwner)
  const [membersError, setMembersError] = useState<string | null>(null)
  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState<'manager' | 'analyst'>('manager')
  const [inviteBranchId, setInviteBranchId] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [busyUserId, setBusyUserId] = useState<string | null>(null)
  const [toast, setToast] = useState<{ tone: 'success' | 'error'; message: string } | null>(null)

  const loadMembers = useCallback(async () => {
    if (!isOwner) {
      setMembers([])
      setMembersLoading(false)
      return
    }
    setMembersLoading(true)
    setMembersError(null)
    try {
      const items = await getMemberships(restaurant.id)
      setMembers(items)
    } catch (requestError) {
      setMembersError(getApiErrorMessage(requestError))
    } finally {
      setMembersLoading(false)
    }
  }, [isOwner, restaurant.id])

  useEffect(() => {
    if (!isOwner) {
      return
    }
    let active = true
    getMemberships(restaurant.id)
      .then((items) => {
        if (!active) return
        setMembers(items)
        setMembersError(null)
      })
      .catch((requestError) => {
        if (!active) return
        setMembersError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setMembersLoading(false)
      })
    return () => {
      active = false
    }
  }, [isOwner, restaurant.id])

  async function handleAssignMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!isOwner || submitting) return
    const trimmedEmail = inviteEmail.trim().toLowerCase()
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setToast({ tone: 'error', message: 'Enter a valid registered user email address.' })
      return
    }
    setSubmitting(true)
    setToast(null)
    try {
      await assignMembership(restaurant.id, {
        email: trimmedEmail,
        role: inviteRole,
        branch_id: inviteBranchId || null,
      })
      setInviteEmail('')
      setInviteBranchId('')
      setToast({ tone: 'success', message: `Authorized ${trimmedEmail} as ${inviteRole}.` })
      await loadMembers()
    } catch (requestError) {
      setToast({ tone: 'error', message: getApiErrorMessage(requestError) })
    } finally {
      setSubmitting(false)
    }
  }

  async function handleRoleChange(member: TeamMembership, nextRole: 'owner' | 'manager' | 'analyst') {
    if (!isOwner || busyUserId) return
    setBusyUserId(member.user_id)
    setToast(null)
    try {
      await updateMembership(restaurant.id, member.user_id, { role: nextRole })
      setToast({ tone: 'success', message: `Updated ${member.email} to ${nextRole}.` })
      await loadMembers()
    } catch (requestError) {
      setToast({ tone: 'error', message: getApiErrorMessage(requestError) })
    } finally {
      setBusyUserId(null)
    }
  }

  async function handleRemoveMember(member: TeamMembership) {
    if (!isOwner || busyUserId) return
    setBusyUserId(member.user_id)
    setToast(null)
    try {
      await removeMembership(restaurant.id, member.user_id)
      setToast({ tone: 'success', message: `Removed ${member.email} from ${restaurant.name}.` })
      await loadMembers()
    } catch (requestError) {
      setToast({ tone: 'error', message: getApiErrorMessage(requestError) })
    } finally {
      setBusyUserId(null)
    }
  }

  const roleColumns: Array<DataTableColumn<RoleDefinitionRow>> = [
    {
      key: 'role',
      header: 'Role',
      render: (row) => (
        <div className="flex items-center gap-2">
          <StatusBadge tone={roleTone(row.key)}>{row.name}</StatusBadge>
          {row.key === restaurant.role && (
            <span className="text-xs font-medium text-bm-blue-700">(Your role)</span>
          )}
        </div>
      ),
    },
    {
      key: 'scope',
      header: 'Access scope',
      render: (row) => <span className="font-medium text-bm-text">{row.scope}</span>,
    },
    {
      key: 'permissions',
      header: 'Enforced backend capabilities',
      className: 'whitespace-normal max-w-md',
      render: (row) => <span className="text-xs leading-5 text-bm-muted">{row.permissionsNote}</span>,
    },
  ]

  const memberColumns: Array<DataTableColumn<TeamMembership>> = [
    {
      key: 'member',
      header: 'Member',
      render: (row) => (
        <div>
          <p className="font-medium text-bm-text">{row.full_name || row.email}</p>
          <p className="text-xs text-bm-muted">{row.email}</p>
        </div>
      ),
    },
    {
      key: 'branch',
      header: 'Branch scope',
      render: (row) => (
        <span className="text-xs text-bm-muted">{row.branch_name || 'All branches'}</span>
      ),
    },
    {
      key: 'role',
      header: 'Role',
      render: (row) => (
        <select
          aria-label={`Role for ${row.email}`}
          className="rounded-lg border border-bm-border bg-white px-2.5 py-1.5 text-xs font-medium text-bm-text"
          disabled={!isOwner || busyUserId === row.user_id}
          onChange={(event) =>
            void handleRoleChange(row, event.target.value as 'owner' | 'manager' | 'analyst')
          }
          value={row.role}
        >
          <option value="owner">Owner</option>
          <option value="manager">Manager</option>
          <option value="analyst">Analyst</option>
        </select>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <SecondaryButton
          disabled={!isOwner || busyUserId === row.user_id || row.user_id === user?.id}
          onClick={() => void handleRemoveMember(row)}
          type="button"
        >
          Remove
        </SecondaryButton>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        description={`Authenticated membership and enforced backend role definitions for ${restaurant.name}.`}
        eyebrow="Administration"
        title="Users & roles"
      />

      <RoleBanner role={restaurant.role}>
        {isOwner
          ? 'Owner controls are active for team authorization and role changes.'
          : 'Read-only role definitions are shown; only owners can manage memberships.'}
      </RoleBanner>

      {toast && (
        <ToastNotification
          message={toast.message}
          onDismiss={() => setToast(null)}
          tone={toast.tone}
        />
      )}

      <InteractiveCard className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="flex size-10 items-center justify-center rounded-xl bg-bm-blue-100 text-bm-blue-700">
              <UsersRound aria-hidden="true" size={20} />
            </span>
            <div>
              <h2 className="text-base font-semibold text-bm-text">
                {user?.email ?? 'Authenticated user'}
              </h2>
              <p className="text-xs text-bm-muted">Current authorized member in {restaurant.name}</p>
            </div>
          </div>
          <StatusBadge tone={roleTone(restaurant.role)}>{restaurant.role}</StatusBadge>
        </div>
      </InteractiveCard>

      {isOwner && (
        <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card space-y-5">
          <div>
            <h2 className="text-base font-semibold text-bm-text">Team directory & role assignment</h2>
            <p className="text-xs text-bm-muted">
              Authorize registered Manager or Analyst accounts for {restaurant.name}.
            </p>
          </div>

          <form className="grid gap-3 md:grid-cols-4 md:items-end" onSubmit={(e) => void handleAssignMember(e)}>
            <FormInput
              disabled={submitting}
              id="invite-member-email"
              label="Registered user email"
              onChange={(event) => setInviteEmail(event.target.value)}
              placeholder="manager@example.com"
              required
              type="email"
              value={inviteEmail}
            />
            <label className="block space-y-1.5 text-sm">
              <span className="font-medium text-bm-text">Role</span>
              <select
                aria-label="Member role"
                className="w-full rounded-xl border border-bm-border bg-white px-3 py-2.5 text-sm text-bm-text"
                disabled={submitting}
                onChange={(event) => setInviteRole(event.target.value as 'manager' | 'analyst')}
                value={inviteRole}
              >
                <option value="manager">Manager</option>
                <option value="analyst">Analyst</option>
              </select>
            </label>
            <label className="block space-y-1.5 text-sm">
              <span className="font-medium text-bm-text">Branch access</span>
              <select
                aria-label="Member branch access"
                className="w-full rounded-xl border border-bm-border bg-white px-3 py-2.5 text-sm text-bm-text"
                disabled={submitting}
                onChange={(event) => setInviteBranchId(event.target.value)}
                value={inviteBranchId}
              >
                <option value="">All branches</option>
                {branches.map((branch) => (
                  <option key={branch.id} value={branch.id}>
                    {branch.name}
                  </option>
                ))}
              </select>
            </label>
            <PrimaryButton disabled={submitting} type="submit">
              {submitting ? 'Authorizing...' : 'Authorize member'}
            </PrimaryButton>
          </form>

          {membersLoading ? (
            <TableSkeleton rows={3} />
          ) : membersError ? (
            <ErrorState message={membersError} onRetry={() => void loadMembers()} />
          ) : members.length === 0 ? (
            <EmptyState
              description="No additional members have been assigned yet."
              icon={UsersRound}
              title="Only you in this workspace"
            />
          ) : (
            <DataTable
              columns={memberColumns}
              getRowKey={(row) => row.user_id}
              rows={members}
            />
          )}
        </section>
      )}

      <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
        <div className="mb-4">
          <h2 className="text-base font-semibold text-bm-text">Backend role definitions</h2>
          <p className="text-xs text-bm-muted">
            Permission checks enforced by FastAPI across restaurant and branch endpoints.
          </p>
        </div>
        <DataTable
          columns={roleColumns}
          getRowKey={(row) => row.key}
          rows={BACKEND_ROLE_DEFINITIONS}
        />
      </section>
    </div>
  )
}

export function NotificationsPage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset, setDateRangePreset } =
    useWorkspace()
  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const preset = setDateRangePreset ? dateRangePreset : localPreset
  const setPreset = setDateRangePreset ?? setLocalPreset
  const { current } = useMemo(() => dashboardDateRanges(preset), [preset])

  const canViewStockAlerts = restaurant.role === 'owner' || restaurant.role === 'manager'
  const [severityFilter, setSeverityFilter] = useState<string>('all')
  const [radar, setRadar] = useState<IntelligenceRadar | null>(null)
  const [stockAlerts, setStockAlerts] = useState<InventoryAlertRecord[]>([])
  const [selectedStockAlert, setSelectedStockAlert] = useState<InventoryAlertRecord | null>(null)
  const [markingAlertId, setMarkingAlertId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const activeBranchParam = selectedBranchId || undefined
  const selectedBranchName =
    branches.find((b) => b.id === selectedBranchId)?.name ?? 'All active branches'

  useEffect(() => {
    let active = true
    Promise.all([
      getIntelligenceRadar(restaurant.id, current.startDate, current.endDate, activeBranchParam),
      canViewStockAlerts
        ? getInventoryAlerts(restaurant.id, { branch_id: activeBranchParam }).catch(() => null)
        : Promise.resolve(null),
    ])
      .then(([data, alertsRes]) => {
        if (active) {
          setRadar(data)
          setStockAlerts(alertsRes?.items ?? [])
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setRadar(null)
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, current.startDate, current.endDate, activeBranchParam, reloadToken, canViewStockAlerts])

  async function handleMarkStockAlertRead(alert: InventoryAlertRecord) {
    if (!canViewStockAlerts || markingAlertId || alert.is_read) return
    setMarkingAlertId(alert.id)
    try {
      const updated = await markInventoryAlertRead(restaurant.id, alert.id)
      setStockAlerts((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
      if (selectedStockAlert?.id === updated.id) {
        setSelectedStockAlert(updated)
      }
    } finally {
      setMarkingAlertId(null)
    }
  }

  function alertLevelLabel(level: InventoryAlertRecord['alert_level']) {
    if (level === 'OUT_OF_STOCK') return 'OUT OF STOCK'
    if (level === 'CRITICAL_STOCK') return 'CRITICAL STOCK'
    return 'LOW STOCK WARNING'
  }

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((t) => t + 1)
  }

  const filteredSignals = useMemo(() => {
    if (!radar) return []
    if (severityFilter === 'all') return radar.signals
    return radar.signals.filter((sig) => sig.severity === severityFilter)
  }, [radar, severityFilter])

  const signalColumns: Array<DataTableColumn<IntelligenceSignal>> = [
    {
      key: 'severity',
      header: 'Severity',
      render: (sig) => <StatusBadge tone={severityTone(sig.severity)}>{sig.severity}</StatusBadge>,
    },
    {
      key: 'title',
      header: 'Operational alert',
      className: 'whitespace-normal max-w-md',
      render: (sig) => (
        <div>
          <p className="font-medium text-bm-text">{sig.title}</p>
          <p className="mt-0.5 text-xs text-bm-muted">{sig.summary}</p>
        </div>
      ),
    },
    {
      key: 'metric',
      header: 'Verified evidence',
      render: (sig) => (
        <div>
          <p className="text-xs text-bm-muted">{sig.metric_label}</p>
          <p className="font-semibold text-bm-text">{sig.metric_value}</p>
        </div>
      ),
    },
    {
      key: 'action',
      header: 'Inspect',
      render: (sig) => (
        <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to={sig.action_route}>
          Open module
        </Link>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <SecondaryButton onClick={handleRetry} type="button">
            <RefreshCw aria-hidden="true" size={16} />
            Refresh alerts
          </SecondaryButton>
        }
        description={`Live operational alerts from Intelligence Radar for ${restaurant.name} (${selectedBranchName}, ${current.startDate} through ${current.endDate}).`}
        eyebrow="Administration"
        title="Notifications"
      />

      <RoleBanner role={restaurant.role}>
        {canViewStockAlerts
          ? 'Operational alert and read-status actions are available.'
          : 'Analysts can inspect intelligence signals; stock-alert mutation actions are owner/manager only.'}
      </RoleBanner>

      <p className="rounded-xl border border-bm-border bg-slate-50 px-4 py-2.5 text-xs text-bm-muted">
        No notification inbox configured on the backend — showing real operational signals generated from your verified sales, inventory, waste, and procurement records.
      </p>

      {canViewStockAlerts && stockAlerts.length > 0 && (
        <section
          aria-label="Low-stock inventory alerts"
          className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-bm-text">Low-stock inventory alerts</h2>
              <p className="text-xs text-bm-muted">
                Automatic threshold alerts (5 units or less) for {restaurant.name}.
              </p>
            </div>
            <StatusBadge tone="warning">
              {stockAlerts.filter((a) => a.status === 'open').length} open
            </StatusBadge>
          </div>

          <div className="divide-y divide-slate-100">
            {stockAlerts.map((alert) => (
              <div
                className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
                key={alert.id}
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge tone={alert.severity === 'critical' ? 'critical' : 'warning'}>
                      {alertLevelLabel(alert.alert_level)}
                    </StatusBadge>
                    <StatusBadge tone={alert.status === 'open' ? 'info' : 'success'}>
                      {alert.status === 'open' ? 'Open' : 'Resolved'}
                    </StatusBadge>
                    {!alert.is_read && alert.status === 'open' && (
                      <StatusBadge tone="critical">Unread</StatusBadge>
                    )}
                    <span className="font-semibold text-bm-text">{alert.ingredient_name}</span>
                  </div>
                  <p className="text-xs text-bm-muted">
                    {restaurant.name} · {alert.branch_name ?? 'Branch'} · Available:{' '}
                    <span className="font-semibold text-bm-text">
                      {alert.current_quantity} {alert.unit}
                    </span>{' '}
                    · Triggered {new Date(alert.triggered_at).toLocaleString()}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <SecondaryButton
                    onClick={() => setSelectedStockAlert(alert)}
                    type="button"
                  >
                    View Details
                  </SecondaryButton>
                  {!alert.is_read && (
                    <SecondaryButton
                      disabled={markingAlertId === alert.id}
                      onClick={() => void handleMarkStockAlertRead(alert)}
                      type="button"
                    >
                      {markingAlertId === alert.id ? 'Marking...' : 'Mark as read'}
                    </SecondaryButton>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <Modal
        description="Inventory threshold alert details"
        onClose={() => setSelectedStockAlert(null)}
        open={selectedStockAlert !== null}
        title={selectedStockAlert ? `${selectedStockAlert.ingredient_name} — ${alertLevelLabel(selectedStockAlert.alert_level)}` : 'Alert details'}
      >
        {selectedStockAlert && (
          <div className="space-y-3 text-sm">
            <div className="grid grid-cols-2 gap-3 rounded-xl border border-bm-border bg-slate-50 p-4">
              <div>
                <p className="text-xs text-bm-muted">Restaurant</p>
                <p className="font-semibold text-bm-text">{restaurant.name}</p>
              </div>
              <div>
                <p className="text-xs text-bm-muted">Branch</p>
                <p className="font-semibold text-bm-text">{selectedStockAlert.branch_name ?? '—'}</p>
              </div>
              <div>
                <p className="text-xs text-bm-muted">Current quantity</p>
                <p className="font-semibold text-bm-text">
                  {selectedStockAlert.current_quantity} {selectedStockAlert.unit}
                </p>
              </div>
              <div>
                <p className="text-xs text-bm-muted">Severity / Status</p>
                <p className="font-semibold text-bm-text">
                  {alertLevelLabel(selectedStockAlert.alert_level)} ({selectedStockAlert.status})
                </p>
              </div>
              <div className="col-span-2">
                <p className="text-xs text-bm-muted">Triggered at</p>
                <p className="font-medium text-bm-text">
                  {new Date(selectedStockAlert.triggered_at).toLocaleString()}
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              {!selectedStockAlert.is_read && (
                <PrimaryButton
                  disabled={markingAlertId === selectedStockAlert.id}
                  onClick={() => void handleMarkStockAlertRead(selectedStockAlert)}
                  type="button"
                >
                  Mark as read
                </PrimaryButton>
              )}
              <SecondaryButton onClick={() => setSelectedStockAlert(null)} type="button">
                Close
              </SecondaryButton>
            </div>
          </div>
        )}
      </Modal>

      {loading && !radar ? (
        <div aria-label="Loading operational alerts..." className="space-y-6" role="status">
          <span className="sr-only">Loading operational alerts...</span>
          <div className="grid gap-4 sm:grid-cols-3">
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
          </div>
          <TableSkeleton columns={4} rows={4} />
        </div>
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={handleRetry}
          title="Could not load operational alerts"
        />
      ) : radar ? (
        <>
          <StaggerContainer className="grid gap-4 sm:grid-cols-3">
            <StaggerItem>
              <StatCard
                icon={<AlertTriangle aria-hidden="true" size={18} />}
                label="Critical alerts"
                tone={radar.critical_count > 0 ? 'warning' : 'success'}
                value={radar.critical_count.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<Info aria-hidden="true" size={18} />}
                label="Warnings"
                value={radar.warning_count.toLocaleString()}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                icon={<CheckCircle2 aria-hidden="true" size={18} />}
                label="Informational signals"
                tone="success"
                value={radar.info_count.toLocaleString()}
              />
            </StaggerItem>
          </StaggerContainer>

          <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
            <div className="mb-4 flex flex-wrap items-end gap-3">
              <DateRangeSelector onChange={setPreset} value={preset} />
              <FilterDropdown
                label="Severity"
                onChange={setSeverityFilter}
                options={[
                  { value: 'all', label: 'All severities' },
                  { value: 'critical', label: 'Critical' },
                  { value: 'warning', label: 'Warning' },
                  { value: 'info', label: 'Informational' },
                ]}
                value={severityFilter}
              />
            </div>

            {radar.signals.length === 0 ? (
              <EmptyState
                action={
                  <Link
                    className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-bm-blue-800"
                    to="/ai-insights"
                  >
                    <BrainCircuit aria-hidden="true" size={16} />
                    Open Intelligence Radar
                  </Link>
                }
                description="No operational alerts were triggered for this restaurant, branch, and date window."
                icon={Bell}
                title="No operational alerts"
              />
            ) : filteredSignals.length === 0 ? (
              <EmptyState
                action={
                  <SecondaryButton onClick={() => setSeverityFilter('all')} type="button">
                    Show all severities
                  </SecondaryButton>
                }
                description="No operational alerts match the selected severity filter."
                icon={Bell}
                title="No matching alerts"
              />
            ) : (
              <DataTable
                columns={signalColumns}
                getRowKey={(sig) => sig.id}
                rows={filteredSignals}
              />
            )}
          </section>
        </>
      ) : null}
    </div>
  )
}

function RestaurantConfigForm({
  restaurant,
  dateRangePreset,
  refreshRestaurants,
  onSaved,
}: {
  restaurant: Restaurant
  dateRangePreset: DateRangePreset
  refreshRestaurants: () => Promise<void>
  onSaved: (message: string) => void
}) {
  const isOwner = restaurant.role === 'owner'
  const [nameInput, setNameInput] = useState(restaurant.name)
  const [timezoneInput, setTimezoneInput] = useState(restaurant.timezone)
  const [currencyInput, setCurrencyInput] = useState(restaurant.currency)
  const [fieldErrors, setFieldErrors] = useState<RestaurantFieldErrors>({})
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSaveSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!isOwner || saving) return
    setSaveError(null)
    const errors = validateRestaurantFields({
      name: nameInput,
      timezone: timezoneInput,
      currency: currencyInput,
    })
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      return
    }
    setFieldErrors({})
    setSaving(true)
    try {
      await updateRestaurant(restaurant.id, {
        name: nameInput.trim(),
        timezone: timezoneInput.trim(),
        currency: currencyInput.trim().toUpperCase(),
      })
      await refreshRestaurants()
      onSaved('Restaurant settings saved.')
    } catch (requestError) {
      setSaveError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <InteractiveCard className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="flex size-10 items-center justify-center rounded-xl bg-bm-blue-100 text-bm-blue-700">
            <Settings2 aria-hidden="true" size={20} />
          </span>
          <div>
            <h2 className="text-base font-semibold text-bm-text">Restaurant configuration</h2>
            <p className="text-xs text-bm-muted">
              Default reporting window: <span className="font-semibold">{dateRangePreset}</span>
            </p>
          </div>
        </div>
        <StatusBadge tone={roleTone(restaurant.role)}>{restaurant.role}</StatusBadge>
      </div>

      {!isOwner && (
        <p className="mt-4 rounded-xl border border-bm-border bg-slate-50 px-3.5 py-2.5 text-xs text-bm-muted">
          Read-only view: only restaurant owners can modify restaurant configuration.
        </p>
      )}

      <form className="mt-5 space-y-4" onSubmit={(e) => void handleSaveSettings(e)}>
        {saveError && (
          <ErrorState message={saveError} title="Could not update restaurant settings" />
        )}
        <FormInput
          disabled={!isOwner}
          error={fieldErrors.name}
          label="Restaurant name"
          onChange={(event) => {
            setNameInput(event.target.value)
            setFieldErrors((prev) => ({ ...prev, name: undefined }))
          }}
          value={nameInput}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <FormInput
              disabled={!isOwner}
              error={fieldErrors.timezone}
              label="IANA timezone"
              list="bizmind-settings-timezones"
              onChange={(event) => {
                setTimezoneInput(event.target.value)
                setFieldErrors((prev) => ({ ...prev, timezone: undefined }))
              }}
              value={timezoneInput}
            />
            <datalist id="bizmind-settings-timezones">
              {COMMON_TIMEZONES.map((tz) => (
                <option key={tz} value={tz} />
              ))}
            </datalist>
          </div>
          <FormInput
            disabled={!isOwner}
            error={fieldErrors.currency}
            label="Currency (ISO 4217)"
            maxLength={3}
            onChange={(event) => {
              setCurrencyInput(event.target.value.toUpperCase())
              setFieldErrors((prev) => ({ ...prev, currency: undefined }))
            }}
            value={currencyInput}
          />
        </div>
        {isOwner && (
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <PrimaryButton disabled={saving} type="submit">
              {saving ? 'Saving settings...' : 'Save restaurant settings'}
            </PrimaryButton>
            <Link
              className="text-xs font-semibold text-bm-blue-700 hover:underline"
              to={`/restaurants/${restaurant.id}`}
            >
              View restaurant details
            </Link>
          </div>
        )}
      </form>
    </InteractiveCard>
  )
}

export function SettingsPage() {
  const { restaurant, branches, dateRangePreset, refreshRestaurants } = useWorkspace()

  const [readiness, setReadiness] = useState<HealthStatusResponse | null>(null)
  const [readinessLoading, setReadinessLoading] = useState(true)
  const [readinessError, setReadinessError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  const checkReadiness = useCallback(async () => {
    setReadinessLoading(true)
    setReadinessError(null)
    try {
      setReadiness(await getSystemReadiness())
    } catch (requestError) {
      setReadiness(null)
      setReadinessError(getApiErrorMessage(requestError))
    } finally {
      setReadinessLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    getSystemReadiness()
      .then((res) => {
        if (active) {
          setReadiness(res)
          setReadinessError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setReadiness(null)
          setReadinessError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setReadinessLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const branchColumns: Array<DataTableColumn<Branch>> = [
    {
      key: 'name',
      header: 'Branch',
      render: (branch) => (
        <Link
          className="font-medium text-bm-text transition hover:text-bm-blue-700"
          to={`/branches/${branch.id}`}
        >
          {branch.name}
        </Link>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (branch) => (
        <StatusBadge tone={branch.is_active ? 'success' : 'neutral'}>
          {branch.is_active ? 'Active' : 'Inactive'}
        </StatusBadge>
      ),
    },
    {
      key: 'timezone',
      header: 'Timezone',
      render: (branch) => branch.timezone ?? restaurant.timezone,
    },
    {
      key: 'phone',
      header: 'Phone',
      render: (branch) => branch.phone ?? '—',
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <SecondaryButton onClick={() => void checkReadiness()} type="button">
            <RefreshCw aria-hidden="true" size={16} />
            Check readiness
          </SecondaryButton>
        }
        description="Restaurant configuration, branch directory, and live backend readiness."
        eyebrow="Administration"
        title="Settings"
      />

      <RoleBanner role={restaurant.role}>
        {restaurant.role === 'owner'
          ? 'Owner configuration controls are active.'
          : 'Configuration is read-only; branch and readiness information remains inspectable.'}
      </RoleBanner>

      {toast && <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />}

      <StaggerContainer className="grid gap-4 lg:grid-cols-2">
        <StaggerItem>
          <RestaurantConfigForm
            dateRangePreset={dateRangePreset}
            key={restaurant.id}
            onSaved={setToast}
            refreshRestaurants={refreshRestaurants}
            restaurant={restaurant}
          />
        </StaggerItem>

        <StaggerItem>
          {readinessLoading ? (
            <div aria-label="Checking system readiness..." role="status">
              <span className="sr-only">Checking system readiness...</span>
              <KpiCardSkeleton />
            </div>
          ) : readinessError ? (
            <ErrorState
              message={readinessError}
              onRetry={() => void checkReadiness()}
              title="Backend readiness check failed"
            />
          ) : (
            <InteractiveCard className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span className="flex size-10 items-center justify-center rounded-xl bg-emerald-50 text-bm-success">
                    <CheckCircle2 aria-hidden="true" size={20} />
                  </span>
                  <div>
                    <h2 className="text-base font-semibold text-bm-text">System readiness</h2>
                    <p className="text-xs text-bm-muted">Live status from /api/v1/ready</p>
                  </div>
                </div>
                <StatusBadge tone={readiness?.status === 'ready' ? 'success' : 'warning'}>
                  {readiness?.status ?? 'Unknown'}
                </StatusBadge>
              </div>
              <p className="mt-4 text-sm leading-6 text-bm-muted">
                PostgreSQL connectivity and core API readiness checks are active and responding. Secrets and provider credentials are never exposed in the client workspace.
              </p>
            </InteractiveCard>
          )}
        </StaggerItem>
      </StaggerContainer>

      <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="flex size-10 items-center justify-center rounded-xl bg-bm-blue-100 text-bm-blue-700">
              <ShieldCheck aria-hidden="true" size={20} />
            </span>
            <div>
              <h2 className="text-base font-semibold text-bm-text">Security &amp; Two-Step Verification</h2>
              <p className="text-xs text-bm-muted">
                Manage email verification, two-step login OTPs, and backup recovery codes in your account profile.
              </p>
            </div>
          </div>
          <Link
            className="inline-flex items-center gap-1.5 rounded-xl border border-bm-border bg-slate-50 px-3.5 py-2 text-xs font-semibold text-bm-blue-700 transition hover:bg-bm-blue-50"
            to="/profile"
          >
            Manage Two-Step Verification
          </Link>
        </div>
      </section>

      <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <GitBranch aria-hidden="true" className="text-bm-blue-700" size={18} />
            <div>
              <h2 className="text-base font-semibold text-bm-text">Branch configuration</h2>
              <p className="text-xs text-bm-muted">
                Active and inactive branches configured for {restaurant.name}.
              </p>
            </div>
          </div>
          <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/branches">
            Manage branches
          </Link>
        </div>
        <DataTable
          columns={branchColumns}
          emptyDescription="Create a branch under Branches to enable branch-scoped analytics, inventory, and orders."
          emptyTitle="No branches configured"
          getRowKey={(b) => b.id}
          rows={branches}
        />
      </section>
    </div>
  )
}
