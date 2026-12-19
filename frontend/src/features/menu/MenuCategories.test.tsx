import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import Workspace from '../workspace/Workspace'
import MenuCategoriesPage from './MenuCategoriesPage'
import { getBranches } from '../../api/branchApi'
import {
  createMenuCategory,
  getMenuCategories,
  updateMenuCategory,
} from '../../api/menuCategoryApi'
import { getRestaurants } from '../../api/restaurantApi'
import type { MenuCategory, Restaurant } from '../../api/types'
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

vi.mock('../../api/menuCategoryApi', () => ({
  getMenuCategories: vi.fn(),
  getMenuCategory: vi.fn(),
  createMenuCategory: vi.fn(),
  updateMenuCategory: vi.fn(),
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
    timezone: 'UTC',
    currency: 'USD',
    role: 'owner',
    created_at: '2026-01-01T10:00:00Z',
    updated_at: null,
  },
  {
    id: 'rest-2',
    name: 'Harbor Kitchen',
    timezone: 'UTC',
    currency: 'USD',
    role: 'analyst',
    created_at: '2026-01-02T10:00:00Z',
    updated_at: null,
  },
]

const sampleCategories: MenuCategory[] = [
  {
    id: 'cat-2',
    restaurant_id: 'rest-1',
    name: 'Mains',
    description: 'Hot entrees',
    display_order: 20,
    is_active: true,
    created_at: '2026-01-05T10:00:00Z',
    updated_at: null,
  },
  {
    id: 'cat-1',
    restaurant_id: 'rest-1',
    name: 'Starters',
    description: 'Soups and salads',
    display_order: 10,
    is_active: true,
    created_at: '2026-01-05T10:00:00Z',
    updated_at: null,
  },
  {
    id: 'cat-3',
    restaurant_id: 'rest-1',
    name: 'Seasonal',
    description: 'Archived specials',
    display_order: 30,
    is_active: false,
    created_at: '2026-01-05T10:00:00Z',
    updated_at: '2026-01-10T10:00:00Z',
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

function renderCategoriesRoute() {
  return render(
    <MemoryRouter initialEntries={['/menu-categories']}>
      <AuthContext.Provider value={ownerAuth}>
        <Routes>
          <Route element={<Workspace />}>
            <Route path="menu-categories" element={<MenuCategoriesPage />} />
          </Route>
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.mocked(getRestaurants).mockResolvedValue(sampleRestaurants)
  vi.mocked(getBranches).mockResolvedValue([])
  vi.mocked(getMenuCategories).mockResolvedValue(sampleCategories)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it('shows loading, empty, and error states for menu categories', async () => {
  let resolveCategories: ((items: MenuCategory[]) => void) | undefined
  vi.mocked(getMenuCategories).mockImplementationOnce(
    () =>
      new Promise<MenuCategory[]>((resolve) => {
        resolveCategories = resolve
      }),
  )

  renderCategoriesRoute()
  expect(await screen.findByText('Loading menu categories...')).toBeTruthy()
  await waitFor(() => {
    expect(resolveCategories).toBeTypeOf('function')
  })

  resolveCategories?.([])
  expect(await screen.findByRole('heading', { name: 'No categories yet' })).toBeTruthy()

  vi.mocked(getMenuCategories).mockRejectedValueOnce(
    makeAxiosError(500, 'Could not load categories.'),
  )
  fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Could not load categories.')
})

it('lists categories sorted by display_order and supports search, status filter, and sort toggle', async () => {
  renderCategoriesRoute()

  expect(await screen.findByText('Starters')).toBeTruthy()
  const rows = within(screen.getByRole('table')).getAllByRole('row').slice(1)
  expect(rows[0].textContent).toContain('Starters')
  expect(rows[1].textContent).toContain('Mains')
  expect(rows[2].textContent).toContain('Seasonal')

  // Reverse sort direction
  fireEvent.click(screen.getByRole('button', { name: 'Order: Ascending' }))
  const reversedRows = within(screen.getByRole('table')).getAllByRole('row').slice(1)
  expect(reversedRows[0].textContent).toContain('Seasonal')

  // Status filter
  fireEvent.change(screen.getByLabelText('Status', { exact: true }), {
    target: { value: 'inactive' },
  })
  expect(screen.getByText('Seasonal')).toBeTruthy()
  expect(screen.queryByText('Starters')).toBeNull()

  // Search filter + empty reset
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search categories' }), {
    target: { value: 'nonexistent' },
  })
  expect(screen.getByRole('heading', { name: 'No matching categories' })).toBeTruthy()

  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  expect(screen.getByText('Starters')).toBeTruthy()
})

it('validates category creation form, handles duplicate 409 error, and refreshes list', async () => {
  const user = userEvent.setup()
  const createdCategory: MenuCategory = {
    id: 'cat-4',
    restaurant_id: 'rest-1',
    name: 'Desserts',
    description: 'Cakes and gelato',
    display_order: 25,
    is_active: true,
    created_at: '2026-02-01T10:00:00Z',
    updated_at: null,
  }

  vi.mocked(createMenuCategory)
    .mockRejectedValueOnce(makeAxiosError(409, 'A menu category with this name already exists.'))
    .mockResolvedValueOnce(createdCategory)

  renderCategoriesRoute()
  expect(await screen.findByText('Starters')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Add category' }))
  const dialog = screen.getByRole('dialog', { name: 'Add category' })

  await user.clear(within(dialog).getByLabelText('Display order *'))
  await user.type(within(dialog).getByLabelText('Display order *'), '-2')
  await user.click(within(dialog).getByRole('button', { name: 'Create category' }))

  expect(within(dialog).getByText('Enter a category name.')).toBeTruthy()
  expect(
    within(dialog).getByText('Display order must be a whole number of 0 or greater.'),
  ).toBeTruthy()
  expect(createMenuCategory).not.toHaveBeenCalled()

  await user.type(within(dialog).getByLabelText('Category name *'), 'Starters')
  await user.clear(within(dialog).getByLabelText('Display order *'))
  await user.type(within(dialog).getByLabelText('Display order *'), '25')
  await user.click(within(dialog).getByRole('button', { name: 'Create category' }))

  expect((await within(dialog).findByRole('alert')).textContent).toContain(
    'A menu category with this name already exists.',
  )

  await user.clear(within(dialog).getByLabelText('Category name *'))
  await user.type(within(dialog).getByLabelText('Category name *'), 'Desserts')
  await user.type(within(dialog).getByLabelText('Description (optional)'), 'Cakes and gelato')

  vi.mocked(getMenuCategories).mockResolvedValue([...sampleCategories, createdCategory])
  await user.click(within(dialog).getByRole('button', { name: 'Create category' }))

  expect(createMenuCategory).toHaveBeenLastCalledWith('rest-1', {
    name: 'Desserts',
    description: 'Cakes and gelato',
    display_order: 25,
  })
  expect(await screen.findByText('Created category "Desserts".')).toBeTruthy()
  expect(screen.getByText('Desserts')).toBeTruthy()
})

it('edits category display_order and toggles active status with confirmation', async () => {
  const user = userEvent.setup()
  const updatedCategory: MenuCategory = {
    ...sampleCategories[0],
    name: 'Main Courses',
    display_order: 5,
    description: null,
    updated_at: '2026-02-02T12:00:00Z',
  }
  const deactivatedCategory: MenuCategory = {
    ...updatedCategory,
    is_active: false,
  }

  vi.mocked(updateMenuCategory)
    .mockResolvedValueOnce(updatedCategory)
    .mockResolvedValueOnce(deactivatedCategory)

  renderCategoriesRoute()
  expect(await screen.findByText('Mains')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Edit Mains' }))
  const dialog = screen.getByRole('dialog', { name: 'Edit category' })

  await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))
  expect(within(dialog).getByRole('alert').textContent).toContain(
    'Make at least one change before saving.',
  )

  await user.clear(within(dialog).getByLabelText('Category name *'))
  await user.type(within(dialog).getByLabelText('Category name *'), 'Main Courses')
  await user.clear(within(dialog).getByLabelText('Display order *'))
  await user.type(within(dialog).getByLabelText('Display order *'), '5')
  await user.clear(within(dialog).getByLabelText('Description (optional)'))

  vi.mocked(getMenuCategories).mockResolvedValue([
    updatedCategory,
    sampleCategories[1],
    sampleCategories[2],
  ])
  await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

  expect(updateMenuCategory).toHaveBeenCalledWith('rest-1', 'cat-2', {
    name: 'Main Courses',
    display_order: 5,
    description: null,
  })
  expect(await screen.findByText('Updated category "Main Courses".')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Deactivate Main Courses' }))
  const confirmDialog = screen.getByRole('dialog', { name: 'Deactivate category?' })
  vi.mocked(getMenuCategories).mockResolvedValue([
    deactivatedCategory,
    sampleCategories[1],
    sampleCategories[2],
  ])
  await user.click(within(confirmDialog).getByRole('button', { name: 'Deactivate category' }))

  expect(updateMenuCategory).toHaveBeenLastCalledWith('rest-1', 'cat-2', {
    is_active: false,
  })
  expect(await screen.findByText('Deactivated category "Main Courses".')).toBeTruthy()
})

it('enforces read-only view for analyst restaurant memberships', async () => {
  renderCategoriesRoute()
  expect(await screen.findByText('Starters')).toBeTruthy()

  vi.mocked(getMenuCategories).mockResolvedValueOnce([])
  fireEvent.change(screen.getByLabelText('Restaurant', { exact: true }), {
    target: { value: 'rest-2' },
  })

  expect(
    await screen.findByText(/Only restaurant owners and managers can manage menu categories/i),
  ).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Add category' })).toBeNull()
})
