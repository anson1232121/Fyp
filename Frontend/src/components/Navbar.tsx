import React, { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { Home as HomeIcon, MessageSquare, Sun, Moon, LogIn, UserPlus, User, LogOut } from 'lucide-react'
import { motion } from 'framer-motion'

// Application top navigation with premium glassmorphism and stronger contrast
// - Ensures Logout is rightmost, Theme toggle is second from right when authenticated
// - Enhanced contrast and stronger blur effects for premium look
// - More powerful hover/tap animations with increased interaction feedback
const Navbar: React.FC = () => {
  const [dark, setDark] = useState<boolean>(() => document.documentElement.classList.contains('dark'))
  const { isAuthenticated, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  // Sync theme with html class and persist
  useEffect(() => {
    const root = document.documentElement
    if (dark) {
      root.classList.add('dark')
      localStorage.setItem('theme', 'dark')
    } else {
      root.classList.remove('dark')
      localStorage.setItem('theme', 'light')
    }
  }, [dark])

  // Initialize theme from storage
  useEffect(() => {
    const saved = localStorage.getItem('theme')
    if (saved) setDark(saved === 'dark')
  }, [])

  // Helper to indicate active route
  const isActive = (path: string) => location.pathname === path

  return (
    <header className="sticky top-0 z-50 backdrop-blur-3xl bg-white/85 dark:bg-neutral-900/85 border-b border-white/25 dark:border-white/15 shadow-[0_8px_40px_-15px_rgba(0,0,0,0.35)] dark:shadow-[0_8px_40px_-15px_rgba(0,0,0,0.6)]">
      <nav className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between">
        <Link to="/" className="font-extrabold tracking-tight text-transparent bg-clip-text bg-gradient-to-r from-blue-500 via-purple-500 to-pink-500 drop-shadow-md text-xl">
          Movie Recommender
        </Link>
        <div className="flex items-center gap-2 p-1.5 rounded-full bg-white/80 dark:bg-neutral-800/90 border border-white/30 dark:border-white/20 shadow-[0_15px_35px_-10px_rgba(59,130,246,0.35)] dark:shadow-[0_15px_35px_-10px_rgba(59,130,246,0.25)]">
          {/* Left group: primary navigation */}
          <motion.div className="flex items-center gap-2">
            <motion.div whileHover={{ scale: 1.06 }} whileTap={{ scale: 0.96 }}>
              <Link
                to="/"
                className={`text-sm px-3 py-2 rounded-full transition-all duration-200 flex items-center gap-1.5 ${isActive('/') ? 'bg-gradient-to-r from-blue-500 to-blue-600 text-white shadow-lg' : 'text-neutral-800 dark:text-neutral-200 hover:bg-white/70 dark:hover:bg-white/15 hover:shadow-md'}`}
                aria-label="Home"
                title="Home"
              >
                <HomeIcon className="h-4 w-4" /> <span className="hidden sm:inline font-medium">Home</span>
              </Link>
            </motion.div>
            <motion.div whileHover={{ scale: 1.06 }} whileTap={{ scale: 0.96 }}>
              <Link
                to="/chat"
                className={`text-sm px-3 py-2 rounded-full transition-all duration-200 flex items-center gap-1.5 ${isActive('/chat') ? 'bg-gradient-to-r from-blue-500 to-blue-600 text-white shadow-lg' : 'text-neutral-800 dark:text-neutral-200 hover:bg-white/70 dark:hover:bg-white/15 hover:shadow-md'}`}
                aria-label="AI Chat"
                title="AI Chat"
              >
                <MessageSquare className="h-4 w-4" /> <span className="hidden sm:inline font-medium">AI Chat</span>
              </Link>
            </motion.div>
          </motion.div>

          {/* Right group: session + utilities (ordered to meet spec) */}
          {isAuthenticated ? (
            <div className="flex items-center gap-2 pl-2 border-l border-white/25 dark:border-white/15">
              {/* Profile link - sits left within right cluster */}
              <motion.div whileHover={{ scale: 1.06 }} whileTap={{ scale: 0.96 }}>
                <Link
                  to="/me"
                  className={`text-sm px-3 py-2 rounded-full transition-all duration-200 flex items-center gap-1.5 ${isActive('/me') ? 'bg-gradient-to-r from-blue-500 to-blue-600 text-white shadow-lg' : 'text-neutral-800 dark:text-neutral-200 hover:bg-white/70 dark:hover:bg-white/15 hover:shadow-md'}`}
                  aria-label="Profile"
                  title="Profile"
                >
                  <User className="h-4 w-4" /> <span className="hidden sm:inline font-medium">Profile</span>
                </Link>
              </motion.div>

              {/* Theme toggle - second from right */}
              <motion.button
                whileHover={{ scale: 1.08, y: -1 }}
                whileTap={{ scale: 0.94 }}
                transition={{ type: 'spring', stiffness: 400, damping: 20 }}
                className="text-sm px-3 py-2 rounded-full border border-white/30 dark:border-white/20 bg-white/80 dark:bg-neutral-700/80 text-neutral-900 dark:text-neutral-100 hover:bg-white/95 dark:hover:bg-neutral-600/90 flex items-center gap-1.5 shadow-md hover:shadow-lg transition-all duration-200"
                onClick={() => setDark((v) => !v)}
                aria-label="Toggle theme"
                title={dark ? 'Switch to Light' : 'Switch to Dark'}
              >
                {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />} <span className="hidden sm:inline font-medium">Theme</span>
              </motion.button>

              {/* Logout - rightmost */}
              <motion.button
                whileHover={{ scale: 1.08, y: -1 }}
                whileTap={{ scale: 0.94 }}
                transition={{ type: 'spring', stiffness: 400, damping: 20 }}
                onClick={() => { logout(); navigate('/'); }}
                className="text-sm px-3 py-2 rounded-full border border-red-200/40 dark:border-red-400/30 bg-red-50/80 dark:bg-red-900/30 text-red-700 dark:text-red-300 hover:bg-red-100/90 dark:hover:bg-red-800/50 flex items-center gap-1.5 shadow-md hover:shadow-lg transition-all duration-200"
                aria-label="Logout"
                title="Logout"
              >
                <LogOut className="h-4 w-4" /> <span className="hidden sm:inline font-medium">Logout</span>
              </motion.button>
            </div>
          ) : (
            <div className="flex items-center gap-2 pl-2 border-l border-white/25 dark:border-white/15">
              {/* Theme toggle (no logout when not authenticated) */}
              <motion.button
                whileHover={{ scale: 1.08, y: -1 }}
                whileTap={{ scale: 0.94 }}
                transition={{ type: 'spring', stiffness: 400, damping: 20 }}
                className="text-sm px-3 py-2 rounded-full border border-white/30 dark:border-white/20 bg-white/80 dark:bg-neutral-700/80 text-neutral-900 dark:text-neutral-100 hover:bg-white/95 dark:hover:bg-neutral-600/90 flex items-center gap-1.5 shadow-md hover:shadow-lg transition-all duration-200"
                onClick={() => setDark((v) => !v)}
                aria-label="Toggle theme"
                title={dark ? 'Switch to Light' : 'Switch to Dark'}
              >
                {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />} <span className="hidden sm:inline font-medium">Theme</span>
              </motion.button>
              <motion.div whileHover={{ scale: 1.06 }} whileTap={{ scale: 0.96 }}>
                <Link
                  to="/login"
                  className={`text-sm px-3 py-2 rounded-full transition-all duration-200 flex items-center gap-1.5 ${isActive('/login') ? 'bg-gradient-to-r from-blue-500 to-blue-600 text-white shadow-lg' : 'text-neutral-800 dark:text-neutral-200 hover:bg-white/70 dark:hover:bg-white/15 hover:shadow-md'}`}
                  aria-label="Login"
                  title="Login"
                >
                  <LogIn className="h-4 w-4" /> <span className="hidden sm:inline font-medium">Login</span>
                </Link>
              </motion.div>
              <motion.div whileHover={{ scale: 1.06 }} whileTap={{ scale: 0.96 }}>
                <Link
                  to="/register"
                  className={`text-sm px-3 py-2 rounded-full transition-all duration-200 flex items-center gap-1.5 ${isActive('/register') ? 'bg-gradient-to-r from-blue-500 to-blue-600 text-white shadow-lg' : 'text-neutral-800 dark:text-neutral-200 hover:bg-white/70 dark:hover:bg-white/15 hover:shadow-md'}`}
                  aria-label="Sign up"
                  title="Sign up"
                >
                  <UserPlus className="h-4 w-4" /> <span className="hidden sm:inline font-medium">Sign up</span>
                </Link>
              </motion.div>
            </div>
          )}
        </div>
      </nav>
    </header>
  )
}

export default Navbar