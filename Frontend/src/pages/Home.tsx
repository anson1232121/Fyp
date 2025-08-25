import React, { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { toast } from 'sonner'
import { useAuth } from '../context/AuthContext'
import MovieCard from '../components/MovieCard'
import type { Movie } from '../types'
import {
  fetchPopularMoviesApi,
  fetchContentBasedApi,
  fetchCollaborativeApi,
  fetchHybridApi,
  searchMoviesApi,
  fetchMoviesApi,
} from '../api/client'

// In-memory fallback movies to keep UI functional when backend is offline
const DEFAULT_MOVIES: Movie[] = [
  { movie_id: 900001, title: 'The Matrix', genres: 'Action, Sci-Fi', average_rating: 4.6, view_count: 12000, like_count: 8000, poster_url: '', overview: 'A hacker discovers a shocking truth about reality.' },
  { movie_id: 900002, title: 'Inception', genres: 'Action, Thriller', average_rating: 4.7, view_count: 15000, like_count: 9500, poster_url: '', overview: 'A thief steals information by infiltrating dreams.' },
  { movie_id: 900003, title: 'Interstellar', genres: 'Adventure, Drama, Sci-Fi', average_rating: 4.5, view_count: 11000, like_count: 7600, poster_url: '', overview: 'A team travels through a wormhole to ensure humanitys survival.' },
  { movie_id: 900004, title: 'The Dark Knight', genres: 'Action, Crime, Drama', average_rating: 4.8, view_count: 20000, like_count: 16000, poster_url: '', overview: 'Batman faces the Joker in Gotham City.' },
  { movie_id: 900005, title: 'Parasite', genres: 'Drama, Thriller', average_rating: 4.4, view_count: 9000, like_count: 6400, poster_url: '', overview: 'A poor family schemes to become employed by a wealthy family.' },
]

// Skeleton component for loading states
const MovieSkeleton: React.FC = () => (
  <div className="h-56 rounded-xl bg-neutral-200/60 dark:bg-neutral-800 animate-pulse" />
)

// Recommendation section component with retry functionality
interface RecommendationSectionProps {
  title: string
  description: string
  data: Movie[] | undefined
  isLoading: boolean
  error: unknown
  requiresAuth?: boolean
  refetch?: () => void
  enableRetry?: boolean
}

// Render a recommendation block with auth gating and graceful states
const RecommendationSection: React.FC<RecommendationSectionProps> = ({
  title,
  description,
  data,
  isLoading,
  error,
  requiresAuth = false,
  refetch,
  enableRetry = false,
}) => {
  const { isAuthenticated } = useAuth()

  // Show auth prompt if authentication required but user not logged in
  if (requiresAuth && !isAuthenticated) {
    return (
      <section className="mt-8">
        <div className="mb-4">
          <h3 className="text-xl font-semibold text-neutral-900 dark:text-white">{title}</h3>
          <p className="text-sm text-neutral-600 dark:text-neutral-400">{description}</p>
        </div>
        <div className="glass rounded-xl p-8 text-center">
          <p className="text-neutral-600 dark:text-neutral-400">Please log in to see personalized recommendations</p>
        </div>
      </section>
    )
  }

  // Handle retry with toast feedback
  /**
   * Handle manual retry for refreshing recommendations
   * Wraps react-query refetch in toast.promise for UX feedback
   */
  const handleRetry = async () => {
    if (refetch) {
      // Cast to any because refetch from react-query returns a Promise
      // and Home.tsx passes the same signature through props
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      toast.promise((refetch as unknown as () => Promise<any>)(), {
        loading: 'Refreshing...',
        success: 'Recommendations updated!',
        error: 'Still unable to fetch. Please try again later.',
      })
    }
  }

  // Loaded: render horizontal auto-scrolling ribbon to satisfy premium requirement
  if (!isLoading && !error) {
    return (
      <AutoScrollRow movies={data && data.length ? data : DEFAULT_MOVIES} title={title} description={description} />
    )
  }

  return (
    <section className="mt-8">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h3 className="text-xl font-semibold text-neutral-900 dark:text-white">{title}</h3>
          <p className="text-sm text-neutral-600 dark:text-neutral-400">{description}</p>
        </div>
        {enableRetry && !!error && !!refetch && (
          <motion.button
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            onClick={handleRetry}
            className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 transition-colors"
          >
            Retry
          </motion.button>
        )}
      </div>
      
      {error ? (
        <div className="glass rounded-xl p-8 text-center">
          <p className="text-red-500 dark:text-red-400 mb-4">Failed to load recommendations</p>
          {enableRetry && !!refetch && (
            <motion.button
              whileHover={{ scale: 1.05 }}
              whileTap={{ scale: 0.95 }}
              onClick={handleRetry}
              className="px-6 py-2 rounded-lg bg-blue-500 text-white font-medium hover:bg-blue-600 transition-colors"
            >
              Try Again
            </motion.button>
          )}
        </div>
      ) : isLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <MovieSkeleton key={i} />
          ))}
        </div>
      ) : null}
    </section>
  )
}

// Auto-scrolling horizontal carousel for movies with smooth and slow motion
const AutoScrollRow: React.FC<{ movies: Movie[]; title?: string; description?: string }> = ({ movies, title, description }) => {
  /**
   * AutoScrollRow: Smooth horizontal reel with seamless looping.
   * - Uses requestAnimationFrame for constant-speed auto scroll
   * - Pauses on hover and when user scrolls via wheel
   * - Duplicates content for infinite marquee
   * - Supports horizontal wheel/trackpad scroll for UX
   */
  const containerRef = React.useRef<HTMLDivElement | null>(null)
  const trackRef = React.useRef<HTMLDivElement | null>(null)
  const [isHover, setIsHover] = React.useState(false)
  const SPEED = 60 // px per second
  const wheelPauseTimer = React.useRef<number | undefined>(undefined)

  React.useEffect(() => {
    let rafId = 0
    let last = performance.now()

    const frame = (now: number) => {
      const container = containerRef.current
      const track = trackRef.current
      if (!container || !track) {
        rafId = requestAnimationFrame(frame)
        return
      }

      const dt = Math.min(50, now - last) / 1000 // clamp delta to avoid big jumps
      last = now

      const dx = isHover || document.hidden ? 0 : SPEED * dt
      container.scrollLeft += dx

      // When the first half finished, reset to create infinite loop
      const half = track.scrollWidth / 2
      if (container.scrollLeft >= half) {
        container.scrollLeft -= half
      }

      rafId = requestAnimationFrame(frame)
    }

    const onVis = () => { last = performance.now() }
    document.addEventListener('visibilitychange', onVis)
    rafId = requestAnimationFrame(frame)
    return () => { cancelAnimationFrame(rafId); document.removeEventListener('visibilitychange', onVis) }
  }, [isHover])

  // Horizontal wheel support: translate vertical wheel to horizontal scroll
  const onWheel = (e: React.WheelEvent) => {
    const container = containerRef.current
    if (!container) return
    // Prevent default vertical scroll, convert to horizontal delta
    e.preventDefault()
    const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY
    container.scrollLeft += delta * 1.1
    // Pause auto scroll briefly after user interaction
    setIsHover(true)
    window.clearTimeout(wheelPauseTimer.current)
    wheelPauseTimer.current = window.setTimeout(() => setIsHover(false), 350)
  }

  // Duplicate movies for seamless marquee effect
  const loopMovies = React.useMemo(() => [...movies, ...movies], [movies])

  return (
    <section className="mt-8">
      {(title || description) && (
        <div className="mb-4">
          {title && <h3 className="text-xl font-semibold text-neutral-900 dark:text-white">{title}</h3>}
          {description && <p className="text-sm text-neutral-600 dark:text-neutral-400">{description}</p>}
        </div>
      )}
      <div
        ref={containerRef}
        onMouseEnter={() => setIsHover(true)}
        onMouseLeave={() => setIsHover(false)}
        onWheel={onWheel}
        className="relative overflow-hidden rounded-2xl glass p-4"
        aria-label={`${title ?? 'Movies'} auto scroll row`}
      >
        {/* Gradient edge masks */}
        <div className="pointer-events-none absolute inset-y-0 left-0 w-16 bg-gradient-to-r from-neutral-50/60 dark:from-neutral-900/40 to-transparent z-10" />
        <div className="pointer-events-none absolute inset-y-0 right-0 w-16 bg-gradient-to-l from-neutral-50/60 dark:from-neutral-900/40 to-transparent z-10" />
        <div ref={trackRef} className="flex gap-4 whitespace-nowrap will-change-transform transform-gpu">
          {loopMovies.map((m, idx) => (
            <div key={`${m.movie_id}-${idx}`} className="inline-block w-48">
              <MovieCard movie={m} variant="compactWide" />
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

// Main Home component with search and recommendations
const Home: React.FC = () => {
  const { isAuthenticated } = useAuth()
  const [params, setParams] = useSearchParams()
  const [searchQuery, setSearchQuery] = useState<string>(() => params.get('q') ?? '')
  const [isSearching, setIsSearching] = useState(false)

  // Sync search query to URL
  useEffect(() => {
    const obj: Record<string, string> = searchQuery ? { q: searchQuery } : {}
    setParams(obj, { replace: true })
  }, [searchQuery, setParams])

  // Search functionality: trigger on button or Enter
  const handleSearch = async () => {
    if (searchQuery.trim()) {
      setIsSearching(true)
      try {
        await searchMoviesQuery.refetch()
      } finally {
        setIsSearching(false)
      }
    }
  }

  // React Query hooks for different recommendation types with robust fallbacks
  const popularQuery = useQuery({
    queryKey: ['movies', 'popular'],
    // Fallback to basic movies list or local mock if the backend endpoint fails
    queryFn: async () => {
      try {
        const result = await fetchPopularMoviesApi()
        return result
      } catch {
              // Inform user gracefully without warning style to keep focus on visuals
              toast('Backend unavailable, using fallback movies')
        try {
          return await fetchMoviesApi(0, 20)
        } catch {
          // Final fallback to local mock data to keep UI alive offline
          return DEFAULT_MOVIES
        }
      }
    },
  })

  // React Query hooks for additional recommendation types
  const contentBasedQuery = useQuery({
    queryKey: ['recommendations', 'content-based'],
    queryFn: async () => {
      try {
        return await fetchContentBasedApi()
      } catch {
        // Graceful fallback when backend is offline
        return [] as Movie[]
      }
    },
    enabled: isAuthenticated,
    staleTime: 10 * 60 * 1000, // 10 minutes
    retry: 1,
  })

  const collaborativeQuery = useQuery({
    queryKey: ['recommendations', 'collaborative'],
    queryFn: async () => {
      try {
        return await fetchCollaborativeApi()
      } catch {
        // Graceful fallback when backend is offline
        return [] as Movie[]
      }
    },
    enabled: isAuthenticated,
    staleTime: 10 * 60 * 1000, // 10 minutes
    retry: 1,
  })

  const hybridQuery = useQuery({
    queryKey: ['recommendations', 'hybrid'],
    queryFn: async () => {
      try {
        return await fetchHybridApi(10, 0.5)
      } catch {
        // Graceful fallback when backend is offline
        return [] as Movie[]
      }
    },
    enabled: isAuthenticated,
    staleTime: 15 * 60 * 1000, // 15 minutes
    retry: 1,
  })

  const searchMoviesQuery = useQuery({
    queryKey: ['movies', 'search', searchQuery],
    queryFn: async () => {
      try {
        return await searchMoviesApi(searchQuery, 20)
      } catch {
        // If search API fails, return empty results without breaking UI
        return [] as Movie[]
      }
    },
    enabled: false, // Only run manually
    retry: 0,
  })

  // Decide which list to feed the auto-scroll row (prefer popular, fallback to defaults)
  const autoRowMovies = (popularQuery.data && popularQuery.data.length > 0 ? popularQuery.data : DEFAULT_MOVIES).slice(0, 12)

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      {/* Auto-scrolling premium reel with reduced glare */}
      <AutoScrollRow
        movies={autoRowMovies}
        title="🎞️ Featured Highlights"
        description="A premium smooth horizontal reel showcasing top picks"
      />

      {/* Hero Section with Search */}
      <motion.section 
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="glass rounded-2xl p-8 text-center"
      >
        <h2 className="text-2xl font-semibold text-neutral-900 dark:text-white">
          Discover Great Movies
        </h2>
        <p className="mt-2 text-neutral-600 dark:text-neutral-300">
          Personalized recommendations with AI-powered collaborative and content-based filtering
        </p>
        <div className="mt-6 max-w-xl mx-auto flex gap-3">
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
            placeholder="Search movies by title, genre, or keywords..."
            className="flex-1 h-11 px-4 rounded-lg border border-white/10 bg-white/70 dark:bg-white/10 text-neutral-900 dark:text-neutral-100 placeholder:text-neutral-400 focus:outline-none focus:ring-2 focus:ring-blue-500"
            aria-label="Search movies"
          />
          <motion.button
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            onClick={handleSearch}
            disabled={isSearching || !searchQuery.trim()}
            className="px-6 h-11 rounded-lg bg-blue-500 text-white font-medium hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {isSearching ? 'Searching...' : 'Search'}
          </motion.button>
        </div>
      </motion.section>

      {/* Search Results */}
      {searchQuery && (
        <RecommendationSection
          title="Search Results"
          description={`Results for "${searchQuery}"`}
          data={searchMoviesQuery.data}
          isLoading={searchMoviesQuery.isLoading || isSearching}
          error={searchMoviesQuery.error}
        />
      )}

      {/* Popular Movies */}
      <RecommendationSection
        title="🔥 Popular Movies"
        description="Trending movies based on user interactions and ratings"
        data={popularQuery.data}
        isLoading={popularQuery.isLoading}
        error={popularQuery.error}
        refetch={popularQuery.refetch}
        enableRetry={true}
      />

      {/* Content-Based Recommendations */}
      <RecommendationSection
        title="🎭 You Might Like"
        description="Based on your viewing history and preferences"
        data={contentBasedQuery.data}
        isLoading={contentBasedQuery.isLoading}
        error={contentBasedQuery.error}
        requiresAuth={true}
      />

      {/* Collaborative Filtering */}
      <RecommendationSection
        title="👥 Users Like You Enjoyed"
        description="Recommendations from users with similar tastes"
        data={collaborativeQuery.data}
        isLoading={collaborativeQuery.isLoading}
        error={collaborativeQuery.error}
        requiresAuth={true}
      />

      {/* Hybrid Recommendations */}
      <RecommendationSection
        title="✨ AI Curated For You"
        description="Our best AI-powered recommendations combining multiple algorithms"
        data={hybridQuery.data}
        isLoading={hybridQuery.isLoading}
        error={hybridQuery.error}
        requiresAuth={true}
      />
    </div>
  )
}

export default Home