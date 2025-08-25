import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'

interface AuthContextValue {
  isAuthenticated: boolean
  token: string | null
  login: (email: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

// Provide authentication state and helpers across the app
export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('token'))

  // Persist token changes
  useEffect(() => {
    if (token) localStorage.setItem('token', token)
    else localStorage.removeItem('token')
  }, [token])

  // Perform login against backend OAuth2 token endpoint
  const login = useCallback(async (email: string, password: string) => {
    const body = new URLSearchParams({ username: email, password })
    const res = await api.post<{ access_token: string; token_type: string }>(`/auth/token`, body, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    })
    setToken(res.data.access_token)
  }, [])

  // Clear session locally
  const logout = useCallback(() => setToken(null), [])

  const value = useMemo<AuthContextValue>(() => ({
    isAuthenticated: !!token,
    token,
    login,
    logout,
  }), [login, logout, token])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// Hook to consume auth context safely
export const useAuth = (): AuthContextValue => {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}