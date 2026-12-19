import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { registerRefreshHandler, setAccessToken } from '../../api/client'
import type { TokenResponse, User } from '../../api/types'
import { logoutSession, refreshSession } from './authApi'
import { AuthContext } from './AuthContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null)
  const [user, setUser] = useState<User | null>(null)
  const [initializing, setInitializing] = useState<boolean>(true)

  const acceptToken = useCallback((response: TokenResponse) => {
    setAccessToken(response.access_token)
    setToken(response.access_token)
    setUser(response.user)
  }, [])

  const updateUser = useCallback((nextUser: User) => {
    setUser(nextUser)
  }, [])

  const signOut = useCallback(() => {
    setAccessToken(null)
    setToken(null)
    setUser(null)
    void logoutSession().catch(() => {
      // Cookie cleanup failure on offline logout is non-blocking.
    })
  }, [])

  const attemptSilentRefresh = useCallback(async (): Promise<string | null> => {
    try {
      const response = await refreshSession()
      setAccessToken(response.access_token)
      setToken(response.access_token)
      setUser(response.user)
      return response.access_token
    } catch {
      setAccessToken(null)
      setToken(null)
      setUser(null)
      return null
    }
  }, [])

  useEffect(() => {
    registerRefreshHandler(attemptSilentRefresh)
    return () => {
      registerRefreshHandler(null)
    }
  }, [attemptSilentRefresh])

  useEffect(() => {
    let active = true
    attemptSilentRefresh().finally(() => {
      if (active) {
        setInitializing(false)
      }
    })
    return () => {
      active = false
    }
  }, [attemptSilentRefresh])

  return (
    <AuthContext.Provider value={{ token, user, initializing, acceptToken, updateUser, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}
