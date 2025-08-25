import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import type { Movie } from '../types'

// MovieCard: Premium movie card with optional variants for different layouts
// - Supports default poster layout (2:3) and a compact wide variant (16:10)
// - Progressive image loading with blur-up placeholder and error fallback
// - GPU transforms and subtle sheen for premium feel
// - Displays rating badge and compact genre chips
const MovieCard: React.FC<{ movie: Movie; variant?: 'default' | 'compactWide' }> = ({ movie, variant = 'default' }) => {
  // Compute fallback poster when poster_url is missing to always show an image
  const poster = (movie as any).poster_url as string | undefined
  const fallbackPoster = `https://picsum.photos/seed/movie-${movie.movie_id}/800/500` // wider fallback to fit 16:10 gracefully
  const initialSrc = poster && poster.trim().length > 0 ? poster : fallbackPoster

  // Local state to manage image loading and source
  const [loaded, setLoaded] = useState(false)
  const [imgUrl, setImgUrl] = useState<string>(initialSrc)

  // Prepare genre chips (limit to first 2 for visual clarity)
  const rawGenres = (movie.genres || '').split(',').map((g) => g.trim()).filter(Boolean)
  const genreChips = rawGenres.slice(0, variant === 'compactWide' ? 1 : 2)

  // Prepare average rating display with two decimal places
  const avgDisplay = typeof movie.average_rating === 'number' ? movie.average_rating.toFixed(2) : '-'

  // Variant-based styling
  const isCompact = variant === 'compactWide'
  const aspectClass = isCompact ? 'aspect-[16/10]' : 'aspect-[2/3]'
  const containerRadius = isCompact ? 'rounded-xl' : 'rounded-2xl'
  const innerPad = isCompact ? 'p-2' : 'p-3'
  const titleClass = isCompact ? 'text-sm' : 'text-base'

  // Compose image class names to apply blur-up until loaded
  const imgClass = `h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.08] transform-gpu will-change-transform ${loaded ? '' : 'blur-sm scale-[1.02]'} `

  return (
    <Link to={`/movie/${movie.movie_id}`} className="block group" data-movie-card>
      <motion.div
        whileHover={{ y: -6, rotateX: 1.5, rotateY: -1.5 }}
        whileTap={{ scale: 0.985 }}
        transition={{ type: 'spring', stiffness: 340, damping: 22 }}
        className={`relative ${containerRadius} p-[1px] bg-gradient-to-br from-white/10 via-blue-400/25 to-purple-400/25 hover:via-blue-400/35 hover:to-purple-400/35 shadow-[0_18px_55px_-22px_rgba(59,130,246,0.38)] transform-gpu will-change-transform`}
      >
        <div className={`${containerRadius} overflow-hidden bg-white/70 dark:bg-white/5 backdrop-blur-xl border border-white/10`}>
          {/* Poster with variant aspect and subtle zoom on hover */}
          <div className={`relative ${aspectClass} w-full overflow-hidden`}>
            <img
              src={imgUrl}
              alt={movie.title}
              loading="lazy"
              decoding="async"
              referrerPolicy="no-referrer"
              onLoad={() => setLoaded(true)}
              onError={() => { if (imgUrl !== fallbackPoster) setImgUrl(fallbackPoster) }}
              className={imgClass}
            />
            {/* Sheen effect: diagonal moving light on hover */}
            <div className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-500">
              <div className="absolute -inset-10 rotate-12 bg-gradient-to-r from-transparent via-white/10 to-transparent group-hover:animate-[shine_1.2s_ease-in-out]" />
            </div>
            {/* Bottom gradient overlay for text readability (reduced for less glare) */}
            <div className="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-black/30 via-black/10 to-transparent" />
            {/* Rating badge with 2-decimal precision */}
            <div className="absolute left-2 top-2 rounded-full bg-black/60 px-2.5 py-1 text-[11px] font-semibold text-amber-300 border border-white/10">
              ⭐ {avgDisplay}
            </div>
          </div>

          {/* Text block */}
          <div className={`${innerPad}`}>
            <div className={`font-semibold ${titleClass} text-neutral-900 dark:text-white line-clamp-1 group-hover:text-transparent group-hover:bg-clip-text group-hover:bg-gradient-to-r group-hover:from-blue-400 group-hover:to-purple-400 transition-colors`}>
              {movie.title}
            </div>

            {/* Genre chips */}
            <div className="mt-1 flex flex-wrap gap-1">
              {genreChips.length > 0 ? (
                genreChips.map((g, i) => (
                  <span
                    key={`${g}-${i}`}
                    className="text-[11px] leading-5 px-2 rounded-full bg-white/60 dark:bg-white/10 text-neutral-700 dark:text-neutral-300 border border-white/10"
                  >
                    {g}
                  </span>
                ))
              ) : (
                <span className="text-[11px] leading-5 px-2 rounded-full bg-white/60 dark:bg-white/10 text-neutral-700 dark:text-neutral-300 border border-white/10">
                  Unknown
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Decorative glow ring and drop shadow boost on hover */}
        <div className="pointer-events-none absolute -inset-0.5 -z-10 rounded-2xl blur-2xl opacity-0 group-hover:opacity-50 transition-opacity duration-500 bg-gradient-to-br from-blue-500/25 via-purple-500/25 to-transparent" />
      </motion.div>

      {/* Keyframes for sheen */}
      <style>{`
        @keyframes shine { 0% { transform: translateX(-120%); } 100% { transform: translateX(120%); } }
      `}</style>
    </Link>
  )
}

export default MovieCard