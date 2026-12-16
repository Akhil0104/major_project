import { useState, type FormEvent } from 'react'
import {
  ArrowUpRight,
  BrainCircuit,
  ChartNoAxesCombined,
  CookingPot,
  Eye,
  EyeOff,
  LoaderCircle,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { FormInput, PrimaryButton } from '../../components/ui'
import { getApiErrorMessage } from '../../api/client'
import { authenticate } from './authApi'
import { useAuth } from './useAuth'
import { validateAuthFields, type AuthField, type AuthMode } from './authValidation'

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

        <div className="mt-5 grid grid-cols-2 gap-3">
          <div className="rounded-xl border border-white/10 bg-slate-950/25 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex size-8 items-center justify-center rounded-lg bg-blue-400/10 text-blue-200">
                <ChartNoAxesCombined size={17} />
              </span>
              <span className="h-1.5 w-12 rounded-full bg-white/10">
                <span className="block h-full w-2/3 rounded-full bg-blue-300/70" />
              </span>
            </div>
            <p className="mt-4 text-xs font-medium text-slate-200">Performance</p>
            <p className="mt-1 text-[11px] text-slate-400">Grounded in recorded sales</p>
          </div>
          <div className="rounded-xl border border-white/10 bg-slate-950/25 p-3.5">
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
            <p className="mt-4 text-xs font-medium text-slate-200">Smarter operations</p>
            <p className="mt-1 text-[11px] text-slate-400">Waste, demand, and menu</p>
          </div>
        </div>

        <div className="mt-3 flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.035] p-3.5">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-blue-400/10 text-blue-200">
            <ShieldCheck size={18} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium text-slate-200">Decisions with context</p>
            <p className="mt-1 text-[11px] text-slate-400">Explore the source behind every insight</p>
          </div>
          <ArrowUpRight className="text-slate-500" size={16} />
        </div>
      </div>
    </div>
  )
}

function AuthPage() {
  const { acceptToken } = useAuth()
  const [mode, setMode] = useState<AuthMode>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [visiblePassword, setVisiblePassword] = useState(false)
  const [visibleConfirmation, setVisibleConfirmation] = useState(false)
  const [validationError, setValidationError] = useState<{
    field: AuthField
    message: string
  } | null>(null)
  const [apiError, setApiError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const isRegister = mode === 'register'

  function clearErrors() {
    setValidationError(null)
    setApiError(null)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    clearErrors()

    const invalidField = validateAuthFields(mode, email, password, confirmPassword)
    if (invalidField) {
      setValidationError(invalidField)
      return
    }

    setSubmitting(true)
    try {
      const response = await authenticate(email.trim(), password, isRegister)
      acceptToken(response)
    } catch (requestError) {
      setApiError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  function switchMode(nextMode: AuthMode) {
    setMode(nextMode)
    setPassword('')
    setConfirmPassword('')
    setVisiblePassword(false)
    setVisibleConfirmation(false)
    clearErrors()
  }

  function fieldError(field: AuthField) {
    return validationError?.field === field ? validationError.message : undefined
  }

  return (
    <main className="min-h-screen bg-bm-canvas lg:grid lg:grid-cols-[minmax(0,1.05fr)_minmax(28rem,0.95fr)]">
      <section className="relative overflow-hidden bg-bm-navy-950 px-6 py-7 text-white sm:px-10 sm:py-9 lg:flex lg:min-h-screen lg:flex-col lg:justify-between lg:px-14 lg:py-10 xl:px-20">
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

        <p className="relative hidden text-xs text-slate-500 lg:block">
          Your restaurant data is scoped to the workspaces you are authorized to access.
        </p>
      </section>

      <section className="flex items-center justify-center px-5 py-9 sm:px-10 sm:py-12 lg:px-12">
        <div className="w-full max-w-md">
          <div className="mb-7 lg:hidden">
            <span className="text-xs font-semibold uppercase tracking-[0.14em] text-bm-blue-700">
              Restaurant intelligence
            </span>
          </div>
          <p className="text-sm font-semibold text-bm-blue-700">
            {isRegister ? 'Get started with BizMind' : 'Your restaurant workspace'}
          </p>
          <h2 className="mt-2 text-3xl font-semibold tracking-tight text-bm-text">
            {isRegister ? 'Create your account' : 'Welcome back'}
          </h2>
          <p className="mt-2 text-sm leading-6 text-bm-muted">
            {isRegister
              ? 'Create an account to access BizMind restaurant intelligence.'
              : 'Sign in to continue to your restaurant workspace.'}
          </p>

          <form className="mt-7 space-y-5" noValidate onSubmit={handleSubmit}>
            <FormInput
              autoComplete="email"
              error={fieldError('email')}
              id="auth-email"
              label="Email address"
              maxLength={320}
              onChange={(event) => {
                setEmail(event.target.value)
                clearErrors()
              }}
              required
              type="email"
              value={email}
            />

            <div className="relative">
              <FormInput
                autoComplete={isRegister ? 'new-password' : 'current-password'}
                className="pr-12"
                error={fieldError('password')}
                helperText={!fieldError('password') ? 'Use 12 to 128 characters.' : undefined}
                id="auth-password"
                label="Password"
                maxLength={128}
                minLength={12}
                onChange={(event) => {
                  setPassword(event.target.value)
                  clearErrors()
                }}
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

            {!isRegister && (
              <p className="rounded-lg bg-slate-50 px-3 py-2.5 text-xs leading-5 text-bm-muted">
                Your access token stays in memory and is cleared when you reload this page.
              </p>
            )}

            {apiError && (
              <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">
                {apiError}
              </p>
            )}

            <PrimaryButton
              className="w-full min-h-12 rounded-xl bg-bm-navy-900 py-3 text-sm hover:bg-bm-navy-800"
              disabled={submitting}
              type="submit"
            >
              {submitting ? (
                <>
                  <LoaderCircle aria-hidden="true" className="animate-spin" size={17} />
                  {isRegister ? 'Creating account...' : 'Signing in...'}
                </>
              ) : (
                isRegister ? 'Create account' : 'Sign in'
              )}
            </PrimaryButton>
          </form>

          <p className="mt-6 text-center text-sm text-bm-muted">
            {isRegister ? 'Already have an account?' : 'New to BizMind?'}{' '}
            <button
              className="font-semibold text-bm-blue-700 underline-offset-4 transition hover:text-bm-navy-900 hover:underline"
              onClick={() => switchMode(isRegister ? 'login' : 'register')}
              type="button"
            >
              {isRegister ? 'Sign in' : 'Create an account'}
            </button>
          </p>
          <p className="mt-8 text-center text-[11px] leading-5 text-slate-400">
            BizMind only displays business information available to your authorized account.
          </p>
        </div>
      </section>
    </main>
  )
}

export default AuthPage
