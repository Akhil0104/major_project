import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import type { Branch, Restaurant } from '../../../api/types'
import Sidebar from './Sidebar'
import TopNavigation from './TopNavigation'

const restaurants: Restaurant[] = [
  {
    id: 'restaurant-1',
    name: 'Northstar Bistro',
    timezone: 'UTC',
    currency: 'USD',
    role: 'owner',
  },
  {
    id: 'restaurant-2',
    name: 'Harbor Kitchen',
    timezone: 'UTC',
    currency: 'USD',
    role: 'manager',
  },
]

const branches: Branch[] = [
  {
    id: 'branch-1',
    restaurant_id: 'restaurant-1',
    name: 'Downtown',
    timezone: null,
    address: '100 Main St',
    phone: null,
    is_active: true,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: null,
  },
  {
    id: 'branch-2',
    restaurant_id: 'restaurant-1',
    name: 'Airport',
    timezone: null,
    address: null,
    phone: null,
    is_active: true,
    created_at: '2026-01-02T00:00:00Z',
    updated_at: null,
  },
]

afterEach(() => {
  cleanup()
  document.documentElement.removeAttribute('data-theme')
  document.documentElement.style.removeProperty('color-scheme')
  localStorage.removeItem('bizmind-theme')
})

it('provides restaurant, branch, and date-range controls and disables empty branch selectors', () => {
  const onRestaurantChange = vi.fn()
  const onBranchChange = vi.fn()
  const onDateRangeChange = vi.fn()

  const { rerender } = render(
    <MemoryRouter initialEntries={['/menu']}>
      <TopNavigation
        branches={[]}
        dateRangePreset="30d"
        onBranchChange={onBranchChange}
        onDateRangeChange={onDateRangeChange}
        onMenuClick={vi.fn()}
        onRestaurantChange={onRestaurantChange}
        onSignOut={vi.fn()}
        restaurants={restaurants}
        selectedBranchId=""
        selectedRestaurantId="restaurant-1"
        userEmail="owner@example.com"
      />
    </MemoryRouter>,
  )

  expect(screen.getByRole('heading', { name: 'Menu Management' })).toBeTruthy()
  expect(screen.getByLabelText('Branch', { exact: true }).hasAttribute('disabled')).toBe(true)

  rerender(
    <MemoryRouter initialEntries={['/menu']}>
      <TopNavigation
        branches={branches}
        dateRangePreset="30d"
        onBranchChange={onBranchChange}
        onDateRangeChange={onDateRangeChange}
        onMenuClick={vi.fn()}
        onRestaurantChange={onRestaurantChange}
        onSignOut={vi.fn()}
        restaurants={restaurants}
        selectedBranchId=""
        selectedRestaurantId="restaurant-1"
        userEmail="owner@example.com"
      />
    </MemoryRouter>,
  )

  expect(screen.getByLabelText('Branch', { exact: true }).hasAttribute('disabled')).toBe(false)

  fireEvent.change(screen.getByLabelText('Restaurant', { exact: true }), {
    target: { value: 'restaurant-2' },
  })
  fireEvent.change(screen.getByLabelText('Branch', { exact: true }), {
    target: { value: 'branch-2' },
  })
  fireEvent.change(screen.getByLabelText('Default date range', { exact: true }), {
    target: { value: '7d' },
  })

  expect(onRestaurantChange).toHaveBeenCalledWith('restaurant-2')
  expect(onBranchChange).toHaveBeenCalledWith('branch-2')
  expect(onDateRangeChange).toHaveBeenCalledWith('7d')
})

it('renders grouped mobile navigation and closes after a route is chosen', () => {
  const onClose = vi.fn()

  render(
    <MemoryRouter>
      <Sidebar
        collapsed={false}
        mobileOpen
        onClose={onClose}
        onToggleCollapse={vi.fn()}
      />
    </MemoryRouter>,
  )

  const mobileNavigation = within(
    screen.getByRole('complementary', { name: 'Mobile navigation' }),
  )
  expect(mobileNavigation.getByRole('navigation', { name: 'Main navigation' })).toBeTruthy()
  expect(mobileNavigation.getByText('Restaurant Operations')).toBeTruthy()
  expect(mobileNavigation.getByText('Branches')).toBeTruthy()

  fireEvent.click(mobileNavigation.getByRole('link', { name: 'Sales' }))
  expect(onClose).toHaveBeenCalledOnce()
})

it('renders the role-aware profile and sign-out section', () => {
  const onSignOut = vi.fn()

  render(
    <MemoryRouter>
      <Sidebar
        activeRole="analyst"
        collapsed={false}
        mobileOpen={false}
        onClose={vi.fn()}
        onSignOut={onSignOut}
        onToggleCollapse={vi.fn()}
        userEmail="analyst@example.com"
      />
    </MemoryRouter>,
  )

  expect(screen.getByRole('link', { name: 'Open profile' })).toBeTruthy()
  expect(screen.getByText('ANALYST · PROFILE')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  expect(onSignOut).toHaveBeenCalledOnce()
})

it('provides an accessible collapsed desktop navigation mode', () => {
  const onToggleCollapse = vi.fn()

  render(
    <MemoryRouter>
      <Sidebar
        collapsed
        mobileOpen={false}
        onClose={vi.fn()}
        onToggleCollapse={onToggleCollapse}
      />
    </MemoryRouter>,
  )

  expect(screen.getByRole('link', { name: 'Dashboard' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Expand sidebar' }))
  expect(onToggleCollapse).toHaveBeenCalledOnce()
})

it('toggles the application theme with an accessible control', () => {
  document.documentElement.dataset.theme = 'light'

  render(
    <MemoryRouter>
      <Sidebar
        collapsed={false}
        mobileOpen={false}
        onClose={vi.fn()}
        onToggleCollapse={vi.fn()}
      />
    </MemoryRouter>,
  )

  const toggle = screen.getByRole('button', { name: 'Switch to dark theme' })
  expect(toggle.getAttribute('aria-pressed')).toBe('false')
  fireEvent.click(toggle)
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(toggle.getAttribute('aria-pressed')).toBe('true')
})
