import axios from 'axios'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  BrainCircuit,
  CalendarRange,
  ChartNoAxesCombined,
  CheckCircle2,
  CookingPot,
  Eye,
  EyeOff,
  LoaderCircle,
  MailCheck,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  WifiOff,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { FormInput, PrimaryButton, SecondaryButton } from '../../components/ui'
import { getApiErrorMessage } from '../../api/client'
import {
  authenticate,
  confirmPasswordReset,
  requestPasswordReset,
  resendTwoFactorCode,
  verifyPasswordResetCode,
  verifyTwoFactorCode,
} from './authApi'
import { useAuth } from './useAuth'
import { validateAuthFields, type AuthField, type AuthMode } from './authValidation'
import { OtpCodeInput } from './OtpCodeInput'

type AuthScreen =
  | 'login'
  | 'register'
  | 'two_factor'
  | 'recovery_find'
  | 'recovery_check'
  | 'recovery_verify'
  | 'recovery_reset'
  | 'recovery_done'

type ApiErrorState = {
  kind: 'credentials' | 'connection' | 'server'
  message: string
} | null

function AuthArtwork() {
  return (
    <div
      aria-hidden="true"
      className="relative mx-auto mt-10 w-full max-w-lg overflow-hidden rounded-3xl border border-white/10 bg-white/[0.04] p-5 shadow-2xl shadow-black/10 backdrop-blur-sm sm:p-7"
    >
      <div className="absolute -right-16 -top-20 size-56 rounded-full bg-bm-blue-600/25 blur-3xl" />
      <div className="absolute -bottom-24 -left-20 size-60 rounded-full bg-cyan-400/10 blur-3xl" />
      <div className="relative">
        <div className="flex items-center justify-between border-b border-white/10 pb-4">
          <div className="flex items-center gap-2.5">
            <span className="flex size-9 items-center justify-center rounded-lg bg-bm-blue-600/25 text-blue-200">
              <BrainCircuit size={19} strokeWidth={1.8} />
            </span>
            <div>
              <p className="text-sm font-semibold text-white">Restaurant intelligence</p>
              <p className="mt-0.5 text-[11px] text-slate-400">One clear view of your operations</p>
            </div>
          </div>
          <Sparkles className="text-blue-200" size={18} />
        </div>

        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="auth-highlight-card rounded-xl border border-white/10 bg-slate-950/25 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex size-8 items-center justify-center rounded-lg bg-blue-400/10 text-blue-200">
                <ChartNoAxesCombined size={17} />
              </span>
              <span className="h-1.5 w-12 rounded-full bg-white/10">
                <span className="block h-full w-2/3 rounded-full bg-blue-300/70" />
              </span>
            </div>
            <p className="mt-3.5 text-xs font-medium text-slate-200">Multi-Branch Inventory</p>
            <p className="mt-1 text-[11px] text-slate-400">Stock balances, transfers, and alerts</p>
          </div>

          <div className="auth-highlight-card rounded-xl border border-white/10 bg-slate-950/25 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex size-8 items-center justify-center rounded-lg bg-emerald-400/10 text-emerald-200">
                <CookingPot size={17} />
              </span>
              <span className="flex gap-1">
                <i className="size-1.5 rounded-full bg-emerald-200/70" />
                <i className="size-1.5 rounded-full bg-emerald-200/40" />
                <i className="size-1.5 rounded-full bg-emerald-200/20" />
              </span>
            </div>
            <p className="mt-3.5 text-xs font-medium text-slate-200">Menu Engineering</p>
            <p className="mt-1 text-[11px] text-slate-400">Recipe costing and margin quadrants</p>
          </div>

          <div className="auth-highlight-card rounded-xl border border-white/10 bg-slate-950/25 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex size-8 items-center justify-center rounded-lg bg-amber-400/10 text-amber-200">
                <CalendarRange size={17} />
              </span>
              <span className="h-1.5 w-10 rounded-full bg-white/10">
                <span className="block h-full w-3/4 rounded-full bg-amber-300/70" />
              </span>
            </div>
            <p className="mt-3.5 text-xs font-medium text-slate-200">Demand Forecasting</p>
            <p className="mt-1 text-[11px] text-slate-400">Day-of-week prep &amp; reorder planning</p>
          </div>

          <div className="auth-highlight-card rounded-xl border border-white/10 bg-slate-950/25 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex size-8 items-center justify-center rounded-lg bg-cyan-400/10 text-cyan-200">
                <Sparkles size={17} />
              </span>
              <span className="flex gap-1">
                <i className="size-1.5 rounded-full bg-cyan-200/70" />
                <i className="size-1.5 rounded-full bg-cyan-200/40" />
              </span>
            </div>
            <p className="mt-3.5 text-xs font-medium text-slate-200">AI Copilot</p>
            <p className="mt-1 text-[11px] text-slate-400">Database-grounded Q&amp;A and evidence</p>
          </div>
        </div>
      </div>
    </div>
  )
}

function PasswordStrengthMeter({ password }: { password: string }) {
  const isStrong = password.length >= 16 && /[A-Z]/.test(password) && /\d/.test(password)
  const isGood = password.length >= 12
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs text-bm-muted">
        <span>Password strength</span>
        <span className="font-medium text-bm-text">
          {isStrong ? 'Strong' : isGood ? 'Good' : 'Too short'}
        </span>
      </div>
      <div
        aria-label="Password strength"
        aria-valuemax={3}
        aria-valuemin={0}
        aria-valuenow={isStrong ? 3 : isGood ? 2 : 1}
        className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200"
        role="progressbar"
      >
        <div
          className={`h-full transition-all duration-200 ${
            isStrong ? 'w-full bg-bm-success' : isGood ? 'w-2/3 bg-bm-blue-600' : 'w-1/3 bg-bm-warning'
          }`}
        />
      </div>
    </div>
  )
}

function ApiErrorBanner({ apiError }: { apiError: ApiErrorState }) {
  if (!apiError) return null
  return (
    <div
      className={`flex items-start gap-2.5 rounded-lg border px-4 py-3 text-sm ${
        apiError.kind === 'connection'
          ? 'border-amber-200 bg-amber-50 text-amber-900'
          : 'border-red-200 bg-red-50 text-red-800'
      }`}
    >
      {apiError.kind === 'connection' ? (
        <WifiOff aria-hidden="true" className="mt-0.5 shrink-0 text-amber-700" size={17} />
      ) : apiError.kind === 'credentials' ? (
        <ShieldAlert aria-hidden="true" className="mt-0.5 shrink-0 text-bm-critical" size={17} />
      ) : (
        <AlertCircle aria-hidden="true" className="mt-0.5 shrink-0 text-bm-critical" size={17} />
      )}
      <div>
        <p className="font-semibold">
          {apiError.kind === 'connection'
            ? 'Connection error'
            : apiError.kind === 'credentials'
              ? 'Invalid credentials'
              : 'Authentication error'}
        </p>
        <p className="mt-0.5" role="alert">
          {apiError.message}
        </p>
      </div>
    </div>
  )
}

function classifyAxiosError(requestError: unknown): ApiErrorState {
  const message = getApiErrorMessage(requestError)
  if (axios.isAxiosError(requestError) && !requestError.response) {
    return { kind: 'connection', message }
  }
  if (axios.isAxiosError(requestError) && requestError.response?.status === 401) {
    return { kind: 'credentials', message }
  }
  return { kind: 'server', message }
}

function AuthPage() {
  const { acceptToken } = useAuth()
  const authShellRef = useRef<HTMLElement>(null)
  const [screen, setScreen] = useState<AuthScreen>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [visiblePassword, setVisiblePassword] = useState(false)
  const [visibleConfirmation, setVisibleConfirmation] = useState(false)

  const [challengeToken, setChallengeToken] = useState('')
  const [twoFactorDeliveryChannel, setTwoFactorDeliveryChannel] = useState<
    'email' | 'recovery_code_only'
  >('email')
  const [otpCode, setOtpCode] = useState('')
  const [useRecoveryCode, setUseRecoveryCode] = useState(false)
  const [recoveryCodeInput, setRecoveryCodeInput] = useState('')
  const [resetToken, setResetToken] = useState('')
  const [recoveryNotice, setRecoveryNotice] = useState('')
  const [cooldown, setCooldown] = useState(0)

  const [validationError, setValidationError] = useState<{
    field: AuthField
    message: string
  } | null>(null)
  const [apiError, setApiError] = useState<ApiErrorState>(null)
  const [submitting, setSubmitting] = useState(false)

  const isRegister = screen === 'register'

  useEffect(() => {
    const shell = authShellRef.current
    if (!shell) return

    let frameId = 0
    const readyFrame = window.requestAnimationFrame
      ? window.requestAnimationFrame(() => shell.classList.add('auth-shell-ready'))
      : 0

    const handlePointerMove = (event: PointerEvent) => {
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
      const rect = shell.getBoundingClientRect()
      const x = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
      const y = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height))
      if (frameId) window.cancelAnimationFrame(frameId)
      frameId = window.requestAnimationFrame(() => {
        shell.style.setProperty('--auth-pointer-x', `${x * 100}%`)
        shell.style.setProperty('--auth-pointer-y', `${y * 100}%`)
      })
    }

    shell.addEventListener('pointermove', handlePointerMove)
    return () => {
      shell.removeEventListener('pointermove', handlePointerMove)
      if (readyFrame) window.cancelAnimationFrame(readyFrame)
      if (frameId) window.cancelAnimationFrame(frameId)
    }
  }, [])

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = window.setTimeout(() => setCooldown((c) => Math.max(0, c - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [cooldown])

  function clearErrors() {
    setValidationError(null)
    setApiError(null)
  }

  function switchAuthMode(nextMode: AuthMode) {
    setScreen(nextMode)
    setPassword('')
    setConfirmPassword('')
    setOtpCode('')
    setUseRecoveryCode(false)
    setRecoveryCodeInput('')
    setChallengeToken('')
    setResetToken('')
    setVisiblePassword(false)
    setVisibleConfirmation(false)
    clearErrors()
  }

  function fieldError(field: AuthField) {
    return validationError?.field === field ? validationError.message : undefined
  }

  async function handleLoginOrRegister(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    clearErrors()

    const mode: AuthMode = isRegister ? 'register' : 'login'
    const invalidField = validateAuthFields(mode, email, password, confirmPassword)
    if (invalidField) {
      setValidationError(invalidField)
      return
    }

    setSubmitting(true)
    try {
      const response = await authenticate(email.trim(), password, isRegister)
      if ('requires_two_factor' in response) {
        setChallengeToken(response.challenge_token)
        setOtpCode('')
        const recoveryOnly = response.delivery_channel === 'recovery_code_only'
        setTwoFactorDeliveryChannel(recoveryOnly ? 'recovery_code_only' : 'email')
        setUseRecoveryCode(recoveryOnly)
        setRecoveryCodeInput('')
        setCooldown(60)
        setScreen('two_factor')
        return
      }
      acceptToken(response)
    } catch (requestError) {
      setApiError(classifyAxiosError(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleResendTwoFactor() {
    if (!challengeToken || submitting || cooldown > 0) return
    clearErrors()
    setSubmitting(true)
    try {
      const response = await resendTwoFactorCode(challengeToken)
      if ('requires_two_factor' in response) {
        setChallengeToken(response.challenge_token)
        const recoveryOnly = response.delivery_channel === 'recovery_code_only'
        setTwoFactorDeliveryChannel(recoveryOnly ? 'recovery_code_only' : 'email')
        setOtpCode('')
        setCooldown(60)
      }
    } catch (requestError) {
      setApiError(classifyAxiosError(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleVerifyTwoFactor(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    clearErrors()
    const submittedCode = useRecoveryCode ? recoveryCodeInput.trim() : otpCode
    if (!useRecoveryCode && submittedCode.length !== 6) {
      setApiError({ kind: 'server', message: 'Enter the 6-digit verification code.' })
      return
    }
    if (useRecoveryCode && submittedCode.replace(/[^A-Za-z0-9]/g, '').length < 8) {
      setApiError({ kind: 'server', message: 'Enter your 8-character backup recovery code.' })
      return
    }
    setSubmitting(true)
    try {
      const tokenResponse = await verifyTwoFactorCode(challengeToken, submittedCode)
      acceptToken(tokenResponse)
    } catch (requestError) {
      setApiError(classifyAxiosError(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleStartRecovery(event?: FormEvent<HTMLFormElement>) {
    if (event) event.preventDefault()
    clearErrors()
    if (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setValidationError({ field: 'email', message: 'Enter a valid email address.' })
      return
    }
    setSubmitting(true)
    try {
      const res = await requestPasswordReset(email.trim())
      setRecoveryNotice(res.detail)
      setCooldown(60)
      setOtpCode('')
      setScreen('recovery_check')
    } catch (requestError) {
      setApiError(classifyAxiosError(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleVerifyRecoveryOtp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    clearErrors()
    if (otpCode.length !== 6) {
      setApiError({ kind: 'server', message: 'Enter the 6-digit verification code.' })
      return
    }
    setSubmitting(true)
    try {
      const res = await verifyPasswordResetCode(email.trim(), otpCode)
      setResetToken(res.reset_token)
      setPassword('')
      setConfirmPassword('')
      setScreen('recovery_reset')
    } catch (requestError) {
      setApiError(classifyAxiosError(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleCompleteReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    clearErrors()
    const invalidField = validateAuthFields('register', email, password, confirmPassword)
    if (invalidField) {
      setValidationError(invalidField)
      return
    }
    setSubmitting(true)
    try {
      await confirmPasswordReset(email.trim(), resetToken, password)
      setPassword('')
      setConfirmPassword('')
      setResetToken('')
      setOtpCode('')
      setScreen('recovery_done')
    } catch (requestError) {
      setApiError(classifyAxiosError(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main
      className="auth-shell min-h-screen bg-bm-canvas lg:grid lg:grid-cols-[minmax(0,1.05fr)_minmax(28rem,0.95fr)]"
      ref={authShellRef}
    >
      <section className="auth-highlight-panel relative overflow-hidden px-6 py-7 text-white sm:px-10 sm:py-9 lg:flex lg:min-h-screen lg:flex-col lg:justify-between lg:px-14 lg:py-10 xl:px-20">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_18%_8%,rgba(47,111,202,0.24),transparent_44%)]" />
        <Link
          aria-label="BizMind home"
          className="relative inline-flex w-fit items-center gap-3 rounded-lg focus-visible:outline-white"
          to="/"
        >
          <span className="flex size-10 items-center justify-center rounded-xl bg-bm-blue-600 text-white shadow-lg shadow-blue-950/30">
            <BrainCircuit aria-hidden="true" size={23} strokeWidth={1.8} />
          </span>
          <span>
            <span className="block text-lg font-semibold tracking-tight">BizMind</span>
            <span className="block text-[10px] font-medium tracking-[0.14em] text-slate-400">
              RESTAURANT INTELLIGENCE
            </span>
          </span>
        </Link>

        <div className="relative mx-auto w-full max-w-xl py-9 lg:py-12">
          <p className="mb-4 text-xs font-semibold uppercase tracking-[0.22em] text-blue-200">
            Clarity for every service
          </p>
          <h1 className="max-w-xl text-3xl font-semibold leading-tight tracking-tight sm:text-4xl xl:text-5xl">
            Make your next business decision with confidence.
          </h1>
          <p className="mt-5 max-w-lg text-sm leading-6 text-slate-300 sm:text-base sm:leading-7">
            Connect restaurant operations and business intelligence in one focused workspace.
          </p>
          <AuthArtwork />
        </div>

        <p className="relative hidden text-xs text-slate-400 lg:block">
          Built for restaurant operators who verify every number.
        </p>
      </section>

      <section className="auth-form-panel flex items-center justify-center px-5 py-10 sm:px-10 sm:py-14 lg:px-12 xl:px-16">
        <div className="auth-card w-full max-w-[440px]">
          {(screen === 'login' || screen === 'register') && (
            <>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-bm-blue-700">
                {isRegister ? 'New account' : 'Workspace sign in'}
              </p>
              <h2 className="mt-2.5 text-3xl font-semibold tracking-tight text-bm-text">
                {isRegister ? 'Create your account' : 'Welcome back'}
              </h2>
              <p className="mt-2 text-sm leading-6 text-bm-muted">
                {isRegister
                  ? 'Register to manage restaurants, sales, inventory, and forecasts.'
                  : 'Sign in to continue to your restaurant intelligence workspace.'}
              </p>

              <div className="mt-7 grid grid-cols-2 rounded-xl bg-bm-canvas p-1">
                <button
                  className={`rounded-lg py-2.5 text-sm font-semibold transition ${
                    !isRegister ? 'bg-white text-bm-text shadow-sm' : 'text-bm-muted hover:text-bm-text'
                  }`}
                  onClick={() => switchAuthMode('login')}
                  type="button"
                >
                  Log in
                </button>
                <button
                  className={`rounded-lg py-2.5 text-sm font-semibold transition ${
                    isRegister ? 'bg-white text-bm-text shadow-sm' : 'text-bm-muted hover:text-bm-text'
                  }`}
                  onClick={() => switchAuthMode('register')}
                  type="button"
                >
                  Create an account
                </button>
              </div>

              <form className="mt-7 space-y-5" noValidate onSubmit={handleLoginOrRegister}>
                <FormInput
                  autoCapitalize="none"
                  autoComplete="email"
                  autoCorrect="off"
                  error={fieldError('email')}
                  id="auth-email"
                  label="Email address"
                  onChange={(event) => {
                    setEmail(event.target.value)
                    clearErrors()
                  }}
                  placeholder="name@restaurant.com"
                  required
                  spellCheck={false}
                  type="email"
                  value={email}
                />

                <div className="relative">
                  <FormInput
                    autoComplete={isRegister ? 'new-password' : 'current-password'}
                    className="pr-12"
                    error={fieldError('password')}
                    id="auth-password"
                    label="Password"
                    maxLength={128}
                    minLength={12}
                    onChange={(event) => {
                      setPassword(event.target.value)
                      clearErrors()
                    }}
                    placeholder="At least 12 characters"
                    required
                    type={visiblePassword ? 'text' : 'password'}
                    value={password}
                  />
                  <button
                    aria-label={visiblePassword ? 'Hide password' : 'Show password'}
                    aria-pressed={visiblePassword}
                    className="absolute right-2 top-[2.15rem] inline-flex size-9 items-center justify-center rounded-lg text-bm-muted transition hover:bg-bm-canvas hover:text-bm-text"
                    onClick={() => setVisiblePassword((current) => !current)}
                    type="button"
                  >
                    {visiblePassword ? (
                      <EyeOff aria-hidden="true" size={17} />
                    ) : (
                      <Eye aria-hidden="true" size={17} />
                    )}
                  </button>
                </div>

                {!isRegister && (
                  <div className="flex justify-end">
                    <button
                      className="text-xs font-semibold text-bm-blue-700 hover:underline"
                      onClick={() => {
                        clearErrors()
                        setScreen('recovery_find')
                      }}
                      type="button"
                    >
                      Forgot password?
                    </button>
                  </div>
                )}

                {isRegister && password.length > 0 && <PasswordStrengthMeter password={password} />}

                {isRegister && (
                  <div className="relative">
                    <FormInput
                      autoComplete="new-password"
                      className="pr-12"
                      error={fieldError('confirmPassword')}
                      id="auth-confirm-password"
                      label="Confirm password"
                      maxLength={128}
                      minLength={12}
                      onChange={(event) => {
                        setConfirmPassword(event.target.value)
                        clearErrors()
                      }}
                      required
                      type={visibleConfirmation ? 'text' : 'password'}
                      value={confirmPassword}
                    />
                    <button
                      aria-label={visibleConfirmation ? 'Hide confirmation password' : 'Show confirmation password'}
                      aria-pressed={visibleConfirmation}
                      className="absolute right-2 top-[2.15rem] inline-flex size-9 items-center justify-center rounded-lg text-bm-muted transition hover:bg-bm-canvas hover:text-bm-text"
                      onClick={() => setVisibleConfirmation((current) => !current)}
                      type="button"
                    >
                      {visibleConfirmation ? (
                        <EyeOff aria-hidden="true" size={17} />
                      ) : (
                        <Eye aria-hidden="true" size={17} />
                      )}
                    </button>
                  </div>
                )}

                {isRegister ? (
                  <div
                    className="rounded-xl border border-bm-border bg-slate-50 px-3.5 py-3 text-xs leading-5 text-bm-muted"
                    role="note"
                  >
                    <p className="font-semibold text-bm-text">Role-based access control</p>
                    <p className="mt-1">
                      Roles cannot be self-assigned during public registration. Create a restaurant
                      after sign-in to become an <span className="font-semibold text-bm-text">OWNER</span>,
                      or ask an existing Owner to authorize your email as{' '}
                      <span className="font-semibold text-bm-text">MANAGER</span> or{' '}
                      <span className="font-semibold text-bm-text">ANALYST</span>.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-2">
                    <div
                      className="rounded-xl border border-bm-border bg-slate-50 px-3.5 py-2.5 text-xs leading-5 text-bm-muted"
                      role="note"
                    >
                      <span className="font-semibold text-bm-text">Role-based access:</span>{' '}
                      Your assigned <span className="font-semibold text-bm-text">OWNER</span>,{' '}
                      <span className="font-semibold text-bm-text">MANAGER</span>, or{' '}
                      <span className="font-semibold text-bm-text">ANALYST</span> permissions are
                      verified by the backend after sign-in.
                    </div>
                    <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs leading-5 text-bm-muted">
                      Sessions renew silently with rotating HttpOnly cookies so active work is not interrupted.
                    </p>
                  </div>
                )}

                <ApiErrorBanner apiError={apiError} />

                <PrimaryButton
                  aria-busy={submitting}
                  className="w-full min-h-12 rounded-xl bg-bm-navy-900 py-3 text-sm hover:bg-bm-navy-800"
                  disabled={submitting}
                  type="submit"
                >
                  {submitting ? (
                    <>
                      <LoaderCircle aria-hidden="true" className="animate-spin" size={17} />
                      {isRegister ? 'Creating account...' : 'Signing in...'}
                    </>
                  ) : isRegister ? (
                    'Create account'
                  ) : (
                    'Sign in'
                  )}
                </PrimaryButton>
              </form>
            </>
          )}

          {screen === 'two_factor' && (
            <div className="space-y-5">
              <button
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-bm-muted hover:text-bm-text"
                onClick={() => switchAuthMode('login')}
                type="button"
              >
                <ArrowLeft aria-hidden="true" size={14} />
                Back to sign in
              </button>
              <div className="flex items-center gap-3">
                <span className="flex size-10 items-center justify-center rounded-xl bg-bm-blue-100 text-bm-blue-700">
                  <ShieldCheck aria-hidden="true" size={20} />
                </span>
                <div>
                  <h2 className="text-2xl font-semibold tracking-tight text-bm-text">
                    Two-step verification
                  </h2>
                  <p className="text-xs text-bm-muted">
                    {twoFactorDeliveryChannel === 'recovery_code_only'
                      ? 'SMTP email is unavailable; enter one of your saved 8-character backup recovery codes.'
                      : `Code sent to ${email.trim()}`}
                  </p>
                </div>
              </div>
              <form className="space-y-5" onSubmit={(e) => void handleVerifyTwoFactor(e)}>
                {useRecoveryCode ? (
                  <FormInput
                    autoComplete="one-time-code"
                    disabled={submitting}
                    id="auth-recovery-code"
                    label="Enter 8-character backup recovery code"
                    onChange={(event) => {
                      setRecoveryCodeInput(event.target.value.toUpperCase())
                      clearErrors()
                    }}
                    placeholder="XXXX-XXXX"
                    value={recoveryCodeInput}
                  />
                ) : (
                  <OtpCodeInput
                    disabled={submitting}
                    label="Enter 6-digit login code"
                    onChange={(val) => {
                      setOtpCode(val)
                      clearErrors()
                    }}
                    value={otpCode}
                  />
                )}
                <div className="flex justify-end">
                  <button
                    className="text-xs font-semibold text-bm-blue-700 hover:underline"
                    onClick={() => {
                      setUseRecoveryCode((cur) => !cur)
                      clearErrors()
                    }}
                    type="button"
                  >
                    {useRecoveryCode ? 'Use 6-digit email code instead' : 'Use a backup recovery code'}
                  </button>
                </div>
                <ApiErrorBanner apiError={apiError} />
                <PrimaryButton
                  className="w-full min-h-12 rounded-xl bg-bm-navy-900 py-3 text-sm hover:bg-bm-navy-800"
                  disabled={
                    submitting ||
                    (useRecoveryCode
                      ? recoveryCodeInput.replace(/[^A-Za-z0-9]/g, '').length < 8
                      : otpCode.length !== 6)
                  }
                  type="submit"
                >
                  {submitting ? 'Verifying code...' : 'Verify and sign in'}
                </PrimaryButton>
                {!useRecoveryCode && (
                  <SecondaryButton
                    className="w-full min-h-11"
                    disabled={submitting || cooldown > 0}
                    onClick={() => void handleResendTwoFactor()}
                    type="button"
                  >
                    {cooldown > 0 ? `Resend code in ${cooldown}s` : 'Resend code'}
                  </SecondaryButton>
                )}
              </form>
            </div>
          )}

          {screen === 'recovery_find' && (
            <div className="space-y-5">
              <button
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-bm-muted hover:text-bm-text"
                onClick={() => switchAuthMode('login')}
                type="button"
              >
                <ArrowLeft aria-hidden="true" size={14} />
                Back to sign in
              </button>
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.2em] text-bm-blue-700">
                  Account recovery
                </p>
                <h2 className="mt-2 text-2xl font-semibold tracking-tight text-bm-text">
                  Find your BizMind account
                </h2>
                <p className="mt-2 text-sm text-bm-muted">
                  Enter the verified email address associated with your account.
                </p>
              </div>
              <form className="space-y-5" noValidate onSubmit={(e) => void handleStartRecovery(e)}>
                <FormInput
                  autoCapitalize="none"
                  autoComplete="email"
                  autoCorrect="off"
                  error={fieldError('email')}
                  id="recovery-email"
                  label="Email address"
                  onChange={(event) => {
                    setEmail(event.target.value)
                    clearErrors()
                  }}
                  placeholder="name@restaurant.com"
                  required
                  spellCheck={false}
                  type="email"
                  value={email}
                />
                <ApiErrorBanner apiError={apiError} />
                <PrimaryButton
                  className="w-full min-h-12 rounded-xl bg-bm-navy-900 py-3 text-sm hover:bg-bm-navy-800"
                  disabled={submitting}
                  type="submit"
                >
                  {submitting ? 'Checking account...' : 'Continue'}
                </PrimaryButton>
              </form>
            </div>
          )}

          {screen === 'recovery_check' && (
            <div className="space-y-5">
              <span className="flex size-11 items-center justify-center rounded-xl bg-bm-blue-100 text-bm-blue-700">
                <MailCheck aria-hidden="true" size={22} />
              </span>
              <div>
                <h2 className="text-2xl font-semibold tracking-tight text-bm-text">
                  Check your email
                </h2>
                <p className="mt-2 text-sm leading-6 text-bm-muted">
                  {recoveryNotice ||
                    'If an eligible account is associated with that address, password recovery instructions have been sent.'}
                </p>
              </div>
              <div className="space-y-3">
                <PrimaryButton
                  className="w-full min-h-12 rounded-xl bg-bm-navy-900 py-3 text-sm hover:bg-bm-navy-800"
                  onClick={() => {
                    clearErrors()
                    setScreen('recovery_verify')
                  }}
                  type="button"
                >
                  Enter verification code
                </PrimaryButton>
                <SecondaryButton
                  className="w-full min-h-11"
                  disabled={submitting || cooldown > 0}
                  onClick={() => void handleStartRecovery()}
                  type="button"
                >
                  {cooldown > 0 ? `Resend code in ${cooldown}s` : 'Resend code'}
                </SecondaryButton>
              </div>
              <ApiErrorBanner apiError={apiError} />
            </div>
          )}

          {screen === 'recovery_verify' && (
            <div className="space-y-5">
              <button
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-bm-muted hover:text-bm-text"
                onClick={() => {
                  clearErrors()
                  setScreen('recovery_check')
                }}
                type="button"
              >
                <ArrowLeft aria-hidden="true" size={14} />
                Back
              </button>
              <div>
                <h2 className="text-2xl font-semibold tracking-tight text-bm-text">
                  Verify your email
                </h2>
                <p className="mt-2 text-sm text-bm-muted">
                  Enter the 6-digit one-time code sent to {email.trim()}.
                </p>
              </div>
              <form className="space-y-5" onSubmit={(e) => void handleVerifyRecoveryOtp(e)}>
                <OtpCodeInput
                  disabled={submitting}
                  label="Verification code"
                  onChange={(val) => {
                    setOtpCode(val)
                    clearErrors()
                  }}
                  value={otpCode}
                />
                <ApiErrorBanner apiError={apiError} />
                <PrimaryButton
                  className="w-full min-h-12 rounded-xl bg-bm-navy-900 py-3 text-sm hover:bg-bm-navy-800"
                  disabled={submitting || otpCode.length !== 6}
                  type="submit"
                >
                  {submitting ? 'Verifying...' : 'Verify code'}
                </PrimaryButton>
                <SecondaryButton
                  className="w-full min-h-11"
                  disabled={submitting || cooldown > 0}
                  onClick={() => void handleStartRecovery()}
                  type="button"
                >
                  {cooldown > 0 ? `Resend code in ${cooldown}s` : 'Resend code'}
                </SecondaryButton>
              </form>
            </div>
          )}

          {screen === 'recovery_reset' && (
            <div className="space-y-5">
              <div>
                <h2 className="text-2xl font-semibold tracking-tight text-bm-text">
                  Create a new password
                </h2>
                <p className="mt-2 text-sm text-bm-muted">
                  Choose a strong new password (at least 12 characters). Existing sessions will be signed out.
                </p>
              </div>
              <form className="space-y-5" noValidate onSubmit={(e) => void handleCompleteReset(e)}>
                <div className="relative">
                  <FormInput
                    autoComplete="new-password"
                    className="pr-12"
                    error={fieldError('password')}
                    id="reset-password"
                    label="New password"
                    maxLength={128}
                    minLength={12}
                    onChange={(event) => {
                      setPassword(event.target.value)
                      clearErrors()
                    }}
                    placeholder="At least 12 characters"
                    required
                    type={visiblePassword ? 'text' : 'password'}
                    value={password}
                  />
                  <button
                    aria-label={visiblePassword ? 'Hide password' : 'Show password'}
                    aria-pressed={visiblePassword}
                    className="absolute right-2 top-[2.15rem] inline-flex size-9 items-center justify-center rounded-lg text-bm-muted transition hover:bg-bm-canvas hover:text-bm-text"
                    onClick={() => setVisiblePassword((current) => !current)}
                    type="button"
                  >
                    {visiblePassword ? (
                      <EyeOff aria-hidden="true" size={17} />
                    ) : (
                      <Eye aria-hidden="true" size={17} />
                    )}
                  </button>
                </div>
                {password.length > 0 && <PasswordStrengthMeter password={password} />}
                <div className="relative">
                  <FormInput
                    autoComplete="new-password"
                    className="pr-12"
                    error={fieldError('confirmPassword')}
                    id="reset-confirm-password"
                    label="Confirm password"
                    maxLength={128}
                    minLength={12}
                    onChange={(event) => {
                      setConfirmPassword(event.target.value)
                      clearErrors()
                    }}
                    required
                    type={visibleConfirmation ? 'text' : 'password'}
                    value={confirmPassword}
                  />
                  <button
                    aria-label={visibleConfirmation ? 'Hide confirmation password' : 'Show confirmation password'}
                    aria-pressed={visibleConfirmation}
                    className="absolute right-2 top-[2.15rem] inline-flex size-9 items-center justify-center rounded-lg text-bm-muted transition hover:bg-bm-canvas hover:text-bm-text"
                    onClick={() => setVisibleConfirmation((current) => !current)}
                    type="button"
                  >
                    {visibleConfirmation ? (
                      <EyeOff aria-hidden="true" size={17} />
                    ) : (
                      <Eye aria-hidden="true" size={17} />
                    )}
                  </button>
                </div>
                <ApiErrorBanner apiError={apiError} />
                <PrimaryButton
                  className="w-full min-h-12 rounded-xl bg-bm-navy-900 py-3 text-sm hover:bg-bm-navy-800"
                  disabled={submitting}
                  type="submit"
                >
                  {submitting ? 'Updating password...' : 'Reset password'}
                </PrimaryButton>
              </form>
            </div>
          )}

          {screen === 'recovery_done' && (
            <div className="space-y-5">
              <span className="flex size-11 items-center justify-center rounded-xl bg-emerald-50 text-bm-success">
                <CheckCircle2 aria-hidden="true" size={22} />
              </span>
              <div>
                <h2 className="text-2xl font-semibold tracking-tight text-bm-text">
                  Password updated
                </h2>
                <p className="mt-2 text-sm leading-6 text-bm-muted">
                  Your password has been reset and existing sessions have been signed out. Sign in with your new password.
                </p>
              </div>
              <PrimaryButton
                className="w-full min-h-12 rounded-xl bg-bm-navy-900 py-3 text-sm hover:bg-bm-navy-800"
                onClick={() => switchAuthMode('login')}
                type="button"
              >
                Return to sign in
              </PrimaryButton>
            </div>
          )}
        </div>
      </section>
    </main>
  )
}

export default AuthPage
