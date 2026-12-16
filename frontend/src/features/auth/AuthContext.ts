import { createContext } from 'react'
import type { TokenResponse, User } from '../../api/types'

export type AuthContextValue = {
  token: string | null
  user: User | null
  acceptToken: (response: TokenResponse) => void
  signOut: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)
