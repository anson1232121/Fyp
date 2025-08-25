import React, { useEffect, useMemo, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { fetchMyFavoritesApi, fetchMyLikesApi, fetchMyCommentsApi, deleteCommentApi } from '../api/client'
import MovieCard from '../components/MovieCard'
import type { Movie, Comment as CommentType, ApiListResponse } from '../types'
import { motion } from 'framer-motion'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { Trash2 } from 'lucide-react'

/**
 * Profile page with three tabs: Liked, Favorited, and Comments.
 * - Likes/Favorites: client-side pagination over prefetched arrays
 * - Comments: server-side pagination with delete support and optimistic updates
 */
const Profile: React.FC = () => {
  const qc = useQueryClient() // React Query client for cache operations

  // -------- Queries: Likes & Favorites (client-side pagination) --------
  const likesQuery = useQuery<Movie[]>({
    queryKey: ['me', 'likes'],
    queryFn: async () => {
      try {
        return await fetchMyLikesApi()
      } catch {
        return []
      }
    },
    staleTime: 5 * 60 * 1000,
    retry: 1,
  })

  const favoritesQuery = useQuery<Movie[]>({
    queryKey: ['me', 'favorites'],
    queryFn: async () => {
      try {
        return await fetchMyFavoritesApi()
      } catch {
        return []
      }
    },
    staleTime: 5 * 60 * 1000,
    retry: 1,
  })

  // -------- Tabs & Pagination State --------
  const [tab, setTab] = useState<'likes' | 'favorites' | 'comments'>('likes')
  const [page, setPage] = useState(1) // for likes/favorites
  const PAGE_SIZE = 10

  const [commentsPage, setCommentsPage] = useState(1)
  const COMMENTS_PAGE_SIZE = 10

  // Reset correct paginator when switching tabs
  useEffect(() => {
    if (tab === 'likes' || tab === 'favorites') setPage(1)
    if (tab === 'comments') setCommentsPage(1)
  }, [tab])

  // Determine current movies dataset based on active tab
  const dataset: Movie[] = useMemo(() => {
    return tab === 'likes' ? (likesQuery.data || []) : (favoritesQuery.data || [])
  }, [tab, likesQuery.data, favoritesQuery.data])

  // Movies pagination calculations
  const totalPages = Math.max(1, Math.ceil(dataset.length / PAGE_SIZE))
  const pageItems = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE
    return dataset.slice(start, start + PAGE_SIZE)
  }, [dataset, page])

  // -------- Query: My Comments (server-side pagination) --------
  const commentsQuery = useQuery<ApiListResponse<CommentType>>({
    queryKey: ['me', 'comments', commentsPage, COMMENTS_PAGE_SIZE],
    queryFn: async () => {
      try {
        return await fetchMyCommentsApi({ page: commentsPage, page_size: COMMENTS_PAGE_SIZE })
      } catch {
        // Fallback to empty response shape on failure
        return { items: [], total: 0, page: commentsPage, page_size: COMMENTS_PAGE_SIZE }
      }
    },
    keepPreviousData: true,
    staleTime: 60 * 1000,
    retry: 1,
  })

  /**
   * Delete a comment authored by the current user (visible in Comments tab).
   * - Performs optimistic update to remove the item immediately
   * - Rolls back on error and shows toast feedback
   */
  const deleteCommentMut = useMutation({
    mutationFn: (commentId: number) => deleteCommentApi(commentId),
    onMutate: async (commentId: number) => {
      await qc.cancelQueries({ queryKey: ['me', 'comments', commentsPage, COMMENTS_PAGE_SIZE] })
      const prev = qc.getQueryData<ApiListResponse<CommentType>>([
        'me',
        'comments',
        commentsPage,
        COMMENTS_PAGE_SIZE,
      ])
      qc.setQueryData<ApiListResponse<CommentType>>(
        ['me', 'comments', commentsPage, COMMENTS_PAGE_SIZE],
        (old) => {
          if (!old) return old as any
          return {
            ...old,
            items: old.items.filter((c) => c.id !== commentId),
            total: Math.max(0, (old.total ?? 0) - 1),
          }
        }
      )
      return { prev }
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prev) {
        qc.setQueryData(['me', 'comments', commentsPage, COMMENTS_PAGE_SIZE], ctx.prev)
      }
      toast.error('Failed to delete comment')
    },
    onSuccess: () => {
      toast.success('Comment deleted')
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['me', 'comments'] })
    },
  })

  // -------- Render Helpers --------
  /** Render a skeleton grid for movies while loading */
  const renderSkeleton = () => (
    <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="h-56 rounded-xl bg-neutral-200/60 dark:bg-neutral-800 animate-pulse" />
      ))}
    </div>
  )

  /** Render a grid of MovieCard components */
  const renderGrid = (items: Movie[]) => (
    <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
      {items.map((m) => (
        <MovieCard key={m.movie_id} movie={m} />
      ))}
      {!items.length && (
        <div className="col-span-full text-center text-neutral-600 dark:text-neutral-300">No items yet</div>
      )}
    </div>
  )

  /** Render the comments list with delete actions */
  const renderCommentsList = (resp: ApiListResponse<CommentType>): JSX.Element => (
    <div className="space-y-3">
      {resp.items.map((c) => (
        <div key={c.id} className="glass rounded-xl p-4 flex items-start justify-between gap-4">
          <div>
            <p className="text-sm text-neutral-800 dark:text-neutral-100">{c.content}</p>
            <p className="mt-1 text-xs text-neutral-500 dark:text-neutral-400">{new Date(c.timestamp).toLocaleString()}</p>
          </div>
          <div className="shrink-0 flex items-center gap-2">
            <Link
              to={`/movie/${c.movie_id}`}
              className="text-sm font-medium text-blue-600 dark:text-blue-400 hover:underline"
            >
              View movie #{c.movie_id}
            </Link>
            <motion.button
              whileHover={{ scale: 1.05 }}
              whileTap={{ scale: 0.95 }}
              onClick={() => deleteCommentMut.mutate(c.id)}
              disabled={deleteCommentMut.isPending}
              className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border bg-white/60 dark:bg-neutral-800/60 text-neutral-700 dark:text-neutral-300 border-white/20 hover:bg-white/70 dark:hover:bg-neutral-800/70 disabled:opacity-60"
              aria-label="Delete comment"
              title="Delete comment"
            >
              <Trash2 className="h-4 w-4" />
              Delete
            </motion.button>
          </div>
        </div>
      ))}
      {!resp.items.length && (
        <div className="glass rounded-xl p-8 text-center text-neutral-600 dark:text-neutral-300">No comments yet</div>
      )}
    </div>
  )

  // Loading/error for movies tabs
  const isLoadingMovies = tab === 'likes' ? likesQuery.isLoading : favoritesQuery.isLoading
  const moviesError = tab === 'likes' ? likesQuery.error : favoritesQuery.error

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      {/* Header card */}
      <section className="glass rounded-2xl p-8">
        <h1 className="text-2xl font-semibold text-neutral-900 dark:text-white">My Profile</h1>
        <p className="mt-2 text-neutral-600 dark:text-neutral-300">Manage your liked, favorited movies and comments</p>

        {/* Toggle between Likes, Favorites and Comments */}
        <div className="mt-6 inline-flex p-1 rounded-full bg-white/70 dark:bg-white/10 border border-white/10">
          <motion.button
            whileHover={{ scale: 1.03 }}
            whileTap={{ scale: 0.97 }}
            onClick={() => setTab('likes')}
            className={`px-4 py-1.5 text-sm rounded-full ${tab === 'likes' ? 'bg-blue-500 text-white' : 'text-neutral-700 dark:text-neutral-300 hover:bg-white/60 dark:hover:bg-white/10'}`}
          >
            Likes
          </motion.button>
          <motion.button
            whileHover={{ scale: 1.03 }}
            whileTap={{ scale: 0.97 }}
            onClick={() => setTab('favorites')}
            className={`px-4 py-1.5 text-sm rounded-full ${tab === 'favorites' ? 'bg-blue-500 text-white' : 'text-neutral-700 dark:text-neutral-300 hover:bg-white/60 dark:hover:bg-white/10'}`}
          >
            Favorites
          </motion.button>
          <motion.button
            whileHover={{ scale: 1.03 }}
            whileTap={{ scale: 0.97 }}
            onClick={() => setTab('comments')}
            className={`px-4 py-1.5 text-sm rounded-full ${tab === 'comments' ? 'bg-blue-500 text-white' : 'text-neutral-700 dark:text-neutral-300 hover:bg-white/60 dark:hover:bg-white/10'}`}
          >
            Comments
          </motion.button>
        </div>
      </section>

      {/* Content section */}
      <section className="mt-8">
        {tab !== 'comments' ? (
          <>
            <div className="mb-4">
              <h2 className="text-xl font-semibold text-neutral-900 dark:text-white">
                {tab === 'likes' ? '👍 Liked Movies' : '⭐ Favorited Movies'}
              </h2>
              <p className="text-sm text-neutral-600 dark:text-neutral-400">
                {tab === 'likes' ? 'Movies you liked recently' : 'Movies you saved to favorites'}
              </p>
            </div>
            {isLoadingMovies ? (
              renderSkeleton()
            ) : moviesError ? (
              <div className="glass rounded-xl p-8 text-center">
                <p className="text-red-500 dark:text-red-400">Failed to load data</p>
              </div>
            ) : (
              renderGrid(pageItems)
            )}

            {/* Pagination controls for movies */}
            <div className="mt-6 flex items-center justify-center gap-3">
              <motion.button
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-4 py-2 rounded-lg bg-white/70 dark:bg-white/10 border border-white/10 text-neutral-800 dark:text-neutral-200 disabled:opacity-50"
              >
                Prev
              </motion.button>
              <span className="text-sm text-neutral-700 dark:text-neutral-300">
                Page {page} / {totalPages}
              </span>
              <motion.button
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="px-4 py-2 rounded-lg bg-white/70 dark:bg-white/10 border border-white/10 text-neutral-800 dark:text-neutral-200 disabled:opacity-50"
              >
                Next
              </motion.button>
            </div>
          </>
        ) : (
          <>
            <div className="mb-4">
              <h2 className="text-xl font-semibold text-neutral-900 dark:text-white">💬 My Comments</h2>
              <p className="text-sm text-neutral-600 dark:text-neutral-400">Comments you posted</p>
            </div>

            {commentsQuery.isLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 5 }).map((_, i) => (
                  <div key={i} className="glass rounded-xl p-4 h-20 animate-pulse" />
                ))}
              </div>
            ) : commentsQuery.error ? (
              <div className="glass rounded-xl p-8 text-center">
                <p className="text-red-500 dark:text-red-400">Failed to load comments</p>
              </div>
            ) : (
              commentsQuery.data && renderCommentsList(commentsQuery.data)
            )}

            {/* Pagination controls for comments */}
            <div className="mt-6 flex items-center justify-center gap-3">
              <motion.button
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                disabled={commentsPage <= 1 || commentsQuery.isLoading}
                onClick={() => setCommentsPage((p) => Math.max(1, p - 1))}
                className="px-4 py-2 rounded-lg bg-white/70 dark:bg-white/10 border border-white/10 text-neutral-800 dark:text-neutral-200 disabled:opacity-50"
              >
                Prev
              </motion.button>
              <span className="text-sm text-neutral-700 dark:text-neutral-300">
                Page {commentsPage} / {Math.max(1, Math.ceil((commentsQuery.data?.total ?? 0) / COMMENTS_PAGE_SIZE))}
              </span>
              <motion.button
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                disabled={
                  commentsQuery.isLoading ||
                  commentsPage >= Math.max(1, Math.ceil(((commentsQuery.data as ApiListResponse<CommentType>)?.total ?? 0) / COMMENTS_PAGE_SIZE))
                }
                onClick={() =>
                  setCommentsPage((p) =>
                    Math.min(
                      Math.max(1, Math.ceil(((commentsQuery.data as ApiListResponse<CommentType>)?.total ?? 0) / COMMENTS_PAGE_SIZE)),
                      p + 1
                    )
                  )
                }
                className="px-4 py-2 rounded-lg bg-white/70 dark:bg-white/10 border border-white/10 text-neutral-800 dark:text-neutral-200 disabled:opacity-50"
              >
                Next
              </motion.button>
            </div>
          </>
        )}
      </section>
    </div>
  )
}

export default Profile