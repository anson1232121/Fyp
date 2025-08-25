import React from 'react'
import { Link } from 'react-router-dom'

// 404 page for unknown routes
const NotFound: React.FC = () => {
  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <div className="glass rounded-2xl p-8 text-center">
        <h2 className="text-2xl font-semibold text-neutral-900 dark:text-white">Page not found</h2>
        <p className="mt-2 text-neutral-600 dark:text-neutral-300">The page you are looking for does not exist.</p>
        <Link to="/" className="inline-block mt-4 text-sm underline">Go Home</Link>
      </div>
    </div>
  )
}

export default NotFound