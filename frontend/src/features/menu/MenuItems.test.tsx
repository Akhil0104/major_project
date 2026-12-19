import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import {
  getIngredientPlan,
  getIngredients,
  getMenuProfitability,
} from '../../api/intelligenceApi'
import { getMenuCategories } from '../../api/menuCategoryApi'
import {
  createMenuItemRecord,
  getMenuItem,
  getMenuItems,
  updateMenuItem,
} from '../../api/menuItemApi'
import { getRestaurants } from '../../api/restaurantApi'
import {
  getMenuItemRecipe,
} from '../../api/recipeApi'
import type {
  Ingredient,
  MenuCategory,
  MenuItem,
  MenuProfitability,
  RecipeDetail,
  Restaurant,
} from '../../api/types'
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

vi.mock('../../api/menuItemApi', () => ({
  getMenuItems: vi.fn(),
  getMenuItem: vi.fn(),
  createMenuItemRecord: vi.fn(),
  updateMenuItem: vi.fn(),
}))

vi.mock('../../api/recipeApi', () => ({
  getMenuItemRecipe: vi.fn(),
  updateMenuItemRecipe: vi.fn(),
  addRecipeIngredient: vi.fn(),
  updateRecipeIngredient: vi.fn(),
  deleteRecipeIngredient: vi.fn(),
  updateIngredient: vi.fn(),
  updateIngredientStock: vi.fn(),
}))

vi.mock('../../api/intelligenceApi', () => ({
  getIngredients: vi.fn(),
  createIngredient: vi.fn(),
  getMenuProfitability: vi.fn(),
  getIngredientPlan: vi.fn(),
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
]

const sampleCategories: MenuCategory[] = [
  {
    id: 'cat-1',
    restaurant_id: 'rest-1',
    name: 'Starters',
    description: 'Soups and salads',
    display_order: 1,
    is_active: true,
    created_at: '2026-01-05T10:00:00Z',
    updated_at: null,
  },
  {
    id: 'cat-2',
    restaurant_id: 'rest-1',
    name: 'Mains',
    description: 'Hot entrees',
    display_order: 2,
    is_active: true,
    created_at: '2026-01-05T10:00:00Z',
    updated_at: null,
  },
]

const sampleItems: MenuItem[] = [
  {
    id: 'item-1',
    restaurant_id: 'rest-1',
    category_id: 'cat-1',
    category_name: 'Starters',
    name: 'Tomato Soup',
    selling_price: '7.5000',
    recipe_line_count: 1,
    created_at: '2026-01-06T10:00:00Z',
    updated_at: null,
  },
  {
    id: 'item-2',
    restaurant_id: 'rest-1',
    category_id: null,
    category_name: null,
    name: 'Garlic Bread',
    selling_price: '4.2500',
    recipe_line_count: 0,
    created_at: '2026-01-07T10:00:00Z',
    updated_at: null,
  },
]

const sampleIngredients: Ingredient[] = [
  {
    id: 'ing-1',
    name: 'Tomatoes',
    unit: 'kg',
    unit_cost: '3.0000',
    current_stock: '10.0000',
  },
]

const emptyProfitability: MenuProfitability = {
  restaurant_id: 'rest-1',
  start_date: '2026-11-16',
  end_date: '2026-12-15',
  cost_basis: 'Current ingredient unit costs.',
  items: [],
}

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

function renderMenuRoute(path = '/menu') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={ownerAuth}>
        <ApplicationRoutes />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

const sampleRecipe: RecipeDetail = {
  id: 'recipe-1',
  restaurant_id: 'rest-1',
  menu_item_id: 'item-1',
  menu_item_name: 'Tomato Soup',
  selling_price: '7.5000',
  yield_quantity: '1.0000',
  yield_unit: 'portion',
  instructions: null,
  recipe_complete: true,
  total_recipe_cost: '1.5000',
  cost_per_serving: '1.5000',
  contribution_per_unit: '6.0000',
  food_cost_ratio: '0.2000',
  food_cost_percentage: '20.00',
  ingredients: [
    {
      restaurant_id: 'rest-1',
      menu_item_id: 'item-1',
      ingredient_id: 'ing-1',
      ingredient_name: 'Tomatoes',
      unit: 'kg',
      unit_cost: '3.0000',
      quantity: '0.5000',
      line_cost: '1.5000',
      cost_share_ratio: '1.0000',
    },
  ],
  created_at: '2026-01-06T10:00:00Z',
  updated_at: null,
}

beforeEach(() => {
  vi.mocked(getRestaurants).mockResolvedValue(sampleRestaurants)
  vi.mocked(getBranches).mockResolvedValue([])
  vi.mocked(getMenuCategories).mockResolvedValue(sampleCategories)
  vi.mocked(getMenuItems).mockResolvedValue(sampleItems)
  vi.mocked(getIngredients).mockResolvedValue(sampleIngredients)
  vi.mocked(getMenuItemRecipe).mockResolvedValue(sampleRecipe)
  vi.mocked(getMenuProfitability).mockResolvedValue(emptyProfitability)
  vi.mocked(getIngredientPlan).mockResolvedValue({
    forecast_run_id: 'run-1',
    horizon_days: 7,
    items: [],
    menu_items_without_recipe: [],
  })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it('shows loading, empty, and error states for menu item listing', async () => {
  let resolveItems: ((items: MenuItem[]) => void) | undefined
  vi.mocked(getMenuItems).mockImplementationOnce(
    () =>
      new Promise<MenuItem[]>((resolve) => {
        resolveItems = resolve
      }),
  )

  renderMenuRoute('/menu')
  expect(await screen.findByText('Loading menu items...')).toBeTruthy()
  await waitFor(() => {
    expect(resolveItems).toBeTypeOf('function')
  })

  resolveItems?.([])
  expect(await screen.findByRole('heading', { name: 'No menu items yet' })).toBeTruthy()

  vi.mocked(getMenuItems).mockRejectedValueOnce(makeAxiosError(500, 'Could not load menu items.'))
  fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Could not load menu items.')
})

it('lists menu items and supports search and category filtering', async () => {
  renderMenuRoute('/menu')

  expect(await screen.findByRole('link', { name: 'Tomato Soup' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Garlic Bread' })).toBeTruthy()
  expect(screen.getByText('USD 7.5000')).toBeTruthy()

  fireEvent.change(screen.getByLabelText('Category', { exact: true }), {
    target: { value: 'uncategorized' },
  })
  expect(screen.queryByRole('link', { name: 'Tomato Soup' })).toBeNull()
  expect(screen.getByRole('link', { name: 'Garlic Bread' })).toBeTruthy()

  fireEvent.change(screen.getByRole('searchbox', { name: 'Search menu items' }), {
    target: { value: 'nonexistent' },
  })
  expect(screen.getByRole('heading', { name: 'No matching menu items' })).toBeTruthy()

  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  expect(screen.getByRole('link', { name: 'Tomato Soup' })).toBeTruthy()
})

it('validates menu item creation form, handles duplicate 409 error, and supports category & recipe creation', async () => {
  const user = userEvent.setup()
  const createdItem: MenuItem = {
    id: 'item-3',
    restaurant_id: 'rest-1',
    category_id: 'cat-2',
    category_name: 'Mains',
    name: 'Margherita Pizza',
    selling_price: '12.5000',
    recipe_line_count: 1,
    created_at: '2026-02-01T10:00:00Z',
    updated_at: null,
  }

  vi.mocked(createMenuItemRecord)
    .mockRejectedValueOnce(makeAxiosError(409, 'A menu item with this name already exists.'))
    .mockImplementationOnce(
      () =>
        new Promise<MenuItem>((resolve) => {
          setTimeout(() => resolve(createdItem), 20)
        }),
    )

  renderMenuRoute('/menu')
  expect(await screen.findByRole('link', { name: 'Tomato Soup' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Add menu item' }))
  const dialog = screen.getByRole('dialog', { name: 'Add menu item' })

  await user.type(within(dialog).getByLabelText('Selling price (USD) *'), '-5')
  await user.click(within(dialog).getByRole('button', { name: 'Create menu item' }))

  expect(within(dialog).getByText('Enter a menu item name.')).toBeTruthy()
  expect(
    within(dialog).getByText('Enter a valid non-negative price (up to 4 decimal places).'),
  ).toBeTruthy()
  expect(createMenuItemRecord).not.toHaveBeenCalled()

  // Submit duplicate name -> 409 error shown inside modal
  await user.type(within(dialog).getByLabelText('Item name *'), 'Tomato Soup')
  await user.clear(within(dialog).getByLabelText('Selling price (USD) *'))
  await user.type(within(dialog).getByLabelText('Selling price (USD) *'), '12.50')
  await user.selectOptions(within(dialog).getByLabelText('Category (optional)'), 'cat-2')
  await user.click(within(dialog).getByRole('button', { name: 'Create menu item' }))

  expect((await within(dialog).findByRole('alert')).textContent).toContain(
    'A menu item with this name already exists.',
  )

  // Add recipe line and submit valid item
  await user.clear(within(dialog).getByLabelText('Item name *'))
  await user.type(within(dialog).getByLabelText('Item name *'), 'Margherita Pizza')
  await user.click(within(dialog).getByRole('button', { name: 'Add ingredient line' }))
  await user.selectOptions(within(dialog).getByLabelText('Modal recipe ingredient 1'), 'ing-1')

  vi.mocked(getMenuItems).mockResolvedValue([...sampleItems, createdItem])
  await user.click(within(dialog).getByRole('button', { name: 'Create menu item' }))

  await waitFor(() => {
    expect(createMenuItemRecord).toHaveBeenLastCalledWith('rest-1', {
      name: 'Margherita Pizza',
      selling_price: '12.50',
      category_id: 'cat-2',
      recipe: [{ ingredient_id: 'ing-1', quantity: '1' }],
    })
  })
  expect(await screen.findByText('Created menu item "Margherita Pizza".')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Margherita Pizza' })).toBeTruthy()
})

it('edits menu item details and handles detail page 404 isolation', async () => {
  const user = userEvent.setup()
  const updatedItem: MenuItem = {
    ...sampleItems[0],
    name: 'Roasted Tomato Soup',
    selling_price: '9.0000',
    category_id: null,
    category_name: null,
    updated_at: '2026-02-02T12:00:00Z',
  }

  vi.mocked(getMenuItem).mockResolvedValueOnce(sampleItems[0])
  vi.mocked(updateMenuItem).mockResolvedValueOnce(updatedItem)

  renderMenuRoute('/menu-items/item-1')
  expect(await screen.findByRole('heading', { name: 'Tomato Soup' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Back to Northstar Bistro' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Edit menu item' }))
  const dialog = screen.getByRole('dialog', { name: 'Edit menu item' })

  await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))
  expect(within(dialog).getByRole('alert').textContent).toContain(
    'Make at least one change before saving.',
  )

  await user.clear(within(dialog).getByLabelText('Item name *'))
  await user.type(within(dialog).getByLabelText('Item name *'), 'Roasted Tomato Soup')
  await user.clear(within(dialog).getByLabelText('Selling price (USD) *'))
  await user.type(within(dialog).getByLabelText('Selling price (USD) *'), '9.00')
  await user.selectOptions(within(dialog).getByLabelText('Category (optional)'), '')

  await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

  expect(updateMenuItem).toHaveBeenCalledWith('rest-1', 'item-1', {
    name: 'Roasted Tomato Soup',
    selling_price: '9.00',
    category_id: null,
  })
  expect(await screen.findByRole('heading', { name: 'Roasted Tomato Soup' })).toBeTruthy()

  cleanup()
  vi.mocked(getMenuItem).mockRejectedValueOnce(makeAxiosError(404, 'Menu item was not found.'))
  renderMenuRoute('/menu-items/other-tenant-item')
  expect(await screen.findByRole('heading', { name: 'Unable to load menu item details' })).toBeTruthy()
  expect(screen.getByText('Menu item was not found.')).toBeTruthy()
})
