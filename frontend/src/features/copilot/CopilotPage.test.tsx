import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter, useNavigate } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import { askCopilot, askCopilotInsights } from '../../api/intelligenceApi'
import { getRestaurants } from '../../api/restaurantApi'
import type { Branch, CopilotResponse, Restaurant } from '../../api/types'
import { AuthContext, type AuthContextValue } from '../auth/AuthContext'

vi.mock('../../api/restaurantApi', () => ({
  getRestaurants: vi.fn(),
  getRestaurant: vi.fn(),
  createRestaurant: vi.fn(),
  updateRestaurant: vi.fn(),
}))

vi.mock('../../api/branchApi', () => ({
  getBranches: vi.fn(),
  getBranch: vi.fn(),
  createBranch: vi.fn(),
  updateBranch: vi.fn(),
}))

vi.mock('../../api/intelligenceApi', () => ({
  askCopilot: vi.fn(),
  askCopilotInsights: vi.fn(),
  getIntelligenceRadar: vi.fn(),
  getRecommendations: vi.fn(),
  createWasteRecord: vi.fn(),
  createWasteObservation: vi.fn(),
  getPreparationSuggestions: vi.fn(),
  getWasteRecords: vi.fn(),
  getWasteSummary: vi.fn(),
  getIngredients: vi.fn(),
  createIngredient: vi.fn(),
  getDemandForecast: vi.fn(),
  getMenuProfitability: vi.fn(),
  getIngredientPlan: vi.fn(),
  getLatestForecast: vi.fn(),
  runDemandForecast: vi.fn(),
  getMlAnomalies: vi.fn(),
  updateMlAnomalyStatus: vi.fn(),
}))

const ownerAuth: AuthContextValue = {
  token: 'test-token',
  user: { id: 'user-1', email: 'owner@example.com' },
  acceptToken: vi.fn(),
  signOut: vi.fn(),
}

const ownerRestaurant: Restaurant = {
  id: 'rest-1',
  name: 'Northstar Bistro',
  timezone: 'UTC',
  currency: 'USD',
  role: 'owner',
}

const analystRestaurant: Restaurant = {
  ...ownerRestaurant,
  role: 'analyst',
}

const branches: Branch[] = [
  {
    id: 'branch-1',
    restaurant_id: 'rest-1',
    name: 'Downtown',
    timezone: 'UTC',
    address: null,
    phone: null,
    is_active: true,
    created_at: '2026-01-01T10:00:00Z',
    updated_at: '2026-01-01T10:00:00Z',
  },
]

const sampleAnswer: CopilotResponse = {
  answer: 'Downtown revenue was USD 600.00 across 15 sales lines.',
  restaurant_id: 'rest-1',
  source: {
    record_type: 'sales_lines',
    start_date: '2026-12-09',
    end_date: '2026-12-15',
    currency: 'USD',
    sales_line_count: 15,
    branch_id: 'branch-1',
    domains: ['sales', 'inventory', 'expenses'],
  },
}

function makeAxiosError(statusCode: number, detail: string) {
  return new axios.AxiosError(
    detail,
    'ERR_BAD_REQUEST',
    undefined,
    undefined,
    {
      status: statusCode,
      statusText: 'Error',
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: { detail },
    },
  )
}

function RouteNavHelper() {
  const navigate = useNavigate()
  return (
    <button onClick={() => navigate('/sales')} type="button">
      GoToSalesForTest
    </button>
  )
}

function renderAuthenticatedRoute(initialPath = '/inventory') {
  return render(
    <AuthContext.Provider value={ownerAuth}>
      <MemoryRouter initialEntries={[initialPath]}>
        <RouteNavHelper />
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

beforeEach(() => {
  localStorage.setItem('bizmind.active_restaurant_id', 'rest-1')
  sessionStorage.clear()
  vi.mocked(getRestaurants).mockResolvedValue([ownerRestaurant])
  vi.mocked(getBranches).mockResolvedValue(branches)
  vi.mocked(askCopilot).mockResolvedValue(sampleAnswer)
  vi.mocked(askCopilotInsights).mockResolvedValue({
    ...sampleAnswer,
    answer: 'Deterministic inventory & sales summary: 1 low-stock alert.',
  })
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  sessionStorage.clear()
  vi.clearAllMocks()
})

it('removes AI Copilot from Sidebar and opens floating assistant with context-aware prompts & history across routes', async () => {
  const user = userEvent.setup()
  renderAuthenticatedRoute('/inventory')

  const trigger = await screen.findByRole('button', { name: 'Ask BizMind AI' })
  expect(trigger).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'AI Copilot' })).toBeNull()

  await user.click(trigger)
  expect(screen.getByRole('dialog', { name: 'BizMind AI Assistant' })).toBeTruthy()
  expect(screen.getByText('Suggested for Inventory')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Which ingredients are running low?' }))
  expect(await screen.findByText(sampleAnswer.answer)).toBeTruthy()

  // Navigate to Sales Management and confirm conversation history persists
  await user.click(screen.getByRole('button', { name: 'GoToSalesForTest' }))
  expect(screen.getByText(sampleAnswer.answer)).toBeTruthy()

  await user.type(screen.getByLabelText('Ask BizMind AI'), 'Compare with monthly revenue')
  await user.click(screen.getByRole('button', { name: 'Send question' }))

  await waitFor(() => {
    expect(askCopilot).toHaveBeenLastCalledWith(
      'rest-1',
      expect.objectContaining({
        question: 'Compare with monthly revenue',
        branch_id: 'branch-1',
        current_page: 'Sales Management',
        history: [
          { role: 'user', content: 'Which ingredients are running low?' },
          { role: 'assistant', content: sampleAnswer.answer },
        ],
      }),
    )
  })
})

it('falls back to deterministic insights on 503 and offers retry + deterministic summary on 502', async () => {
  const user = userEvent.setup()
  vi.mocked(askCopilot).mockRejectedValueOnce(
    makeAxiosError(503, 'The copilot LLM provider is not configured.'),
  )
  renderAuthenticatedRoute('/inventory')

  await user.click(await screen.findByRole('button', { name: 'Ask BizMind AI' }))
  await user.click(screen.getByRole('button', { name: 'Which ingredients are running low?' }))

  expect(
    await screen.findByText('Deterministic inventory & sales summary: 1 low-stock alert.'),
  ).toBeTruthy()
  expect(screen.getByText('Deterministic DB fallback')).toBeTruthy()

  // Next request returns 502 -> automatically falls back to deterministic summary while surfacing notice & Retry
  vi.mocked(askCopilot).mockRejectedValueOnce(
    makeAxiosError(502, 'The copilot could not reach its configured LLM provider.'),
  )
  await user.type(screen.getByLabelText('Ask BizMind AI'), 'Check waste')
  await user.click(screen.getByRole('button', { name: 'Send question' }))

  expect(
    await screen.findByText(/The copilot could not reach its configured LLM provider\./),
  ).toBeTruthy()
  expect(
    await screen.findAllByText('Deterministic inventory & sales summary: 1 low-stock alert.'),
  ).toHaveLength(2)
  expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy()
})

it('respects analyst role in floating assistant suggestions and supports minimize/clear/close', async () => {
  const user = userEvent.setup()
  vi.mocked(getRestaurants).mockResolvedValue([analystRestaurant])
  renderAuthenticatedRoute('/analytics')

  await user.click(await screen.findByRole('button', { name: 'Ask BizMind AI' }))
  expect(screen.getAllByText('ANALYST').length).toBeGreaterThan(0)
  expect(screen.getByText('Suggested for Analytics')).toBeTruthy()
  expect(
    screen.getByRole('button', { name: 'Which menu items have high volume but low margin?' }),
  ).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Minimize assistant' }))
  expect(screen.queryByLabelText('Ask BizMind AI')).toBeNull()

  await user.click(screen.getByRole('button', { name: 'Close assistant' }))
  expect(screen.getByRole('button', { name: 'Ask BizMind AI' })).toBeTruthy()
})

it('renders clickable route redirect pills and in-app markdown links scoped by role', async () => {
  const user = userEvent.setup()
  vi.mocked(getRestaurants).mockResolvedValue([analystRestaurant])
  vi.mocked(askCopilot).mockResolvedValueOnce({
    ...sampleAnswer,
    answer: 'Review stock in [Open Inventory Link](/inventory).',
    actions: [
      { label: 'Open Analytics', path: '/analytics' },
      { label: 'Owner Settings', path: '/settings' },
    ],
    faq_sources: ['Inventory Balances'],
  })
  renderAuthenticatedRoute('/inventory')

  await user.click(await screen.findByRole('button', { name: 'Ask BizMind AI' }))
  await user.click(screen.getByRole('button', { name: 'Summarize inventory-related risks.' }))

  expect(await screen.findByRole('button', { name: 'Open Analytics' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Owner Settings' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Open Inventory Link' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Open Analytics' }))
  await waitFor(() => {
    expect(screen.getByRole('heading', { name: 'Analytics' })).toBeTruthy()
  })
})
