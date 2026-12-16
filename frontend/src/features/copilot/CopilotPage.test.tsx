import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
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

function renderCopilot() {
  return render(
    <AuthContext.Provider value={ownerAuth}>
      <MemoryRouter initialEntries={['/copilot']}>
        <ApplicationRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

beforeEach(() => {
  localStorage.setItem('bizmind.active_restaurant_id', 'rest-1')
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
  vi.clearAllMocks()
})

it('sends branch-scoped questions with follow-up history and displays grounded domains', async () => {
  const user = userEvent.setup()
  renderCopilot()

  expect(
    await screen.findByRole('heading', { name: 'Restaurant intelligence copilot' }),
  ).toBeTruthy()

  const main = screen.getByRole('main')
  await within(main).findByRole('option', { name: 'Downtown' })
  await user.selectOptions(within(main).getByLabelText('Branch'), 'branch-1')
  await user.click(
    screen.getByRole('button', {
      name: 'What was my recorded sales revenue and branch comparison?',
    }),
  )

  expect(
    await screen.findByText('Downtown revenue was USD 600.00 across 15 sales lines.'),
  ).toBeTruthy()
  expect(screen.getByText('Grounded domains: sales, inventory, expenses')).toBeTruthy()

  await user.type(
    screen.getByLabelText('Ask about restaurant operations'),
    'How is inventory?',
  )
  await user.click(screen.getByRole('button', { name: 'Ask' }))

  await waitFor(() => {
    expect(askCopilot).toHaveBeenLastCalledWith(
      'rest-1',
      expect.objectContaining({
        question: 'How is inventory?',
        branch_id: 'branch-1',
        history: [
          {
            role: 'user',
            content: 'What was my recorded sales revenue and branch comparison?',
          },
          {
            role: 'assistant',
            content: 'Downtown revenue was USD 600.00 across 15 sales lines.',
          },
        ],
      }),
    )
  })
})

it('falls back to deterministic insights when LLM provider returns 503', async () => {
  const user = userEvent.setup()
  vi.mocked(askCopilot).mockRejectedValueOnce(
    makeAxiosError(503, 'The copilot LLM provider is not configured.'),
  )
  renderCopilot()

  expect(
    await screen.findByRole('heading', { name: 'Restaurant intelligence copilot' }),
  ).toBeTruthy()
  await user.click(
    screen.getByRole('button', {
      name: 'Which ingredients are low on stock or need reordering?',
    }),
  )

  expect(
    await screen.findByText('Deterministic inventory & sales summary: 1 low-stock alert.'),
  ).toBeTruthy()
  expect(screen.getByText('Deterministic grounded summary')).toBeTruthy()
})

it('renders API error when copilot request fails with 502', async () => {
  const user = userEvent.setup()
  vi.mocked(askCopilot).mockRejectedValueOnce(
    makeAxiosError(502, 'The copilot could not reach its configured LLM provider.'),
  )
  renderCopilot()

  expect(
    await screen.findByRole('heading', { name: 'Restaurant intelligence copilot' }),
  ).toBeTruthy()
  await user.type(screen.getByLabelText('Ask about restaurant operations'), 'Status?')
  await user.click(screen.getByRole('button', { name: 'Ask' }))

  expect(
    await screen.findByText('The copilot could not reach its configured LLM provider.'),
  ).toBeTruthy()
})
