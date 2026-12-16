import { useMemo, useState, type ReactNode } from 'react'
import { setAccessToken } from '../../api/client'
import type { User } from '../../api/types'
import { AuthContext, type AuthContextValue } from './AuthContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null)
  const [user, setUser] = useState<User | null>(null)

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      user,
      acceptToken: (response) => {
        setAccessToken(response.access_token)
        setToken(response.access_token)
        setUser(response.user)
      },
      updateUser: (nextUser) => {
        setUser(nextUser)
      },
      signOut: () => {
        setAccessToken(null)
        setToken(null)
        setUser(null)
      },
    }),
    [token, user],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
