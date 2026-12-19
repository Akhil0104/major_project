import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { createBranch, getBranch, getBranches, updateBranch } from '../../api/branchApi'
import { getRestaurant, getRestaurants } from '../../api/restaurantApi'
import type { Branch, Restaurant } from '../../api/types'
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
    updated_at: null,
  },
  {
    id: 'rest-2',
    name: 'Harbor Kitchen',
    timezone: 'Europe/London',
    currency: 'GBP',
    role: 'analyst',
    created_at: '2026-01-02T10:00:00Z',
    updated_at: null,
  },
]

const sampleBranchesRest1: Branch[] = [
  {
    id: 'branch-1',
    restaurant_id: 'rest-1',
    name: 'Downtown Flagship',
    timezone: 'America/New_York',
    address: '100 Main St',
    phone: '+1-555-0100',
    is_active: true,
    created_at: '2026-01-05T10:00:00Z',
    updated_at: '2026-01-06T12:00:00Z',
  },
  {
    id: 'branch-2',
    restaurant_id: 'rest-1',
    name: 'Airport Kiosk',
    timezone: null,
    address: 'Terminal B',
    phone: null,
    is_active: false,
    created_at: '2026-01-07T10:00:00Z',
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
  vi.mocked(getBranches).mockResolvedValue(sampleBranchesRest1)
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.clearAllMocks()
})

it('shows loading, empty, and error states on the branch listing page', async () => {
  let resolveBranches: ((items: Branch[]) => void) | undefined
  vi.mocked(getBranches).mockImplementationOnce(
    () =>
      new Promise<Branch[]>((resolve) => {
        resolveBranches = resolve
      }),
  )

  renderWorkspaceRoute('/branches')
  const main = screen.getByRole('main')
  expect(await within(main).findByText('Loading branches...')).toBeTruthy()

  resolveBranches?.([])
  expect(await screen.findByRole('heading', { name: 'No branches yet' })).toBeTruthy()

  vi.mocked(getBranches).mockRejectedValueOnce(makeAxiosError(500, 'Could not load branches.'))
  fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Could not load branches.')
})

it('renders branch listing with search, status filtering, and TopNavigation selection', async () => {
  const twoActiveBranches: Branch[] = [
    sampleBranchesRest1[0],
    { ...sampleBranchesRest1[1], is_active: true },
  ]
  vi.mocked(getBranches).mockResolvedValue(twoActiveBranches)

  renderWorkspaceRoute('/branches')

  expect(await screen.findByRole('link', { name: 'Downtown Flagship' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Airport Kiosk' })).toBeTruthy()
  expect(screen.getByText('100 Main St')).toBeTruthy()
  expect(screen.getByText('+1-555-0100')).toBeTruthy()

  // TopNavigation branch selector reflects active branches and allows selection
  const branchSelect = screen.getByLabelText('Branch', { exact: true }) as HTMLSelectElement
  expect(branchSelect.hasAttribute('disabled')).toBe(false)
  fireEvent.change(branchSelect, { target: { value: 'branch-2' } })
  expect(branchSelect.value).toBe('branch-2')

  // Switching restaurant resets branch selection and loads new restaurant's branches
  vi.mocked(getBranches).mockResolvedValueOnce([
    {
      id: 'branch-r2',
      restaurant_id: 'rest-2',
      name: 'London Pier',
      timezone: null,
      address: null,
      phone: null,
      is_active: true,
      created_at: '2026-01-08T10:00:00Z',
      updated_at: null,
    },
  ])
  fireEvent.change(screen.getByLabelText('Restaurant', { exact: true }), {
    target: { value: 'rest-2' },
  })

  await waitFor(() => {
    expect((screen.getByLabelText('Branch', { exact: true }) as HTMLSelectElement).value).toBe(
      'branch-r2',
    )
  })
  // Analyst role on rest-2 hides Add branch action
  expect(screen.queryByRole('button', { name: 'Add branch' })).toBeNull()
})

it('filters branches by search query and active/inactive status', async () => {
  renderWorkspaceRoute('/branches')
  expect(await screen.findByRole('link', { name: 'Downtown Flagship' })).toBeTruthy()

  fireEvent.change(screen.getByLabelText('Status', { exact: true }), {
    target: { value: 'inactive' },
  })
  expect(screen.queryByRole('link', { name: 'Downtown Flagship' })).toBeNull()
  expect(screen.getByRole('link', { name: 'Airport Kiosk' })).toBeTruthy()

  fireEvent.change(screen.getByRole('searchbox', { name: 'Search branches' }), {
    target: { value: 'missing' },
  })
  expect(screen.getByRole('heading', { name: 'No matching branches' })).toBeTruthy()

  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  expect(screen.getByRole('link', { name: 'Downtown Flagship' })).toBeTruthy()
})

it('validates branch creation form, prevents duplicate submits, handles API 409, and refreshes', async () => {
  const user = userEvent.setup()
  const createdBranch: Branch = {
    id: 'branch-3',
    restaurant_id: 'rest-1',
    name: 'Midtown Express',
    timezone: 'America/New_York',
    address: '500 5th Ave',
    phone: '+1-555-0300',
    is_active: true,
    created_at: '2026-02-01T10:00:00Z',
    updated_at: null,
  }

  vi.mocked(createBranch)
    .mockRejectedValueOnce(makeAxiosError(409, 'A branch with this name already exists.'))
    .mockImplementationOnce(
      () =>
        new Promise<Branch>((resolve) => {
          setTimeout(() => resolve(createdBranch), 20)
        }),
    )

  renderWorkspaceRoute('/branches')
  expect(await screen.findByRole('link', { name: 'Downtown Flagship' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Add branch' }))
  const dialog = screen.getByRole('dialog', { name: 'Add branch' })

  await user.type(within(dialog).getByLabelText('IANA timezone (optional)'), 'Invalid/Zone')
  await user.click(within(dialog).getByRole('button', { name: 'Create branch' }))

  expect(within(dialog).getByText('Enter a branch name.')).toBeTruthy()
  expect(
    within(dialog).getByText(
      'Enter a valid IANA timezone (for example, America/New_York or UTC).',
    ),
  ).toBeTruthy()
  expect(createBranch).not.toHaveBeenCalled()

  await user.type(within(dialog).getByLabelText('Branch name *'), 'Downtown Flagship')
  await user.clear(within(dialog).getByLabelText('IANA timezone (optional)'))
  await user.click(within(dialog).getByRole('button', { name: 'Create branch' }))

  expect((await within(dialog).findByRole('alert')).textContent).toContain(
    'A branch with this name already exists.',
  )

  await user.clear(within(dialog).getByLabelText('Branch name *'))
  await user.type(within(dialog).getByLabelText('Branch name *'), 'Midtown Express')
  await user.type(within(dialog).getByLabelText('IANA timezone (optional)'), 'America/New_York')
  await user.type(within(dialog).getByLabelText('Address (optional)'), '500 5th Ave')
  await user.type(within(dialog).getByLabelText('Phone (optional)'), '+1-555-0300')

  vi.mocked(getBranches).mockResolvedValue([...sampleBranchesRest1, createdBranch])
  await user.click(within(dialog).getByRole('button', { name: 'Create branch' }))

  expect(createBranch).toHaveBeenLastCalledWith('rest-1', {
    name: 'Midtown Express',
    timezone: 'America/New_York',
    address: '500 5th Ave',
    phone: '+1-555-0300',
  })
  expect(await screen.findByText('Created branch "Midtown Express".')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Midtown Express' })).toBeTruthy()
})

it('edits and toggles branch activation from BranchesPage and BranchDetailPage', async () => {
  const user = userEvent.setup()
  const updatedBranch: Branch = {
    ...sampleBranchesRest1[0],
    name: 'Downtown Updated',
    timezone: null,
    address: '200 Market St',
    updated_at: '2026-02-02T12:00:00Z',
  }
  const deactivatedBranch: Branch = {
    ...updatedBranch,
    is_active: false,
  }

  vi.mocked(getBranch).mockResolvedValueOnce(sampleBranchesRest1[0])
  vi.mocked(updateBranch)
    .mockResolvedValueOnce(updatedBranch)
    .mockResolvedValueOnce(deactivatedBranch)

  renderWorkspaceRoute('/branches/branch-1')
  expect(await screen.findByRole('heading', { name: 'Downtown Flagship' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Back to Northstar Bistro' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Edit branch' }))
  const dialog = screen.getByRole('dialog', { name: 'Edit branch' })

  await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))
  expect(within(dialog).getByRole('alert').textContent).toContain(
    'Make at least one change before saving.',
  )

  await user.clear(within(dialog).getByLabelText('Branch name *'))
  await user.type(within(dialog).getByLabelText('Branch name *'), 'Downtown Updated')
  await user.clear(within(dialog).getByLabelText('IANA timezone (optional)'))
  await user.clear(within(dialog).getByLabelText('Address (optional)'))
  await user.type(within(dialog).getByLabelText('Address (optional)'), '200 Market St')

  vi.mocked(getBranches).mockResolvedValue([updatedBranch, sampleBranchesRest1[1]])
  await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

  expect(updateBranch).toHaveBeenCalledWith('rest-1', 'branch-1', {
    name: 'Downtown Updated',
    timezone: null,
    address: '200 Market St',
  })
  expect(await screen.findByRole('heading', { name: 'Downtown Updated' })).toBeTruthy()

  // Deactivate with confirmation dialog
  await user.click(screen.getByRole('button', { name: 'Deactivate' }))
  const confirmDialog = screen.getByRole('dialog', { name: 'Deactivate branch?' })
  vi.mocked(getBranches).mockResolvedValue([deactivatedBranch, sampleBranchesRest1[1]])
  await user.click(within(confirmDialog).getByRole('button', { name: 'Deactivate branch' }))

  expect(updateBranch).toHaveBeenLastCalledWith('rest-1', 'branch-1', { is_active: false })
  expect(await screen.findByText('Deactivated branch "Downtown Updated".')).toBeTruthy()
  expect(screen.getByText('Inactive')).toBeTruthy()
})

it('handles unauthorized/cross-tenant 404 on BranchDetailPage', async () => {
  vi.mocked(getBranch).mockRejectedValueOnce(makeAxiosError(404, 'Branch was not found.'))
  renderWorkspaceRoute('/branches/other-tenant-branch')

  expect(await screen.findByRole('heading', { name: 'Unable to load branch details' })).toBeTruthy()
  expect(screen.getByText('Branch was not found.')).toBeTruthy()
})

it('integrates branch listing, creation, and navigation on RestaurantDetailPage', async () => {
  const user = userEvent.setup()
  vi.mocked(getRestaurant).mockResolvedValueOnce(sampleRestaurants[0])
  vi.mocked(getBranches).mockResolvedValue(sampleBranchesRest1)
  vi.mocked(getBranch).mockResolvedValueOnce(sampleBranchesRest1[0])

  renderWorkspaceRoute('/restaurants/rest-1')

  expect(await screen.findByRole('heading', { name: 'Northstar Bistro' })).toBeTruthy()
  const main = screen.getByRole('main')
  expect(await within(main).findByText('Downtown Flagship')).toBeTruthy()
  expect(within(main).getByText('Airport Kiosk')).toBeTruthy()

  const branchesSection = within(main)
    .getByText('Operating locations linked to Northstar Bistro')
    .closest('article')!
  await user.click(within(branchesSection).getAllByRole('button', { name: 'Details' })[0])

  expect(await screen.findByRole('heading', { name: 'Downtown Flagship' })).toBeTruthy()
  expect(getBranch).toHaveBeenCalledWith('rest-1', 'branch-1')
})
