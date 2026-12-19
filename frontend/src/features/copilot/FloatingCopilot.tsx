import axios from 'axios'
import { ArrowUpRight, Bot, Minimize2, RotateCcw, Send, Sparkles, Trash2, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { askCopilot, askCopilotInsights } from '../../api/intelligenceApi'
import type { Branch, CopilotActionLink, CopilotResponse, Restaurant } from '../../api/types'
import { StatusBadge, type DateRangePreset } from '../../components/ui'
import { useAuth } from '../auth/useAuth'
import { dashboardDateRanges } from '../shared/dateRange'
import { isRouteAllowedForRole, ROLE_META } from '../workspace/roleAccess'
import { getRouteLabel, isKnownRoute } from '../workspace/routeRegistry'
import { MarkdownMessage } from './MarkdownMessage'

type AssistantMessage = {
  role: 'user' | 'assistant'
  content: string
  source?: CopilotResponse['source']
  actions?: CopilotActionLink[]
  faqSources?: string[]
  deterministicFallback?: boolean
}

type FloatingCopilotProps = {
  restaurant: Restaurant | null
  selectedBranch: Branch | null
  dateRangePreset: DateRangePreset
}

function getContextSuggestions(pathname: string, role: Restaurant['role']): string[] {
  const canOperate = role === 'owner' || role === 'manager'
  if (pathname.startsWith('/inventory')) {
    return canOperate
      ? [
          'Which ingredients are running low?',
          'What ingredients need reordering?',
          'What could be causing inventory shortages?',
        ]
      : ['What features are available in BizMind?', 'Summarize inventory-related risks.']
  }
  if (pathname.startsWith('/sales') || pathname.startsWith('/data')) {
    return [
      'What are my total sales this month?',
      'Which branch needs attention?',
      ...(canOperate ? ['How do I import sales data?'] : ['What reports can I generate?']),
    ]
  }
  if (
    pathname.startsWith('/analytics') ||
    pathname.startsWith('/menu-profitability') ||
    pathname.startsWith('/forecasts') ||
    pathname.startsWith('/reports')
  ) {
    return [
      'Which menu items have high volume but low margin?',
      'Explain how demand forecasting works.',
      'How do I generate a business report?',
    ]
  }
  if (pathname.startsWith('/menu')) {
    return canOperate
      ? [
          'Which menu item performs best?',
          'Which menu items are less profitable?',
          'How do I add a new menu item?',
        ]
      : ['Which menu item performs best?', 'Which menu items are less profitable?']
  }
  if (pathname.startsWith('/ai-insights') || pathname.startsWith('/notifications')) {
    return [
      'Which branches need attention?',
      'How does the AI anomaly detection system work?',
      'What improvements can increase business performance?',
    ]
  }
  return [
    'Summarize the last seven days of business performance.',
    'What features are available in BizMind?',
    'Which restaurant or branch has the highest revenue?',
    canOperate ? 'Which ingredients are running low?' : 'How does demand forecasting work?',
  ]
}

function storageKeyFor(userId: string | undefined, restaurantId: string | undefined) {
  return `bizmind.floating_copilot.${userId ?? 'anon'}.${restaurantId ?? 'none'}`
}

function loadSavedMessages(key: string): AssistantMessage[] {
  try {
    const raw = sessionStorage.getItem(key)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export default function FloatingCopilot({
  restaurant,
  selectedBranch,
  dateRangePreset,
}: FloatingCopilotProps) {
  const { user } = useAuth()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [minimized, setMinimized] = useState(false)
  const [question, setQuestion] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lastFailedQuestion, setLastFailedQuestion] = useState<string | null>(null)

  const sessionKey = storageKeyFor(user?.id, restaurant?.id)
  const [messagesByKey, setMessagesByKey] = useState<Record<string, AssistantMessage[]>>({})
  const messages = messagesByKey[sessionKey] ?? loadSavedMessages(sessionKey)

  const [fallbackNotice, setFallbackNotice] = useState<string | null>(null)
  const listEndRef = useRef<HTMLDivElement | null>(null)
  const { current } = useMemo(() => dashboardDateRanges(dateRangePreset), [dateRangePreset])
  const pageLabel = getRouteLabel(pathname)

  useEffect(() => {
    try {
      const currentList = messagesByKey[sessionKey]
      if (currentList) {
        sessionStorage.setItem(sessionKey, JSON.stringify(currentList.slice(-30)))
      }
    } catch {
      // ignore storage quota errors
    }
  }, [messagesByKey, sessionKey])

  useEffect(() => {
    if (open && !minimized && typeof listEndRef.current?.scrollIntoView === 'function') {
      listEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [open, minimized, messages.length, sending])

  function setActiveMessages(updater: (prev: AssistantMessage[]) => AssistantMessage[]) {
    setMessagesByKey((prev) => {
      const existing = prev[sessionKey] ?? loadSavedMessages(sessionKey)
      return { ...prev, [sessionKey]: updater(existing) }
    })
  }

  function handleClear() {
    setActiveMessages(() => [])
    setError(null)
    setFallbackNotice(null)
    setLastFailedQuestion(null)
    try {
      sessionStorage.removeItem(sessionKey)
    } catch {
      // ignore
    }
  }

  async function submitQuestion(
    rawQuestion: string,
    options?: { appendUser?: boolean; forceInsights?: boolean },
  ) {
    const text = rawQuestion.trim()
    if (!text || sending || !restaurant) return

    const appendUser = options?.appendUser ?? true
    const history = messages.slice(-8).map(({ role, content }) => ({ role, content }))

    if (appendUser) {
      setActiveMessages((prev) => [...prev, { role: 'user', content: text }])
      setQuestion('')
    }
    setError(null)
    setFallbackNotice(null)
    setLastFailedQuestion(null)
    setSending(true)

    const branchParam = restaurant.assigned_branch_id ?? selectedBranch?.id ?? undefined
    const payload = {
      question: text,
      start_date: current.startDate,
      end_date: current.endDate,
      ...(branchParam ? { branch_id: branchParam } : {}),
      current_page: pageLabel,
      history,
    }

    try {
      if (options?.forceInsights) {
        const fallback = await askCopilotInsights(restaurant.id, payload)
        setActiveMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            content: fallback.answer,
            source: fallback.source,
            actions: fallback.actions,
            faqSources: fallback.faq_sources,
            deterministicFallback: true,
          },
        ])
        return
      }
      const response = await askCopilot(restaurant.id, payload)
      setActiveMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: response.answer,
          source: response.source,
          actions: response.actions,
          faqSources: response.faq_sources,
        },
      ])
    } catch (requestError) {
      const status = axios.isAxiosError(requestError) ? requestError.response?.status : undefined
      const isUpstreamUnavailable =
        status === 503 ||
        status === 502 ||
        status === 504 ||
        status === 429 ||
        (axios.isAxiosError(requestError) && !requestError.response)
      if (isUpstreamUnavailable) {
        try {
          const fallback = await askCopilotInsights(restaurant.id, payload)
          setActiveMessages((prev) => [
            ...prev,
            {
              role: 'assistant',
              content: fallback.answer,
              source: fallback.source,
              actions: fallback.actions,
              faqSources: fallback.faq_sources,
              deterministicFallback: true,
            },
          ])
          if (status !== 503) {
            setFallbackNotice(getApiErrorMessage(requestError))
            setLastFailedQuestion(text)
          }
          return
        } catch (fallbackError) {
          setError(getApiErrorMessage(fallbackError))
          setLastFailedQuestion(text)
          return
        }
      }
      setError(getApiErrorMessage(requestError))
      setLastFailedQuestion(text)
    } finally {
      setSending(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submitQuestion(question)
  }

  const suggestions = restaurant
    ? getContextSuggestions(pathname, restaurant.role)
    : ['What features are available in BizMind?']

  return (
    <div className="fixed bottom-4 right-4 z-50 sm:bottom-6 sm:right-6">
      {!open ? (
        <div className="group relative flex items-center">
          <span
            aria-hidden="true"
            className="pointer-events-none mr-2.5 hidden rounded-lg bg-bm-navy-950 px-2.5 py-1.5 text-xs font-medium text-white opacity-0 shadow-lg transition-opacity group-hover:opacity-100 sm:block"
          >
            Ask BizMind AI
          </span>
          <button
            aria-label="Ask BizMind AI"
            className="inline-flex size-14 items-center justify-center rounded-full bg-gradient-to-br from-bm-navy-900 to-bm-blue-600 text-white shadow-xl shadow-bm-navy-950/25 ring-2 ring-white/80 transition hover:scale-105 hover:from-bm-blue-700 hover:to-bm-blue-500 focus-visible:outline-bm-blue-600"
            onClick={() => {
              setOpen(true)
              setMinimized(false)
            }}
            title="Ask BizMind AI"
            type="button"
          >
            <Sparkles aria-hidden="true" size={23} />
          </button>
        </div>
      ) : (
        <section
          aria-label="BizMind AI Assistant"
          className="flex w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-bm-border bg-white shadow-2xl shadow-bm-navy-950/20 sm:w-[27rem]"
          role="dialog"
        >
          <header className="flex items-center justify-between gap-2 bg-bm-navy-950 px-4 py-3 text-white">
            <div className="flex min-w-0 items-center gap-2.5">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-bm-blue-600 text-white">
                <Bot aria-hidden="true" size={18} />
              </span>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h2 className="truncate text-sm font-semibold">BizMind AI Assistant</h2>
                  {restaurant && (
                    <span className="rounded bg-white/15 px-1.5 py-0.5 text-[10px] font-semibold tracking-wide text-blue-100">
                      {ROLE_META[restaurant.role].label}
                    </span>
                  )}
                </div>
                <p className="truncate text-[11px] text-slate-300">
                  {restaurant
                    ? `${restaurant.name}${selectedBranch ? ` · ${selectedBranch.name}` : ''} · ${pageLabel}`
                    : 'Global assistant'}
                </p>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {messages.length > 0 && (
                <button
                  aria-label="Clear conversation"
                  className="rounded-lg p-1.5 text-slate-300 transition hover:bg-white/10 hover:text-white"
                  onClick={handleClear}
                  title="Clear conversation"
                  type="button"
                >
                  <Trash2 aria-hidden="true" size={15} />
                </button>
              )}
              <button
                aria-label={minimized ? 'Expand assistant' : 'Minimize assistant'}
                className="rounded-lg p-1.5 text-slate-300 transition hover:bg-white/10 hover:text-white"
                onClick={() => setMinimized((m) => !m)}
                title={minimized ? 'Expand' : 'Minimize'}
                type="button"
              >
                <Minimize2 aria-hidden="true" size={15} />
              </button>
              <button
                aria-label="Close assistant"
                className="rounded-lg p-1.5 text-slate-300 transition hover:bg-white/10 hover:text-white"
                onClick={() => setOpen(false)}
                title="Close"
                type="button"
              >
                <X aria-hidden="true" size={16} />
              </button>
            </div>
          </header>

          {!minimized && (
            <>
              <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50/70 p-4 max-h-[min(24rem,calc(100vh-14rem))]">
                {!restaurant ? (
                  <div className="rounded-xl border border-bm-border bg-white p-3.5 text-xs leading-5 text-bm-muted">
                    Create or select a restaurant workspace to ask questions grounded in your live PostgreSQL business data.
                  </div>
                ) : messages.length === 0 ? (
                  <div className="space-y-3">
                    <div className="rounded-xl border border-bm-border bg-white p-3.5 text-xs leading-5 text-bm-text shadow-sm">
                      <p className="font-semibold text-bm-navy-900">
                        Welcome to BizMind AI Assistant
                      </p>
                      <p className="mt-1 text-bm-muted">
                        Ask about <span className="font-medium text-bm-text">{restaurant.name}</span>{' '}
                        data ({current.startDate} to {current.endDate}) or how any BizMind module works. Answers respect your{' '}
                        <span className="font-medium text-bm-text">
                          {ROLE_META[restaurant.role].label}
                        </span>{' '}
                        permissions.
                      </p>
                    </div>
                    <div className="space-y-1.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-bm-muted">
                        Suggested for {pageLabel}
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {suggestions.map((item) => (
                          <button
                            className="rounded-lg border border-bm-border bg-white px-2.5 py-1.5 text-left text-xs text-bm-text transition hover:border-bm-blue-600 hover:bg-bm-blue-100/30"
                            key={item}
                            onClick={() => void submitQuestion(item)}
                            type="button"
                          >
                            {item}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                ) : (
                  messages.map((msg, idx) => (
                    <div
                      className={`rounded-xl px-3.5 py-2.5 text-xs leading-5 ${
                        msg.role === 'user'
                          ? 'ml-6 bg-bm-navy-900 text-white'
                          : 'mr-4 border border-bm-border bg-white text-bm-text shadow-sm'
                      }`}
                      key={`${msg.role}-${idx}`}
                    >
                      {msg.role === 'user' ? (
                        <p className="whitespace-pre-wrap">{msg.content}</p>
                      ) : (
                        <>
                          <MarkdownMessage
                            content={msg.content}
                            onNavigate={(targetPath) => {
                              if (
                                isKnownRoute(targetPath) &&
                                (!restaurant || isRouteAllowedForRole(targetPath, restaurant.role))
                              ) {
                                navigate(targetPath)
                              }
                            }}
                          />
                          {msg.actions && msg.actions.length > 0 && (
                            <div className="mt-2 flex flex-wrap gap-1.5 border-t border-slate-100 pt-2">
                              {msg.actions
                                .filter(
                                  (act) =>
                                    isKnownRoute(act.path) &&
                                    (!restaurant ||
                                      isRouteAllowedForRole(act.path, restaurant.role)),
                                )
                                .map((act) => (
                                  <button
                                    className="inline-flex items-center gap-1 rounded-lg border border-bm-blue-200 bg-bm-blue-50/70 px-2 py-1 text-[11px] font-semibold text-bm-blue-700 transition hover:bg-bm-blue-100"
                                    key={act.path}
                                    onClick={() => navigate(act.path)}
                                    title={act.description || act.label}
                                    type="button"
                                  >
                                    {act.label}
                                    <ArrowUpRight aria-hidden="true" size={11} />
                                  </button>
                                ))}
                            </div>
                          )}
                          {msg.source && (
                            <div className="mt-2 flex flex-wrap items-center gap-1 border-t border-slate-100 pt-2 text-[10px] text-bm-muted">
                              <span>
                                {msg.source.start_date} – {msg.source.end_date} · {msg.source.currency}
                              </span>
                              {msg.deterministicFallback && (
                                <StatusBadge tone="warning">
                                  Deterministic DB fallback
                                </StatusBadge>
                              )}
                              {msg.source.domains?.slice(0, 4).map((domain) => (
                                <StatusBadge key={domain} tone="info">
                                  {domain}
                                </StatusBadge>
                              ))}
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  ))
                )}

                {sending && (
                  <div
                    className="mr-8 flex items-center gap-2 rounded-xl border border-bm-border bg-white px-3.5 py-2.5 text-xs text-bm-muted shadow-sm"
                    role="status"
                  >
                    <span className="size-2 animate-pulse rounded-full bg-bm-blue-600" />
                    Analyzing verified restaurant data...
                  </div>
                )}

                {fallbackNotice && (
                  <div
                    className="flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900"
                    role="status"
                  >
                    <span>
                      {fallbackNotice} Showing verified database summary instead.
                    </span>
                    {lastFailedQuestion && (
                      <button
                        className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-amber-300 bg-white px-2 py-1 font-semibold text-amber-900 hover:bg-amber-100"
                        onClick={() =>
                          void submitQuestion(lastFailedQuestion, { appendUser: false })
                        }
                        type="button"
                      >
                        <RotateCcw aria-hidden="true" size={11} />
                        Retry
                      </button>
                    )}
                  </div>
                )}

                {error && (
                  <div
                    className="space-y-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800"
                    role="alert"
                  >
                    <p>{error}</p>
                    {lastFailedQuestion && (
                      <div className="flex flex-wrap gap-2">
                        <button
                          className="inline-flex items-center gap-1 rounded-lg bg-rose-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-rose-800"
                          onClick={() =>
                            void submitQuestion(lastFailedQuestion, { appendUser: false })
                          }
                          type="button"
                        >
                          <RotateCcw aria-hidden="true" size={12} />
                          Retry
                        </button>
                        <button
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-rose-800 hover:bg-rose-100"
                          onClick={() =>
                            void submitQuestion(lastFailedQuestion, {
                              appendUser: false,
                              forceInsights: true,
                            })
                          }
                          type="button"
                        >
                          Use deterministic summary
                        </button>
                      </div>
                    )}
                  </div>
                )}

                <div ref={listEndRef} />
              </div>

              <form
                className="flex items-center gap-2 border-t border-bm-border bg-white p-3"
                onSubmit={handleSubmit}
              >
                <label className="sr-only" htmlFor="floating-copilot-input">
                  Ask BizMind AI
                </label>
                <input
                  className="min-w-0 flex-1 rounded-xl border border-bm-border bg-slate-50 px-3 py-2 text-xs text-bm-text outline-none transition focus:border-bm-blue-600 focus:bg-white"
                  disabled={!restaurant || sending}
                  id="floating-copilot-input"
                  maxLength={2000}
                  onChange={(event) => setQuestion(event.target.value)}
                  placeholder={
                    restaurant
                      ? 'Ask about sales, stock, menu, or how BizMind works...'
                      : 'Create a restaurant first...'
                  }
                  value={question}
                />
                <button
                  aria-label="Send question"
                  className="inline-flex size-9 shrink-0 items-center justify-center rounded-xl bg-bm-navy-900 text-white transition hover:bg-bm-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={!restaurant || sending || !question.trim()}
                  type="submit"
                >
                  <Send aria-hidden="true" size={15} />
                </button>
              </form>
            </>
          )}
        </section>
      )}
    </div>
  )
}
