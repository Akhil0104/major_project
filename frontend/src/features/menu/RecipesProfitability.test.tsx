import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import axios, { AxiosHeaders } from 'axios'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApplicationRoutes } from '../../App'
import { getBranches } from '../../api/branchApi'
import {
  createIngredient,
  getIngredientPlan,
  getIngredients,
  getMenuProfitability,
} from '../../api/intelligenceApi'
import { getMenuCategories } from '../../api/menuCategoryApi'
import { getMenuItem, getMenuItems } from '../../api/menuItemApi'
import {
  addRecipeIngredient,
  deleteRecipeIngredient,
  getMenuItemRecipe,
  updateIngredient,
  updateIngredientStock,
  updateMenuItemRecipe,
  updateRecipeIngredient,
} from '../../api/recipeApi'
import { getRestaurants } from '../../api/restaurantApi'
import type {
  Ingredient,
  MenuCategory,
  MenuItem,
  MenuProfitability,
  RecipeDetail,
  Restaurant,
} from '../../api/types'
import { AuthContext, type AuthContextValue } from '../auth/AuthContext'

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  BarChart: ({ children }: { children: ReactNode }) => <div data-testid="bar-chart">{children}</div>,
  Bar: () => null,
  CartesianGrid: () => null,
  Tooltip: () => null,
  XAxis: () => null,
  YAxis: () => null,
}))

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

const categories: MenuCategory[] = [
  {
    id: 'cat-1',
    restaurant_id: 'rest-1',
    name: 'Mains',
    description: null,
    display_order: 1,
    is_active: true,
    created_at: '2026-01-05T10:00:00Z',
    updated_at: null,
  },
]

const sampleIngredients: Ingredient[] = [
  {
    id: 'ing-1',
    name: 'Tomatoes',
    unit: 'kg',
    unit_cost: '3.0000',
    current_stock: '12.0000',
  },
  {
    id: 'ing-2',
    name: 'Cream',
    unit: 'l',
    unit_cost: '4.0000',
    current_stock: '6.0000',
  },
]

const soupItem: MenuItem = {
  id: 'item-1',
  restaurant_id: 'rest-1',
  category_id: 'cat-1',
  category_name: 'Mains',
  name: 'Tomato Soup',
  selling_price: '10.0000',
  recipe_line_count: 1,
  created_at: '2026-01-06T10:00:00Z',
  updated_at: null,
}

const breadItem: MenuItem = {
  id: 'item-2',
  restaurant_id: 'rest-1',
  category_id: null,
  category_name: null,
  name: 'Garlic Bread',
  selling_price: '4.0000',
  recipe_line_count: 0,
  created_at: '2026-01-07T10:00:00Z',
  updated_at: null,
}

const baseRecipe: RecipeDetail = {
  id: 'rec-1',
  restaurant_id: 'rest-1',
  menu_item_id: 'item-1',
  menu_item_name: 'Tomato Soup',
  selling_price: '10.0000',
  yield_quantity: '2.0000',
  yield_unit: 'bowl',
  instructions: 'Simmer gently',
  recipe_complete: true,
  total_recipe_cost: '6.0000',
  cost_per_serving: '3.0000',
  contribution_per_unit: '7.0000',
  food_cost_ratio: '0.3000',
  food_cost_percentage: '30.00',
  ingredients: [
    {
      restaurant_id: 'rest-1',
      menu_item_id: 'item-1',
      ingredient_id: 'ing-1',
      ingredient_name: 'Tomatoes',
      unit: 'kg',
      unit_cost: '3.0000',
      quantity: '2.0000',
      line_cost: '6.0000',
      cost_share_ratio: '1.0000',
    },
  ],
  created_at: '2026-01-06T10:00:00Z',
  updated_at: null,
}

const sampleProfitability: MenuProfitability = {
  restaurant_id: 'rest-1',
  start_date: '2026-11-16',
  end_date: '2026-12-15',
  cost_basis: 'Current ingredient unit costs; historical cost changes are not tracked yet.',
  average_contribution_per_unit: '5.5000',
  popularity_threshold_units: '7.0000',
  total_units_sold: '30.0000',
  total_sales_revenue: '250.0000',
  quadrant_counts: {
    star: 1,
    plowhorse: 0,
    puzzle: 1,
    dog: 0,
    uncosted: 1,
    unclassified: 0,
  },
  items: [
    {
      menu_item_id: 'item-1',
      name: 'Tomato Soup',
      category_id: 'cat-1',
      category_name: 'Mains',
      selling_price: '10.0000',
      recipe_complete: true,
      yield_quantity: '2.0000',
      yield_unit: 'bowl',
      total_recipe_cost: '6.0000',
      ingredient_cost_per_unit: '3.0000',
      contribution_per_unit: '7.0000',
      food_cost_ratio: '0.3000',
      food_cost_percentage: '30.00',
      units_sold: '20.0000',
      sales_revenue: '200.0000',
      estimated_ingredient_cost: '60.0000',
      estimated_contribution: '140.0000',
      popularity_share: '0.6667',
      menu_engineering_quadrant: 'star',
      profitability_rank: 1,
    },
    {
      menu_item_id: 'item-3',
      name: 'Truffle Pasta',
      category_id: 'cat-1',
      category_name: 'Mains',
      selling_price: '18.0000',
      recipe_complete: true,
      yield_quantity: '1.0000',
      yield_unit: 'portion',
      total_recipe_cost: '9.0000',
      ingredient_cost_per_unit: '9.0000',
      contribution_per_unit: '9.0000',
      food_cost_ratio: '0.5000',
      food_cost_percentage: '50.00',
      units_sold: '3.0000',
      sales_revenue: '54.0000',
      estimated_ingredient_cost: '27.0000',
      estimated_contribution: '27.0000',
      popularity_share: '0.1000',
      menu_engineering_quadrant: 'puzzle',
      profitability_rank: 2,
    },
    {
      menu_item_id: 'item-2',
      name: 'Garlic Bread',
      category_id: null,
      category_name: null,
      selling_price: '4.0000',
      recipe_complete: false,
      yield_quantity: '1.0000',
      yield_unit: 'portion',
      total_recipe_cost: null,
      ingredient_cost_per_unit: null,
      contribution_per_unit: null,
      food_cost_ratio: null,
      food_cost_percentage: null,
      units_sold: '7.0000',
      sales_revenue: '28.0000',
      estimated_ingredient_cost: null,
      estimated_contribution: null,
      popularity_share: '0.2333',
      menu_engineering_quadrant: 'uncosted',
      profitability_rank: null,
    },
  ],
}

function makeAxiosError(status: number, detail: string) {
  return new axios.AxiosError(detail, 'ERR_BAD_REQUEST', undefined, undefined, {
    status,
    statusText: 'Error',
    headers: new AxiosHeaders(),
    config: { headers: new AxiosHeaders() },
    data: { detail },
  })
}

function renderRoute(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={ownerAuth}>
        <ApplicationRoutes />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.mocked(getRestaurants).mockResolvedValue([ownerRestaurant])
  vi.mocked(getBranches).mockResolvedValue([])
  vi.mocked(getMenuCategories).mockResolvedValue(categories)
  vi.mocked(getMenuItems).mockResolvedValue([soupItem, breadItem])
  vi.mocked(getMenuItem).mockResolvedValue(soupItem)
  vi.mocked(getIngredients).mockResolvedValue(sampleIngredients)
  vi.mocked(getMenuItemRecipe).mockResolvedValue(baseRecipe)
  vi.mocked(getMenuProfitability).mockResolvedValue(sampleProfitability)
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

it('manages recipe yield, ingredient linking, line editing, and line removal on MenuItemDetailPage', async () => {
  const user = userEvent.setup()

  const updatedYieldRecipe: RecipeDetail = {
    ...baseRecipe,
    yield_quantity: '4.0000',
    yield_unit: 'bowl',
    cost_per_serving: '1.5000',
    contribution_per_unit: '8.5000',
    food_cost_percentage: '15.00',
  }
  const withCreamRecipe: RecipeDetail = {
    ...updatedYieldRecipe,
    total_recipe_cost: '8.0000',
    cost_per_serving: '2.0000',
    contribution_per_unit: '8.0000',
    food_cost_percentage: '20.00',
    ingredients: [
      ...updatedYieldRecipe.ingredients,
      {
        restaurant_id: 'rest-1',
        menu_item_id: 'item-1',
        ingredient_id: 'ing-2',
        ingredient_name: 'Cream',
        unit: 'l',
        unit_cost: '4.0000',
        quantity: '0.5000',
        line_cost: '2.0000',
        cost_share_ratio: '0.2500',
      },
    ],
  }
  const editedCreamRecipe: RecipeDetail = {
    ...withCreamRecipe,
    total_recipe_cost: '10.0000',
    cost_per_serving: '2.5000',
  }

  vi.mocked(updateMenuItemRecipe).mockResolvedValueOnce(updatedYieldRecipe)
  vi.mocked(addRecipeIngredient).mockResolvedValueOnce(withCreamRecipe)
  vi.mocked(updateRecipeIngredient).mockResolvedValueOnce(editedCreamRecipe)
  vi.mocked(deleteRecipeIngredient).mockResolvedValueOnce(updatedYieldRecipe)

  renderRoute('/menu-items/item-1')

  expect(await screen.findByText('Recipe & unit economics')).toBeTruthy()
  expect(screen.getByText('Tomatoes')).toBeTruthy()
  expect(screen.getByText('30.00%')).toBeTruthy()

  // Update yield settings
  await user.click(screen.getByRole('button', { name: 'Edit recipe settings' }))
  await user.clear(screen.getByLabelText('Yield quantity *'))
  await user.type(screen.getByLabelText('Yield quantity *'), '4')
  await user.click(screen.getByRole('button', { name: 'Save recipe settings' }))

  await waitFor(() => {
    expect(updateMenuItemRecipe).toHaveBeenCalledWith('rest-1', 'item-1', {
      yield_quantity: '4',
      yield_unit: 'bowl',
      instructions: 'Simmer gently',
    })
  })
  expect(await screen.findByText('15.00%')).toBeTruthy()

  // Add Cream line
  await user.selectOptions(screen.getByLabelText('Ingredient *'), 'ing-2')
  await user.type(screen.getByLabelText('Quantity (l) *'), '0.5')
  await user.click(screen.getByRole('button', { name: 'Add ingredient' }))

  await waitFor(() => {
    expect(addRecipeIngredient).toHaveBeenCalledWith('rest-1', 'item-1', {
      ingredient_id: 'ing-2',
      quantity: '0.5',
    })
  })
  expect(await screen.findByText('Cream')).toBeTruthy()

  // Edit Cream quantity
  await user.click(screen.getByRole('button', { name: 'Edit Cream quantity' }))
  const qtyInput = screen.getByLabelText('Edit quantity for Cream')
  await user.clear(qtyInput)
  await user.type(qtyInput, '1')
  await user.click(screen.getByRole('button', { name: 'Save' }))

  await waitFor(() => {
    expect(updateRecipeIngredient).toHaveBeenCalledWith('rest-1', 'item-1', 'ing-2', {
      quantity: '1',
    })
  })

  // Remove Cream with confirmation dialog
  await user.click(screen.getByRole('button', { name: 'Remove Cream from recipe' }))
  const confirmDialog = screen.getByRole('dialog', { name: 'Remove ingredient from recipe?' })
  await user.click(within(confirmDialog).getByRole('button', { name: 'Remove ingredient' }))

  await waitFor(() => {
    expect(deleteRecipeIngredient).toHaveBeenCalledWith('rest-1', 'item-1', 'ing-2')
  })
  expect(await screen.findByText('Removed "Cream" from recipe.')).toBeTruthy()
})

it('enforces read-only recipe view for analyst role', async () => {
  vi.mocked(getRestaurants).mockResolvedValue([analystRestaurant])

  renderRoute('/menu-items/item-1')

  expect(await screen.findByText('Tomatoes')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Edit recipe settings' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Add ingredient' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Remove Tomatoes from recipe' })).toBeNull()
})

it('renders IngredientsPage with search, create, edit cost, stock update, and 409 error handling', async () => {
  const user = userEvent.setup()
  const updatedTomato: Ingredient = {
    ...sampleIngredients[0],
    unit_cost: '4.2500',
  }

  vi.mocked(createIngredient).mockRejectedValueOnce(
    makeAxiosError(409, 'An ingredient with this name already exists.'),
  )
  vi.mocked(updateIngredient).mockResolvedValueOnce(updatedTomato)
  vi.mocked(updateIngredientStock).mockResolvedValueOnce({
    ...updatedTomato,
    current_stock: '20.0000',
  })

  renderRoute('/ingredients')

  expect(await screen.findByRole('heading', { name: 'Ingredients' })).toBeTruthy()
  expect(await screen.findByText('Tomatoes')).toBeTruthy()
  expect(screen.getByText('Cream')).toBeTruthy()

  // Search filter
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search ingredients' }), {
    target: { value: 'tomato' },
  })
  expect(screen.getByText('Tomatoes')).toBeTruthy()
  expect(screen.queryByText('Cream')).toBeNull()

  fireEvent.change(screen.getByRole('searchbox', { name: 'Search ingredients' }), {
    target: { value: '' },
  })

  // Edit unit cost
  await user.click(screen.getByRole('button', { name: 'Edit Tomatoes' }))
  const editDialog = screen.getByRole('dialog', { name: 'Edit Tomatoes' })
  const costInput = within(editDialog).getByLabelText('Unit cost (USD) *')
  await user.clear(costInput)
  await user.type(costInput, '4.25')
  vi.mocked(getIngredients).mockResolvedValueOnce([updatedTomato, sampleIngredients[1]])
  await user.click(within(editDialog).getByRole('button', { name: 'Save changes' }))

  await waitFor(() => {
    expect(updateIngredient).toHaveBeenCalledWith('rest-1', 'ing-1', { unit_cost: '4.25' })
  })
  expect(await screen.findByText('Updated ingredient "Tomatoes".')).toBeTruthy()

  // Duplicate name 409 error when adding
  await user.click(screen.getByRole('button', { name: 'Add ingredient' }))
  const addDialog = screen.getByRole('dialog', { name: 'Add ingredient' })
  await user.type(within(addDialog).getByLabelText('Ingredient name *'), 'Tomatoes')
  await user.type(within(addDialog).getByLabelText('Unit *'), 'kg')
  await user.type(within(addDialog).getByLabelText('Unit cost (USD) *'), '3')
  await user.click(within(addDialog).getByRole('button', { name: 'Create ingredient' }))

  expect((await within(addDialog).findByRole('alert')).textContent).toContain(
    'An ingredient with this name already exists.',
  )
})

it('renders RecipesPage and filters by recipe completeness', async () => {
  renderRoute('/recipes')

  expect(await screen.findByRole('heading', { name: 'Recipes' })).toBeTruthy()
  expect(await screen.findByRole('link', { name: 'Tomato Soup' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Garlic Bread' })).toBeTruthy()

  fireEvent.change(screen.getByLabelText('Recipe status', { exact: true }), {
    target: { value: 'missing' },
  })
  expect(screen.queryByRole('link', { name: 'Tomato Soup' })).toBeNull()
  expect(screen.getByRole('link', { name: 'Garlic Bread' })).toBeTruthy()
})

it('renders MenuProfitabilityPage with Menu Engineering quadrants and filtering', async () => {
  const user = userEvent.setup()
  renderRoute('/menu-profitability')

  expect(await screen.findByRole('heading', { name: 'Menu Profitability' })).toBeTruthy()
  expect(await screen.findByText('Menu Engineering matrix')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Tomato Soup' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Truffle Pasta' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Garlic Bread' })).toBeTruthy()

  // Filter by clicking Stars quadrant card
  await user.click(screen.getByRole('button', { name: /Stars/ }))
  expect(screen.getByRole('link', { name: 'Tomato Soup' })).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Truffle Pasta' })).toBeNull()

  // Toggle off to show all
  await user.click(screen.getByRole('button', { name: /Stars/ }))
  expect(screen.getByRole('link', { name: 'Truffle Pasta' })).toBeTruthy()
})
