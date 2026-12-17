import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchCurrentUser, updateProfile } from '../auth/authApi'
import { ProfilePage } from './SecondaryPages'

const mockUpdateUser = vi.fn()

vi.mock('../auth/authApi', () => ({
  disableTwoFactor: vi.fn(),
  enableTwoFactor: vi.fn(),
  fetchCurrentUser: vi.fn(),
  sendEmailVerification: vi.fn(),
  updateProfile: vi.fn(),
  verifyEmailCode: vi.fn(),
}))

vi.mock('../auth/useAuth', () => ({
  useAuth: () => ({
    user: {
      id: 'user-1',
      email: 'owner@example.com',
      full_name: 'Old Name',
      phone: '+1-555-0100',
      email_verified: true,
      two_factor_enabled: false,
    },
    updateUser: mockUpdateUser,
    signOut: vi.fn(),
  }),
}))

vi.mock('../workspace/useWorkspace', () => ({
  useWorkspace: () => ({
    restaurant: {
      id: 'rest-1',
      name: 'Bistro',
      timezone: 'UTC',
      currency: 'USD',
      role: 'owner',
    },
    restaurants: [
      {
        id: 'rest-1',
        name: 'Bistro',
        timezone: 'UTC',
        currency: 'USD',
        role: 'owner',
      },
    ],
    selectedRestaurantId: 'rest-1',
    selectRestaurant: vi.fn(),
    selectedBranch: null,
  }),
}))

const mockUpdateProfile = vi.mocked(updateProfile)
const mockFetchCurrentUser = vi.mocked(fetchCurrentUser)

beforeEach(() => {
  mockUpdateProfile.mockResolvedValue({
    id: 'user-1',
    email: 'owner@example.com',
    full_name: 'Akhil Salendra',
    phone: '+91-9876543210',
    email_verified: true,
    two_factor_enabled: false,
  })
  mockFetchCurrentUser.mockResolvedValue({
    id: 'user-1',
    email: 'owner@example.com',
    full_name: 'Akhil Salendra',
    phone: '+91-9876543210',
    email_verified: true,
    two_factor_enabled: false,
  })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

it('validates and saves profile edits via PATCH /auth/me', async () => {
  const user = userEvent.setup()
  render(
    <MemoryRouter>
      <ProfilePage />
    </MemoryRouter>,
  )

  expect(screen.getByText('Old Name')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Edit Profile' }))

  const nameInput = screen.getByLabelText('Full name')
  await user.clear(nameInput)
  await user.type(nameInput, 'A')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByRole('alert').textContent).toContain('at least 2 characters')

  await user.clear(nameInput)
  await user.type(nameInput, 'Akhil Salendra')
  const phoneInput = screen.getByLabelText('Phone number')
  await user.clear(phoneInput)
  await user.type(phoneInput, '+91-9876543210')
  await user.click(screen.getByRole('button', { name: 'Save' }))

  await waitFor(() => {
    expect(mockUpdateProfile).toHaveBeenCalledWith({
      full_name: 'Akhil Salendra',
      phone: '+91-9876543210',
    })
  })
  expect(mockUpdateUser).toHaveBeenCalled()
})
