import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import {
  createRestaurant,
  deleteRestaurant,
  getRestaurant,
  getRestaurants,
  updateRestaurant,
} from '../../api/restaurantApi'
import type { Restaurant } from '../../api/types'
import { AuthContext, type AuthContextValue } from '../auth/AuthContext'

vi.mock('../../api/restaurantApi', () => ({
  getRestaurants: vi.fn(),
  getRestaurant: vi.fn(),
  createRestaurant: vi.fn(),
  updateRestaurant: vi.fn(),
  deleteRestaurant: vi.fn(),
}))

vi.mock('../../api/branchApi', () => ({
  getBranches: vi.fn(),
  getBranch: vi.fn(),
  createBranch: vi.fn(),
  updateBranch: vi.fn(),
}))

const ownerAuth: AuthContextValue = {
  token: 'test-token',
  user: { id: 'user-1', email: 'owner@example.com' },
  acceptToken: vi.fn(),
  signOut: vi.fn(),
}

const sampleRestaurants: Restaurant[] = [
  {
    id: 'rest-1',
    name: 'Northstar Bistro',
    timezone: 'America/New_York',
    currency: 'USD',
    role: 'owner',
    created_at: '2026-01-01T10:00:00Z',
    updated_at: '2026-01-10T12:00:00Z',
  },
  {
    id: 'rest-2',
    name: 'Harbor Kitchen',
    timezone: 'Europe/London',
    currency: 'GBP',
    role: 'manager',
    created_at: '2026-01-02T10:00:00Z',
    updated_at: null,
  },
  {
    id: 'rest-3',
    name: 'Spice Garden',
    timezone: 'Asia/Kolkata',
    currency: 'INR',
    role: 'analyst',
    created_at: '2026-01-03T10:00:00Z',
    updated_at: null,
  },
]

function makeAxiosError(status: number, detail: string) {
  return new axios.AxiosError(
    detail,
    'ERR_BAD_REQUEST',
    undefined,
    undefined,
    {
      status,
      statusText: 'Error',
      headers: new AxiosHeaders(),
      config: { headers: new AxiosHeaders() },
      data: { detail },
    },
  )
}

function renderWorkspaceRoute(path: string, authValue: AuthContextValue = ownerAuth) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={authValue}>
        <ApplicationRoutes />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.mocked(getRestaurants).mockResolvedValue(sampleRestaurants)
  vi.mocked(getBranches).mockResolvedValue([])
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it('shows loading, error, and empty onboarding states when loading restaurants', async () => {
  vi.mocked(getRestaurants).mockRejectedValueOnce(makeAxiosError(500, 'Database unavailable.'))
  renderWorkspaceRoute('/restaurants')

  expect(screen.getByRole('status').textContent).toContain('Loading your restaurants...')
  expect((await screen.findByRole('alert')).textContent).toContain('Database unavailable.')

  vi.mocked(getRestaurants).mockResolvedValueOnce([])
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))

  expect(await screen.findByRole('heading', { name: 'Add your restaurant' })).toBeTruthy()
})

it('supports searching, role filtering, and pagination on the restaurant listing', async () => {
  const twelveRestaurants: Restaurant[] = Array.from({ length: 12 }, (_, index) => ({
    id: `rest-${index + 1}`,
    name: `Bistro ${String(index + 1).padStart(2, '0')}`,
    timezone: index % 2 === 0 ? 'UTC' : 'Europe/London',
    currency: index % 2 === 0 ? 'USD' : 'GBP',
    role: index === 11 ? 'analyst' : 'owner',
    created_at: '2026-01-01T10:00:00Z',
    updated_at: null,
  }))
  vi.mocked(getRestaurants).mockResolvedValue(twelveRestaurants)

  renderWorkspaceRoute('/restaurants')

  expect(await screen.findByRole('link', { name: 'Bistro 01' })).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Bistro 11' })).toBeNull()
  expect(screen.getByText('Page 1 of 2')).toBeTruthy()

  fireEvent.click(screen.getByRole('button', { name: 'Next page' }))
  expect(screen.getByRole('link', { name: 'Bistro 11' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Bistro 12' })).toBeTruthy()

  fireEvent.change(screen.getByLabelText('Role', { exact: true }), {
    target: { value: 'analyst' },
  })
  expect(screen.getByRole('link', { name: 'Bistro 12' })).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Bistro 11' })).toBeNull()

  fireEvent.change(screen.getByRole('searchbox', { name: 'Search restaurants' }), {
    target: { value: 'nonexistent' },
  })
  expect(screen.getByRole('heading', { name: 'No matching restaurants' })).toBeTruthy()

  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  expect(screen.getByRole('link', { name: 'Bistro 01' })).toBeTruthy()
})

it('validates fields, prevents duplicate submits, displays API errors, and refreshes after creating a restaurant', async () => {
  const user = userEvent.setup()
  const createdRestaurant: Restaurant = {
    id: 'rest-4',
    name: 'Cedar Grill',
    timezone: 'America/Chicago',
    currency: 'USD',
    role: 'owner',
    created_at: '2026-02-01T10:00:00Z',
    updated_at: null,
  }

  let resolveCreate: ((value: Restaurant) => void) | undefined
  vi.mocked(createRestaurant).mockImplementationOnce(
    () =>
      new Promise<Restaurant>((resolve) => {
        resolveCreate = resolve
      }),
  )

  renderWorkspaceRoute('/restaurants')
  expect(await screen.findByRole('link', { name: 'Northstar Bistro' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Add restaurant' }))
  const dialog = screen.getByRole('dialog', { name: 'Add restaurant' })

  await user.clear(within(dialog).getByLabelText('IANA timezone'))
  await user.type(within(dialog).getByLabelText('IANA timezone'), 'Invalid/Zone')
  await user.clear(within(dialog).getByLabelText('Currency code'))
  await user.type(within(dialog).getByLabelText('Currency code'), 'US')
  await user.click(within(dialog).getByRole('button', { name: 'Create restaurant' }))

  expect(within(dialog).getByText('Enter a restaurant name.')).toBeTruthy()
  expect(
    within(dialog).getByText(
      'Enter a valid IANA timezone (for example, America/New_York or UTC).',
    ),
  ).toBeTruthy()
  expect(
    within(dialog).getByText('Enter a 3-letter ISO currency code (for example, USD).'),
  ).toBeTruthy()
  expect(createRestaurant).not.toHaveBeenCalled()

  await user.type(within(dialog).getByLabelText('Restaurant name'), 'Cedar Grill')
  await user.clear(within(dialog).getByLabelText('IANA timezone'))
  await user.type(within(dialog).getByLabelText('IANA timezone'), 'America/Chicago')
  await user.clear(within(dialog).getByLabelText('Currency code'))
  await user.type(within(dialog).getByLabelText('Currency code'), 'usd')

  const submitButton = within(dialog).getByRole('button', { name: 'Create restaurant' })
  await user.click(submitButton)

  await waitFor(() => {
    expect(within(dialog).getByRole('button', { name: 'Saving...' }).hasAttribute('disabled')).toBe(
      true,
    )
  })
  expect(createRestaurant).toHaveBeenCalledTimes(1)
  expect(createRestaurant).toHaveBeenCalledWith({
    name: 'Cedar Grill',
    timezone: 'America/Chicago',
    currency: 'USD',
  })

  vi.mocked(getRestaurants).mockResolvedValue([...sampleRestaurants, createdRestaurant])
  resolveCreate?.(createdRestaurant)

  expect(await screen.findByText('Created "Cedar Grill".')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Cedar Grill' })).toBeTruthy()
})

it('shows API error inside modal when restaurant creation fails', async () => {
  const user = userEvent.setup()
  vi.mocked(createRestaurant).mockRejectedValueOnce(
    makeAxiosError(401, 'The access token is invalid or expired.'),
  )

  renderWorkspaceRoute('/restaurants')
  expect(await screen.findByRole('link', { name: 'Northstar Bistro' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Add restaurant' }))
  const dialog = screen.getByRole('dialog', { name: 'Add restaurant' })

  await user.type(within(dialog).getByLabelText('Restaurant name'), 'Sunset Cafe')
  await user.click(within(dialog).getByRole('button', { name: 'Create restaurant' }))

  expect((await within(dialog).findByRole('alert')).textContent).toContain(
    'The access token is invalid or expired.',
  )
})

it('loads restaurant details, allows owner edits, and navigates to branches', async () => {
  const user = userEvent.setup()
  const updatedRestaurant: Restaurant = {
    ...sampleRestaurants[0],
    name: 'Northstar Kitchen',
    timezone: 'Europe/Paris',
    currency: 'EUR',
    updated_at: '2026-02-02T14:00:00Z',
  }
  vi.mocked(getRestaurant).mockResolvedValueOnce(sampleRestaurants[0])
  vi.mocked(updateRestaurant).mockResolvedValueOnce(updatedRestaurant)

  renderWorkspaceRoute('/restaurants/rest-1')

  expect(await screen.findByRole('heading', { name: 'Northstar Bistro' })).toBeTruthy()
  expect(screen.getByText('rest-1')).toBeTruthy()
  expect(getRestaurant).toHaveBeenCalledWith('rest-1')

  await user.click(screen.getByRole('button', { name: 'Edit restaurant' }))
  const dialog = screen.getByRole('dialog', { name: 'Edit restaurant' })

  // Unchanged submit prompts user without calling API
  await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))
  expect(within(dialog).getByRole('alert').textContent).toContain(
    'Make at least one change before saving.',
  )
  expect(updateRestaurant).not.toHaveBeenCalled()

  await user.clear(within(dialog).getByLabelText('Restaurant name'))
  await user.type(within(dialog).getByLabelText('Restaurant name'), 'Northstar Kitchen')
  await user.clear(within(dialog).getByLabelText('IANA timezone'))
  await user.type(within(dialog).getByLabelText('IANA timezone'), 'Europe/Paris')
  await user.clear(within(dialog).getByLabelText('Currency code'))
  await user.type(within(dialog).getByLabelText('Currency code'), 'eur')

  vi.mocked(getRestaurants).mockResolvedValue([updatedRestaurant, ...sampleRestaurants.slice(1)])
  await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

  expect(updateRestaurant).toHaveBeenCalledWith('rest-1', {
    name: 'Northstar Kitchen',
    timezone: 'Europe/Paris',
    currency: 'EUR',
  })
  expect(await screen.findByRole('heading', { name: 'Northstar Kitchen' })).toBeTruthy()
  expect(screen.getByText('Updated "Northstar Kitchen".')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Manage branches' }))
  expect(await screen.findByRole('heading', { name: 'Branches', level: 2 })).toBeTruthy()
})

it('restricts editing on non-owner restaurants and handles unauthorized/cross-tenant 404 details', async () => {
  vi.mocked(getRestaurant).mockResolvedValueOnce(sampleRestaurants[2])
  renderWorkspaceRoute('/restaurants/rest-3')

  expect(await screen.findByRole('heading', { name: 'Spice Garden' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Edit restaurant' })).toBeNull()
  expect(screen.getByText(/Only restaurant owners can edit restaurant settings/i)).toBeTruthy()

  cleanup()
  vi.mocked(getRestaurant).mockRejectedValueOnce(makeAxiosError(404, 'Restaurant was not found.'))
  renderWorkspaceRoute('/restaurants/other-tenant-id')

  expect(await screen.findByRole('heading', { name: 'Unable to load restaurant details' })).toBeTruthy()
  expect(screen.getByText('Restaurant was not found.')).toBeTruthy()
})

it('allows owner to delete a restaurant after confirmation and switches workspace cleanly', async () => {
  const user = userEvent.setup()
  vi.mocked(deleteRestaurant).mockResolvedValueOnce()

  renderWorkspaceRoute('/restaurants')
  expect(await screen.findByRole('link', { name: 'Northstar Bistro' })).toBeTruthy()

  // Non-owner restaurants do not expose Delete
  expect(screen.queryByRole('button', { name: 'Delete Harbor Kitchen' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Delete Spice Garden' })).toBeNull()

  await user.click(screen.getByRole('button', { name: 'Delete Northstar Bistro' }))
  const dialog = screen.getByRole('dialog', { name: 'Delete restaurant' })
  expect(within(dialog).getByText(/Permanently delete "Northstar Bistro"/)).toBeTruthy()

  const remainingWithSecondOwner: Restaurant[] = [
    ...sampleRestaurants.slice(1),
    {
      id: 'rest-4',
      name: 'Ember Owner Kitchen',
      timezone: 'Asia/Kolkata',
      currency: 'INR',
      role: 'owner',
      created_at: '2026-01-04T10:00:00Z',
      updated_at: null,
    },
  ]
  vi.mocked(getRestaurants).mockResolvedValueOnce(remainingWithSecondOwner)
  await user.click(within(dialog).getByRole('button', { name: 'Delete restaurant' }))

  await waitFor(() => {
    expect(deleteRestaurant).toHaveBeenCalledWith('rest-1')
  })
  expect(await screen.findByText('Deleted "Northstar Bistro".')).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Northstar Bistro' })).toBeNull()
  expect(screen.getByRole('link', { name: 'Ember Owner Kitchen' })).toBeTruthy()
})
