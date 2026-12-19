import axios from 'axios'
import { ChevronDown, Sparkles } from 'lucide-react'
import { useMemo, useState, type CSSProperties, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../api/client'
import { askCopilot, askCopilotInsights } from '../../api/intelligenceApi'
import type { CopilotResponse } from '../../api/types'
import {
  DateRangeSelector,
  EmptyState,
  FilterDropdown,
  SecondaryButton,
  StatusBadge,
  type DateRangePreset,
} from '../../components/ui'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'
import { MarkdownMessage } from './MarkdownMessage'

type Message = {
  role: 'user' | 'assistant'
  content: string
  source?: CopilotResponse['source']
  deterministicFallback?: boolean
}

const SUGGESTED_QUESTIONS = [
  'Which menu items have high volume but low margin?',
  'What ingredients need reordering?',
  'Summarize the last seven days of business performance.',
  'Compare waste against sales.',
  'Which branches need attention?',
  'What was my recorded sales revenue and branch comparison?',
  'Which ingredients are low on stock or need reordering?',
]

const RETRIEVAL_DOMAINS = [
  'sales',
  'orders',
  'inventory',
  'waste',
  'expenses',
  'menu',
  'forecast',
  'procurement',
  'intelligence',
] as const

function CopilotPage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset, setDateRangePreset } =
    useWorkspace()
  const [localPreset, setLocalPreset] = useState<DateRangePreset>(dateRangePreset ?? '30d')
  const preset = setDateRangePreset ? dateRangePreset : localPreset
  const setPreset = setDateRangePreset ?? setLocalPreset
  const { current } = useMemo(() => dashboardDateRanges(preset), [preset])

  const [branchSelection, setBranchSelection] = useState<{ syncKey: string; value: string }>({
    syncKey: selectedBranchId,
    value: selectedBranchId || 'all',
  })
  const branchFilter =
    branchSelection.syncKey === selectedBranchId
      ? branchSelection.value
      : selectedBranchId || 'all'
  const activeBranchParam = branchFilter !== 'all' ? branchFilter : undefined

  const [messages, setMessages] = useState<Message[]>([])
  const [question, setQuestion] = useState('')
  const [lastFailedQuestion, setLastFailedQuestion] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  async function submitQuestion(rawQuestion: string, options?: { appendUser?: boolean; forceInsights?: boolean }) {
    const text = rawQuestion.trim()
    if (!text || sending) return

    const appendUser = options?.appendUser ?? true
    const history = messages.slice(-8).map(({ role, content }) => ({ role, content }))
    if (appendUser) {
      setMessages((currentMessages) => [...currentMessages, { role: 'user', content: text }])
      setQuestion('')
    }
    setError(null)
    setLastFailedQuestion(null)
    setSending(true)

    const payload = {
      question: text,
      start_date: current.startDate,
      end_date: current.endDate,
      ...(activeBranchParam ? { branch_id: activeBranchParam } : {}),
      history,
    }

    try {
      if (options?.forceInsights) {
        const fallback = await askCopilotInsights(restaurant.id, payload)
        setMessages((currentMessages) => [
          ...currentMessages,
          {
            role: 'assistant',
            content: fallback.answer,
            source: fallback.source,
            deterministicFallback: true,
          },
        ])
        return
      }
      const response = await askCopilot(restaurant.id, payload)
      setMessages((currentMessages) => [
        ...currentMessages,
        { role: 'assistant', content: response.answer, source: response.source },
      ])
    } catch (requestError) {
      if (axios.isAxiosError(requestError) && requestError.response?.status === 503) {
        try {
          const fallback = await askCopilotInsights(restaurant.id, payload)
          setMessages((currentMessages) => [
            ...currentMessages,
            {
              role: 'assistant',
              content: fallback.answer,
              source: fallback.source,
              deterministicFallback: true,
            },
          ])
          return
        } catch (fallbackError) {
          setLastFailedQuestion(text)
          setError(getApiErrorMessage(fallbackError))
          return
        }
      }
      setLastFailedQuestion(text)
      setError(getApiErrorMessage(requestError))
    } finally {
      setSending(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submitQuestion(question)
  }

  return (
    <section className="mx-auto max-w-4xl space-y-4">
      <div>
        <p className="text-sm font-medium text-emerald-800">{restaurant.name}</p>
        <h2 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">
          Restaurant intelligence copilot
        </h2>
        <p className="mt-2 text-sm leading-6 text-slate-500">
          Ask about sales, branch comparisons, inventory alerts, waste costs, expenses, menu
          profitability, and recommendations ({current.startDate} through {current.endDate}).
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-slate-200 bg-white p-4">
        <DateRangeSelector onChange={setPreset} value={preset} />
        <FilterDropdown
          label="Branch"
          onChange={(value) => setBranchSelection({ syncKey: selectedBranchId, value })}
          options={[
            { value: 'all', label: 'All branches' },
            ...branches.map((branch) => ({
              value: branch.id,
              label: branch.is_active ? branch.name : `${branch.name} (inactive)`,
            })),
          ]}
          value={branchFilter}
        />
        {messages.length > 0 && (
          <SecondaryButton
            className="ml-auto min-h-9 px-3 py-1.5 text-xs"
            disabled={sending}
            onClick={() => {
              setMessages([])
              setError(null)
              setLastFailedQuestion(null)
            }}
            type="button"
          >
            Clear chat
          </SecondaryButton>
        )}
      </div>

      <div
        aria-label="Quick starter prompts"
        className="bm-prompt-chips flex flex-wrap gap-2"
        role="group"
      >
        {SUGGESTED_QUESTIONS.map((prompt) => (
          <button
            className="bm-prompt-chip rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 disabled:opacity-60"
            disabled={sending}
            key={prompt}
            onClick={() => void submitQuestion(prompt)}
            type="button"
          >
            {prompt}
          </button>
        ))}
      </div>

      <div
        aria-live="polite"
        className="min-h-64 space-y-4 rounded-2xl border border-slate-200 bg-white p-5 sm:p-7"
      >
        {messages.length === 0 && (
          <EmptyState
            description="Ask questions grounded in your verified restaurant sales, branch comparisons, inventory balances, waste costs, expenses, and menu profitability."
            icon={Sparkles}
            title="Start a conversation with your AI Copilot"
          />
        )}
        {messages.map((message, index) => (
          <article
            className={`bm-message-enter max-w-3xl rounded-xl p-4 text-sm leading-6 ${message.role === 'user'
                ? 'ml-auto bg-emerald-800 text-white'
                : 'bg-slate-50 text-slate-800'
              }`}
            key={`${index}-${message.role}`}
          >
            {message.deterministicFallback && (
              <div className="mb-2">
                <StatusBadge tone="info">Deterministic grounded summary</StatusBadge>
              </div>
            )}
            {message.role === 'assistant' ? (
              <MarkdownMessage content={message.content} />
            ) : (
              <p className="whitespace-pre-wrap">{message.content}</p>
            )}
            {message.source && (
              <details className="bm-source-details group mt-3 border-t border-slate-200 pt-2 text-xs text-slate-500">
                <summary className="flex cursor-pointer list-none items-center gap-1.5 font-medium text-slate-600 hover:text-slate-900 [&::-webkit-details-marker]:hidden">
                  <span>Verified Data Sources</span>
                  <ChevronDown
                    aria-hidden="true"
                    className="transition-transform group-open:rotate-180"
                    size={13}
                  />
                </summary>
                <div className="bm-source-content mt-1.5 space-y-1">
                  <p>
                    Source: {message.source.record_type}, {message.source.start_date} to{' '}
                    {message.source.end_date}; {message.source.sales_line_count} sales lines,{' '}
                    {message.source.currency}.
                  </p>
                  {message.source.domains && message.source.domains.length > 0 && (
                    <p>Grounded domains: {message.source.domains.join(', ')}</p>
                  )}
                </div>
              </details>
            )}
          </article>
        ))}
        {sending && (
          <div
            aria-label="Copilot is retrieving verified data"
            className="bm-thinking-indicator flex flex-col gap-3 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600"
            role="status"
          >
            <div className="flex items-center gap-2.5">
              <span aria-hidden="true" className="bm-thinking-dots flex gap-1">
                <span />
                <span />
                <span />
              </span>
              <span>Retrieving branch evidence...</span>
            </div>
            <div className="bm-domain-retrieval flex flex-wrap gap-1.5">
              {RETRIEVAL_DOMAINS.map((domain, index) => (
                <span
                  className="bm-domain-chip"
                  key={domain}
                  style={{ '--domain-delay': `${index * 70}ms` } as CSSProperties}
                >
                  {domain}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      {error && (
        <div className="space-y-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
          <p>{error}</p>
          {lastFailedQuestion && (
            <div className="flex flex-wrap gap-2">
              <SecondaryButton
                className="min-h-8 border-red-200 bg-white px-3 py-1 text-xs text-red-800 hover:bg-red-100"
                disabled={sending}
                onClick={() => void submitQuestion(lastFailedQuestion, { appendUser: false })}
                type="button"
              >
                Retry
              </SecondaryButton>
              <SecondaryButton
                className="min-h-8 border-red-200 bg-white px-3 py-1 text-xs text-slate-800 hover:bg-slate-50"
                disabled={sending}
                onClick={() =>
                  void submitQuestion(lastFailedQuestion, { appendUser: false, forceInsights: true })
                }
                type="button"
              >
                Use deterministic summary
              </SecondaryButton>
            </div>
          )}
        </div>
      )}

      <form className="flex gap-3" onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="copilot-question">
          Ask about restaurant operations
        </label>
        <input
          className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-emerald-700 focus:ring-4 focus:ring-emerald-700/10"
          id="copilot-question"
          maxLength={2000}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Ask about sales, inventory, waste, expenses, or recommendations..."
          value={question}
        />
        <button
          className="rounded-xl bg-emerald-800 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-900 disabled:opacity-60"
          disabled={sending || !question.trim()}
          type="submit"
        >
          Ask
        </button>
      </form>
      <p className="text-xs text-slate-400">
        Chat history is held in this page only and is not saved to the server.
      </p>
    </section>
  )
}

export default CopilotPage
