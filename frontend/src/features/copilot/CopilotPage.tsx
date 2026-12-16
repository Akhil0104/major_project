import axios from 'axios'
import { useMemo, useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../api/client'
import { askCopilot, askCopilotInsights } from '../../api/intelligenceApi'
import type { CopilotResponse } from '../../api/types'
import {
  DateRangeSelector,
  FilterDropdown,
  StatusBadge,
  type DateRangePreset,
} from '../../components/ui'
import { dashboardDateRanges } from '../shared/dateRange'
import { useWorkspace } from '../workspace/useWorkspace'

type Message = {
  role: 'user' | 'assistant'
  content: string
  source?: CopilotResponse['source']
  deterministicFallback?: boolean
}

const SUGGESTED_QUESTIONS = [
  'What was my recorded sales revenue and branch comparison?',
  'Which ingredients are low on stock or need reordering?',
  'How do waste costs and operational expenses affect net profit?',
  'What are my top operational recommendations right now?',
]

function CopilotPage() {
  const { restaurant, branches, selectedBranchId, dateRangePreset } = useWorkspace()
  const [preset, setPreset] = useState<DateRangePreset>(dateRangePreset)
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
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  async function submitQuestion(rawQuestion: string) {
    const text = rawQuestion.trim()
    if (!text || sending) return

    const history = messages.slice(-8).map(({ role, content }) => ({ role, content }))
    setMessages((currentMessages) => [...currentMessages, { role: 'user', content: text }])
    setQuestion('')
    setError(null)
    setSending(true)

    const payload = {
      question: text,
      start_date: current.startDate,
      end_date: current.endDate,
      ...(activeBranchParam ? { branch_id: activeBranchParam } : {}),
      history,
    }

    try {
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
          setError(getApiErrorMessage(fallbackError))
          return
        }
      }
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
      </div>

      <div className="flex flex-wrap gap-2">
        {SUGGESTED_QUESTIONS.map((prompt) => (
          <button
            className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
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
          <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
            Select a suggested question above or ask your own question about restaurant performance.
          </p>
        )}
        {messages.map((message, index) => (
          <article
            className={`max-w-3xl rounded-xl p-4 text-sm leading-6 ${
              message.role === 'user'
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
            <p className="whitespace-pre-wrap">{message.content}</p>
            {message.source && (
              <div className="mt-3 border-t border-slate-200 pt-2 text-xs text-slate-500">
                <p>
                  Source: {message.source.record_type}, {message.source.start_date} to{' '}
                  {message.source.end_date}; {message.source.sales_line_count} sales lines,{' '}
                  {message.source.currency}.
                </p>
                {message.source.domains && message.source.domains.length > 0 && (
                  <p className="mt-1">Grounded domains: {message.source.domains.join(', ')}</p>
                )}
              </div>
            )}
          </article>
        ))}
        {sending && (
          <p className="text-sm text-slate-500" role="status">
            Checking authorized restaurant data...
          </p>
        )}
      </div>

      {error && (
        <p className="rounded-lg bg-red-50 p-4 text-sm text-red-800" role="alert">
          {error}
        </p>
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
