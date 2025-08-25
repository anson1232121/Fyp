// src/App.tsx
import React from 'react'
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Navbar from './components/Navbar'
import Home from './pages/Home'
import MovieDetail from './pages/MovieDetail'
import NotFound from './pages/NotFound'
import { AuthProvider } from './context/AuthContext'
import { useAuth } from './context/AuthContext' // use auth state in guard component

// 👉 新增：按你的實際檔案路徑調整
import Login from './pages/Login'
import Register from './pages/Register'
import Chat from './pages/Chat'
import Profile from './pages/Profile' // 對應 Navbar 的 /me
import { AnimatePresence, motion } from 'framer-motion'
import { Toaster, toast } from 'sonner' // global toaster + toast

const queryClient = new QueryClient()

// Module-scoped timestamp to avoid duplicate login toasts across re-mounts (e.g., StrictMode + animations)
let lastLoginToastAt = 0

/**
 * RequireAuth: Guard component that redirects unauthenticated users to /login
 * - Shows a toast message and preserves the return path via location.state
 */
const RequireAuth: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()

  React.useEffect(() => {
    if (!isAuthenticated) {
      // Avoid spamming toast when already on /login
      if (location.pathname !== '/login') {
        const now = Date.now()
        if (now - lastLoginToastAt > 1500) {
          // Use a fixed toast id to further prevent duplicates
          toast.warning('Please login to continue', { id: 'login-required' })
          lastLoginToastAt = now
        }
        navigate('/login', { replace: true, state: { from: location.pathname } })
      }
    }
  }, [isAuthenticated, location.pathname, navigate])

  if (!isAuthenticated) return null // render nothing while redirecting
  return <>{children}</>
}

// Wrapper component to apply page transitions based on current route
// - Fades and slides content for a premium navigation feel
const AnimatedRoutes: React.FC = () => {
  const location = useLocation()
  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={location.pathname}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -8 }}
        transition={{ duration: 0.25, ease: 'easeInOut' }}
      >
        <Routes location={location}>
          <Route path="/" element={<Home />} />
          <Route path="/movie/:id" element={<MovieDetail />} />
          {/* 👉 新增的頁面路由 */}
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/chat" element={<RequireAuth><Chat /></RequireAuth>} />
          <Route path="/me" element={<RequireAuth><Profile /></RequireAuth>} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </motion.div>
    </AnimatePresence>
  )
}

const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Navbar />
          <AnimatedRoutes />
          <Toaster richColors position="top-center" /> {/* mount global toaster */}
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  )
}

export default App
