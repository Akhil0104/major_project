import { createContext } from 'react'
import type { TokenResponse, User } from '../../api/types'

export type AuthContextValue = {
  token: string | null
  user: User | null
  initializing?: boolean
  acceptToken: (response: TokenResponse) => void
  updateUser?: (user: User) => void
  signOut: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)
