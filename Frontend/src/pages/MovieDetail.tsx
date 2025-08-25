import React, { useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient, useInfiniteQuery } from '@tanstack/react-query'
import {
  fetchMovieApi,
  recordViewApi,
  isLikedApi,
  isFavoritedApi,
  likeMovieApi,
  unlikeMovieApi,
  favoriteMovieApi,
  unfavoriteMovieApi,
  rateMovieApi,
  getUserRatingApi,
  createCommentApi,
  likeCommentApi,
  unlikeCommentApi,
  deleteCommentApi,
  fetchCommentsPagedApi,
  getMeApi,
  buildWsUrl,
} from '../api/client'
import type { Movie, User, Comment as CommentType } from '../types'
import type { ServerEvent, WriteConfirmationPayload } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { toast } from 'sonner'
import { motion, AnimatePresence } from 'framer-motion'
import { Star, Heart, Bookmark, Eye, Calendar, Clock, Globe, Users, Clapperboard, Trash2 } from 'lucide-react'

// formatRelativeTime: Convert ISO timestamp to a concise relative time string (e.g., "5m ago")
function formatRelativeTime(iso: string): string {
  try {
    const now = Date.now()
    const t = new Date(iso).getTime()
    const diff = Math.max(0, now - t)
    const s = Math.floor(diff / 1000)
    if (s < 60) return `${s}s ago`
    const m = Math.floor(s / 60)
    if (m < 60) return `${m}m ago`
    const h = Math.floor(m / 60)
    if (h < 24) return `${h}h ago`
    const d = Math.floor(h / 24)
    if (d < 7) return `${d}d ago`
    const w = Math.floor(d / 7)
    if (w < 4) return `${w}w ago`
    const mo = Math.floor(d / 30)
    if (mo < 12) return `${mo}mo ago`
    const y = Math.floor(d / 365)
    return `${y}y ago`
  } catch {
    return new Date(iso).toLocaleDateString()
  }
}

/**
 * isCommentOwner: Determine whether current user owns the comment
 * - Supports both shapes: comment.user_id and comment.user.id
 * - Uses Number() coercion to tolerate string/number mismatches
 */
function isCommentOwner(me: User | undefined, c: CommentType): boolean {
  const meId = (me as User | undefined)?.id
  const ownerId = (c as any).user_id ?? (c as any).user?.id
  return Number(meId) === Number(ownerId)
}
const SUBMIT_COOLDOWN_MS = 1200 // 1.2s 客户端冷却，防止连点

// MovieDetail: Premium movie detail page with interactions and paged comments
const MovieDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  const movieId = useMemo(() => Number(id), [id])
  const { isAuthenticated } = useAuth()
  const qc = useQueryClient()

  // WebSocket refs for write confirmation
  const wsRef = React.useRef<WebSocket | null>(null) // hold ws instance
  const shouldReconnectRef = React.useRef<boolean>(false) // control auto-reconnect
  const reconnectAttemptsRef = React.useRef<number>(0) // backoff counter

  // 防刷指纹与冷却
  const recentHashesRef = React.useRef<string[]>([])
  const lastSubmitAtRef = React.useRef<number>(0)

  const hashStr = (s: string) => {
    let h = 0
    for (let i = 0; i < s.length; i++) {
      h = (h << 5) - h + s.charCodeAt(i)
      h |= 0
    }
    return String(h)
  }

  // Fetch movie detail
  const { data: movie, isLoading } = useQuery<Movie>({
    queryKey: ['movie', movieId],
    queryFn: () => fetchMovieApi(movieId),
    enabled: Number.isFinite(movieId),
  })

  // Record view on mount (authenticated only)
  useEffect(() => {
    if (isAuthenticated && Number.isFinite(movieId)) {
      recordViewApi(movieId).catch(() => {})
    }
  }, [isAuthenticated, movieId])

  // Liked / Favorited state
  const { data: likedData } = useQuery({
    queryKey: ['movie', movieId, 'liked'],
    queryFn: () => isLikedApi(movieId),
    enabled: isAuthenticated && Number.isFinite(movieId),
  })
  const { data: favoritedData } = useQuery({
    queryKey: ['movie', movieId, 'favorited'],
    queryFn: () => isFavoritedApi(movieId),
    enabled: isAuthenticated && Number.isFinite(movieId),
  })

  // User rating
  const { data: myRating } = useQuery({
    queryKey: ['movie', movieId, 'myRating'],
    queryFn: () => getUserRatingApi(movieId),
    enabled: isAuthenticated && Number.isFinite(movieId),
  })

  // Current user profile for optimistic comments
  const { data: me } = useQuery<User>({
    queryKey: ['me'],
    queryFn: getMeApi,
    enabled: isAuthenticated,
  })

  // ---------- WS URL for write confirmations ----------
  const wsUrl = useMemo(() => buildWsUrl('/ws', `detail-${movieId}`), [movieId])

  // ---------- Connect WebSocket to receive write confirmations ----------
  useEffect(() => {
    if (!Number.isFinite(movieId)) return

    shouldReconnectRef.current = true

    const connect = () => {
      const ws = new WebSocket(wsUrl)
      wsRef.current = ws

      ws.onopen = () => {
        reconnectAttemptsRef.current = 0
      }

      ws.onerror = () => {
        // noop: errors handled on close
      }

      ws.onclose = () => {
        if (!shouldReconnectRef.current) return
        const attempt = Math.min(6, reconnectAttemptsRef.current + 1)
        reconnectAttemptsRef.current = attempt
        const delay = 300 * Math.pow(2, attempt)
        setTimeout(() => connect(), delay)
      }

      // Handle server events: write confirmations for optimistic flows
      ws.onmessage = (ev) => {
        try {
          const raw = JSON.parse(ev.data)
          // Support both shapes: { type, payload } and direct payload with event_type
          let payload: WriteConfirmationPayload | null = null
          if (raw && typeof raw === 'object') {
            if (raw.type && raw.payload) {
              const evt = raw as ServerEvent<WriteConfirmationPayload>
              payload = evt.payload || null
            } else if (raw.event_type && raw.client_id) {
              payload = raw as WriteConfirmationPayload
            }
          }
          if (!payload) return
          if (payload.event_type !== 'comment_created') return

          // On success: replace optimistic item by client_id with server id, then refresh
          if (payload.success && payload.resource_id) {
            qc.setQueryData(['movie', movieId, 'comments', 'paged'], (oldData: any) => {
              if (!oldData?.pages) return oldData
              const pages = oldData.pages.map((p: any) => {
                const items = Array.isArray(p.items)
                  ? p.items.map((c: any) =>
                      (c?.client_id && c.client_id === payload!.client_id)
                        ? { ...c, id: payload!.resource_id, client_id: undefined, timestamp: payload!.timestamp || c.timestamp }
                        : c
                    )
                  : p.items
                return { ...p, items }
              })
              return { ...oldData, pages }
            })
            // Ensure we have fresh data from server
            qc.invalidateQueries({ queryKey: ['movie', movieId, 'comments', 'paged'] })
            qc.invalidateQueries({ queryKey: ['me', 'comments'] })
          } else if (!payload.success) {
            // On failure: remove optimistic item and notify
            qc.setQueryData(['movie', movieId, 'comments', 'paged'], (oldData: any) => {
              if (!oldData?.pages) return oldData
              const pages = oldData.pages.map((p: any) => {
                const items = Array.isArray(p.items)
                  ? p.items.filter((c: any) => c?.client_id !== payload!.client_id)
                  : p.items
                return { ...p, items }
              })
              return { ...oldData, pages }
            })
            toast.error(payload.error_message || 'Failed to persist comment')
          }
        } catch {
          // ignore non-JSON messages
        }
      }
    }

    connect()

    return () => {
      shouldReconnectRef.current = false
      wsRef.current?.close()
      wsRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wsUrl, movieId])

  /**
   * Infinite comments
   * 兼容两类返回：
   *  1) { items, total, page, pageSize }
   *  2) { items, nextPage }  // 或 { items, next_page }
   */
  const {
    data: commentPages,
    isLoading: commentsLoading,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ['movie', movieId, 'comments', 'paged'],
    queryFn: ({ pageParam = 1 }: { pageParam?: number }) => fetchCommentsPagedApi(movieId, pageParam, 10),
    getNextPageParam: (lastPage: any, allPages: any[]) => {
      if (!lastPage) return undefined
      // 2) nextPage 风格
      const next = lastPage.nextPage ?? lastPage.next_page
      if (Number.isFinite(next)) return next

      // 1) total/page/pageSize 风格
      const page = Number(lastPage.page ?? allPages.length)
      const pageSize = Number(lastPage.pageSize ?? 10)
      const total = Number(lastPage.total ?? NaN)
      const itemsLen = Array.isArray(lastPage.items) ? lastPage.items.length : 0

      if (!Number.isNaN(total)) {
        const loaded = (allPages || []).reduce((acc, p: any) => acc + ((p?.items?.length) || 0), 0)
        if (loaded >= total) return undefined
      }

      if (itemsLen < pageSize) return undefined
      return page + 1
    },
    enabled: Number.isFinite(movieId),
    initialPageParam: 1,
  })

  // Flatten comments for rendering
  const flatComments: CommentType[] = useMemo(
    () => (commentPages?.pages || []).flatMap((p: any) => p?.items || []) as CommentType[],
    [commentPages]
  )

  // Local comment like states
  const [likedCommentIds, setLikedCommentIds] = useState<Set<number>>(new Set())
  const [commentLikeCounts, setCommentLikeCounts] = useState<Record<number, number>>({})

  // Storage key for persisting comment likes per user and movie
  const storageKey = useMemo(() => `commentLikes:${(me as User | undefined)?.id ?? 'guest'}:${movieId}`,[me, movieId])

  const readStoredLikes = (): number[] => {
    try {
      const raw = localStorage.getItem(storageKey)
      if (!raw) return []
      const arr = JSON.parse(raw)
      return Array.isArray(arr) ? (arr.filter((x) => Number.isFinite(x)) as number[]) : []
    } catch {
      return []
    }
  }
  const writeStoredLikes = (ids: Set<number> | number[]) => {
    try {
      const arr = Array.isArray(ids) ? ids : Array.from(ids)
      localStorage.setItem(storageKey, JSON.stringify(arr))
    } catch {}
  }

  // Seed local states from fetched pages to persist like icons across refresh
  useEffect(() => {
    const nextLiked = new Set<number>()
    const nextCounts: Record<number, number> = {}
    for (const page of (commentPages?.pages || [])) {
      for (const c of (page?.items || [])) {
        const id = (c as any).id as number
        const count = (c as any).like_count ?? 0
        if ((c as any).liked_by_me) nextLiked.add(id)
        nextCounts[id] = count
      }
    }
    const stored = readStoredLikes()
    for (const id of stored) nextLiked.add(id)

    setLikedCommentIds(nextLiked)
    setCommentLikeCounts(nextCounts)
    writeStoredLikes(nextLiked)
  }, [commentPages])

  // Mutation: Like movie
  const likeMut = useMutation({
    mutationFn: () => likeMovieApi(movieId),
    onMutate: async () => {
      await qc.cancelQueries({ queryKey: ['movie', movieId] })
      await qc.cancelQueries({ queryKey: ['movie', movieId, 'liked'] })
      const prevMovie = qc.getQueryData<Movie>(['movie', movieId])
      const prevLiked = qc.getQueryData<{ liked: boolean }>(['movie', movieId, 'liked'])
      if (prevMovie) {
        qc.setQueryData<Movie>(['movie', movieId], {
          ...prevMovie,
          like_count: (prevMovie.like_count ?? 0) + 1,
        })
      }
      qc.setQueryData(['movie', movieId, 'liked'], { liked: true })
      return { prevMovie, prevLiked }
    },
    onError: (_err, _v, ctx) => {
      if (ctx?.prevMovie) qc.setQueryData(['movie', movieId], ctx.prevMovie)
      if (ctx?.prevLiked) qc.setQueryData(['movie', movieId, 'liked'], ctx.prevLiked)
      toast.error('Failed to like the movie')
    },
    onSuccess: () => {
      toast.success('Liked the movie')
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['movie', movieId] })
      qc.invalidateQueries({ queryKey: ['movie', movieId, 'liked'] })
      qc.invalidateQueries({ queryKey: ['recommendations'] })
      qc.invalidateQueries({ queryKey: ['movies', 'popular'] })
      qc.invalidateQueries({ queryKey: ['me', 'likes'] })
    },
  })

  // Mutation: Unlike movie
  const unlikeMut = useMutation({
    mutationFn: () => unlikeMovieApi(movieId),
    onMutate: async () => {
      await qc.cancelQueries({ queryKey: ['movie', movieId] })
      await qc.cancelQueries({ queryKey: ['movie', movieId, 'liked'] })
      const prevMovie = qc.getQueryData<Movie>(['movie', movieId])
      const prevLiked = qc.getQueryData<{ liked: boolean }>(['movie', movieId, 'liked'])
      if (prevMovie) {
        qc.setQueryData<Movie>(['movie', movieId], {
          ...prevMovie,
          like_count: Math.max(0, (prevMovie.like_count ?? 0) - 1),
        })
      }
      qc.setQueryData(['movie', movieId, 'liked'], { liked: false })
      return { prevMovie, prevLiked }
    },
    onError: (_err, _v, ctx) => {
      if (ctx?.prevMovie) qc.setQueryData(['movie', movieId], ctx.prevMovie)
      if (ctx?.prevLiked) qc.setQueryData(['movie', movieId, 'liked'], ctx.prevLiked)
      toast.error('Failed to unlike the movie')
    },
    onSuccess: () => {
      toast.success('Unliked the movie')
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['movie', movieId] })
      qc.invalidateQueries({ queryKey: ['movie', movieId, 'liked'] })
      qc.invalidateQueries({ queryKey: ['recommendations'] })
      qc.invalidateQueries({ queryKey: ['movies', 'popular'] })
      qc.invalidateQueries({ queryKey: ['me', 'likes'] })
    },
  })

  // Mutation: Favorite / Unfavorite
  const favMut = useMutation({
    mutationFn: () => favoriteMovieApi(movieId),
    onMutate: async () => {
      await qc.cancelQueries({ queryKey: ['movie', movieId, 'favorited'] })
      const prevFavorited = qc.getQueryData<{ favorited: boolean }>(['movie', movieId, 'favorited'])
      qc.setQueryData(['movie', movieId, 'favorited'], { favorited: true })
      return { prevFavorited }
    },
    onError: (_err, _v, ctx) => {
      if (ctx?.prevFavorited) qc.setQueryData(['movie', movieId, 'favorited'], ctx.prevFavorited)
      toast.error('Failed to add to favorites')
    },
    onSuccess: () => {
      toast.success('Added to favorites')
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['movie', movieId, 'favorited'] })
      qc.invalidateQueries({ queryKey: ['recommendations'] })
      qc.invalidateQueries({ queryKey: ['movies', 'popular'] })
      qc.invalidateQueries({ queryKey: ['me', 'favorites'] })
    },
  })
  const unfavMut = useMutation({
    mutationFn: () => unfavoriteMovieApi(movieId),
    onMutate: async () => {
      await qc.cancelQueries({ queryKey: ['movie', movieId, 'favorited'] })
      const prevFavorited = qc.getQueryData<{ favorited: boolean }>(['movie', movieId, 'favorited'])
      qc.setQueryData(['movie', movieId, 'favorited'], { favorited: false })
      return { prevFavorited }
    },
    onError: (_err, _v, ctx) => {
      if (ctx?.prevFavorited) qc.setQueryData(['movie', movieId, 'favorited'], ctx.prevFavorited)
      toast.error('Failed to remove from favorites')
    },
    onSuccess: () => {
      toast.success('Removed from favorites')
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['movie', movieId, 'favorited'] })
      qc.invalidateQueries({ queryKey: ['recommendations'] })
      qc.invalidateQueries({ queryKey: ['movies', 'popular'] })
      qc.invalidateQueries({ queryKey: ['me', 'favorites'] })
    },
  })

  // Mutation: Rate movie
  const rateMut = useMutation({
    mutationFn: (rating: number) => rateMovieApi(movieId, rating),
    onMutate: async (rating: number) => {
      await qc.cancelQueries({ queryKey: ['movie', movieId, 'myRating'] })
      const prevMyRating = qc.getQueryData<{ rating: number }>(['movie', movieId, 'myRating'])
      qc.setQueryData(['movie', movieId, 'myRating'], { rating })
      return { prevMyRating }
    },
    onError: (_err, _v, ctx) => {
      if (ctx?.prevMyRating) qc.setQueryData(['movie', movieId, 'myRating'], ctx.prevMyRating)
      toast.error('Failed to submit rating')
    },
    onSuccess: () => {
      toast.success('Rating submitted')
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['movie', movieId] })
      qc.invalidateQueries({ queryKey: ['movie', movieId, 'myRating'] })
      qc.invalidateQueries({ queryKey: ['recommendations'] })
      qc.invalidateQueries({ queryKey: ['movies', 'popular'] })
    },
  })

  // Mutation: Create comment (optimistic, 替换临时项)
  const commentMut = useMutation({
    // Send content with clientId for idempotency
    mutationFn: (vars: { content: string; clientId: string }) => createCommentApi(movieId, vars.content, vars.clientId),
    onMutate: async (vars: { content: string; clientId: string }) => {
      const content = vars.content
      const clientId = vars.clientId
      // 客户端冷却：同一段时间禁止再提交
      const now = Date.now()
      if (now - lastSubmitAtRef.current < SUBMIT_COOLDOWN_MS) {
        throw new Error('Submitting too fast')
      }
      lastSubmitAtRef.current = now

      // 文本去重（短窗口）
      const sig = hashStr(content.trim())
      if (recentHashesRef.current.includes(sig)) {
        throw new Error('Duplicate comment')
      }
      recentHashesRef.current = [sig, ...recentHashesRef.current].slice(0, 20)

      await qc.cancelQueries({ queryKey: ['movie', movieId, 'comments', 'paged'] })
      const prev = qc.getQueryData<any>(['movie', movieId, 'comments', 'paged'])
      const tempId = -Date.now()

      const optimistic: Partial<CommentType> & { id: number } = {
        id: tempId,
        movie_id: movieId,
        content,
        user_id: me?.id ?? 0,
        timestamp: new Date().toISOString(),
        user: me as User,
        client_id: clientId,
      }

      qc.setQueryData(['movie', movieId, 'comments', 'paged'], (oldData: any) => {
        if (!oldData?.pages?.length) {
          return { pageParams: [1], pages: [{ items: [optimistic], total: (oldData?.pages?.[0]?.total ?? 0) + 1 }] }
        }
        const pages = [...oldData.pages]
        const first = pages[0]
        const newFirst = { ...first, items: [optimistic, ...(first.items || [])] }
        pages[0] = newFirst
        return { ...oldData, pages }
      })
      return { prev, tempId }
    },
    onError: (err: any, _v, ctx) => {
      if (String(err?.message || '').includes('Submitting too fast')) {
        toast.warning('You are commenting too fast')
        return
      }
      if (String(err?.message || '').includes('Duplicate comment')) {
        toast.warning('Duplicate comment')
        return
      }
      if (ctx?.prev) qc.setQueryData(['movie', movieId, 'comments', 'paged'], ctx.prev)
      toast.error('Failed to post comment')
    },
    onSuccess: (serverComment: any, _content: string, ctx) => {
      // 用后端返回替换临时项（确保 ID、like_count、时间等一致）
      if (!ctx?.tempId) return
      qc.setQueryData(['movie', movieId, 'comments', 'paged'], (oldData: any) => {
        if (!oldData?.pages) return oldData
        const pages = oldData.pages.map((p: any) => {
          if (!Array.isArray(p.items)) return p
          const items = p.items.map((c: any) => (c.id === ctx.tempId ? { ...(serverComment || c) } : c))
          return { ...p, items }
        })
        return { ...oldData, pages }
      })
      toast.success('Comment posted')
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['movie', movieId, 'comments', 'paged'] })
      qc.invalidateQueries({ queryKey: ['me', 'comments'] })
    },
  })

  // Mutation: Like / Unlike a comment (optimistic)
  const likeCommentMut = useMutation({
    mutationFn: (commentId: number) => likeCommentApi(commentId),
    onMutate: async (commentId: number) => {
      setLikedCommentIds((prev) => {
        const s = new Set(prev)
        s.add(commentId)
        writeStoredLikes(s)
        return s
      })
      setCommentLikeCounts((prev) => ({ ...prev, [commentId]: (prev[commentId] || 0) + 1 }))
    },
    onError: () => {
      toast.error('Failed to like comment')
    },
    onSuccess: (res, commentId) => {
      setCommentLikeCounts((prev) => ({ ...prev, [commentId]: (res as any).like_count }))
    },
  })
  const unlikeCommentMut = useMutation({
    mutationFn: (commentId: number) => unlikeCommentApi(commentId),
    onMutate: async (commentId: number) => {
      setLikedCommentIds((prev) => {
        const s = new Set(prev)
        s.delete(commentId)
        writeStoredLikes(s)
        return s
      })
      setCommentLikeCounts((prev) => ({ ...prev, [commentId]: Math.max(0, (prev[commentId] || 0) - 1) }))
    },
    onError: () => {
      toast.error('Failed to unlike comment')
    },
    onSuccess: (res, commentId) => {
      setCommentLikeCounts((prev) => ({ ...prev, [commentId]: (res as any).like_count }))
    },
  })

  // Mutation: Delete a comment (author only)
  const deleteCommentMut = useMutation({
    mutationFn: (commentId: number) => deleteCommentApi(commentId),
    onMutate: async (commentId: number) => {
      await qc.cancelQueries({ queryKey: ['movie', movieId, 'comments', 'paged'] })
      const prev = qc.getQueryData<any>(['movie', movieId, 'comments', 'paged'])
      qc.setQueryData(['movie', movieId, 'comments', 'paged'], (oldData: any) => {
        if (!oldData?.pages) return oldData
        const pages = oldData.pages.map((p: any) => ({ ...p, items: (p.items || []).filter((c: CommentType) => c.id !== commentId) }))
        return { ...oldData, pages }
      })
      return { prev }
    },
    onError: (_err, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(['movie', movieId, 'comments', 'paged'], ctx.prev)
      toast.error('Failed to delete comment')
    },
    onSuccess: () => {
      toast.success('Comment deleted')
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['movie', movieId, 'comments', 'paged'] })
      qc.invalidateQueries({ queryKey: ['me', 'comments'] })
    },
  })

  const [commentText, setCommentText] = useState('')

  if (isLoading || !movie) {
    return (
      <div className="max-w-7xl mx-auto p-6">
        <div className="glass rounded-2xl p-8 animate-pulse h-72" />
      </div>
    )
  }

  const liked = (likedData as any)?.liked
  const favorited = (favoritedData as any)?.favorited
  const avgDisplay = typeof movie.average_rating === 'number' ? movie.average_rating.toFixed(2) : '0.00'
  const currentRating = typeof (myRating as any)?.rating === 'number' ? (myRating as any).rating : 0
  const poster = (movie as any).poster_url as string | undefined
  const fallbackPoster = `https://picsum.photos/seed/movie-${movie.movie_id}/800/1200`
  const imgSrc = poster && poster.trim().length > 0 ? poster : fallbackPoster

  return (
    <div className="max-w-7xl mx-auto p-6 pb-36 md:pb-40"> {/* 增加底部 padding 以免被悬浮输入框遮挡 */}
      {/* Premium hero banner */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4 }}
        whileHover={{ scale: 1.002 }}
        className="relative mb-6 h-56 md:h-72 w-full overflow-hidden rounded-2xl border border-white/15 shadow-[0_20px_60px_-20px_rgba(59,130,246,0.25)]"
      >
        <div
          className="absolute inset-0 bg-center bg-cover transition-transform duration-700 will-change-transform"
          onMouseMove={(e) => {
            const target = e.currentTarget as HTMLDivElement
            const rect = target.getBoundingClientRect()
            const offsetX = ((e.clientX - rect.left) / rect.width - 0.5) * 2
            const offsetY = ((e.clientY - rect.top) / rect.height - 0.5) * 2
            target.style.transform = `scale(1.03) translate(${offsetX * 6}px, ${offsetY * 4}px)`
          }}
          onMouseLeave={(e) => {
            const target = e.currentTarget as HTMLDivElement
            target.style.transform = 'scale(1) translate(0px, 0px)'
          }}
          style={{ backgroundImage: `url(${imgSrc})` }}
        />
        <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-black/30 to-transparent" />
        <div className="relative z-10 h-full flex items-end">
          <div className="p-6 md:p-8">
            <h1 className="text-2xl md:text-3xl font-semibold text-white drop-shadow-[0_2px_8px_rgba(0,0,0,0.4)]">{movie.title}</h1>
            {movie.tagline && (
              <p className="mt-1 text-white/80 text-sm md:text-base">{movie.tagline}</p>
            )}
            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs md:text-sm text-white/90">
              <span className="px-2.5 py-1 rounded-lg bg-white/10 border border-white/20 backdrop-blur-sm flex items-center gap-1.5">
                <Star className="h-4 w-4 text-amber-300" /> {avgDisplay}
              </span>
              {movie.view_count != null && (
                <span className="px-2.5 py-1 rounded-lg bg-white/10 border border-white/20 backdrop-blur-sm flex items-center gap-1.5">
                  <Eye className="h-4 w-4 text-blue-300" /> {movie.view_count}
                </span>
              )}
              {movie.like_count != null && (
                <span className="px-2.5 py-1 rounded-lg bg-white/10 border border-white/20 backdrop-blur-sm flex items-center gap-1.5">
                  <Heart className="h-4 w-4 text-rose-300" /> {movie.like_count}
                </span>
              )}
            </div>
          </div>
        </div>
      </motion.div>

      <div className="glass rounded-2xl p-6 md:p-8">
        <div className="grid grid-cols-1 md:grid-cols-[300px_1fr] gap-6">
          {imgSrc ? (
            <img
              src={imgSrc}
              alt={movie.title}
              className="w-full h-[420px] object-cover rounded-xl border border-white/20"
              onError={(e) => {
                const target = e.currentTarget as HTMLImageElement
                if (target.src !== fallbackPoster) target.src = fallbackPoster
              }}
            />
          ) : (
            <div className="w-full h-[420px] rounded-xl bg-white/30 dark:bg-neutral-800/50 border border-white/20 flex items-center justify-center text-neutral-500">No Image</div>
          )}

          <div className="flex-1">
            <h2 className="text-3xl font-semibold text-neutral-900 dark:text-white leading-tight">{movie.title}</h2>
            <p className="mt-1 text-sm text-neutral-600 dark:text-neutral-400">{Array.isArray(movie.genres) ? (movie.genres as unknown as string[]).join(', ') : movie.genres}</p>

            {/* Stats chips with icons */}
            <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
              <span className="px-2.5 py-1 rounded-lg bg-white/60 dark:bg-neutral-800/60 border border-white/20 flex items-center gap-1.5">
                <Star className="h-4 w-4 text-amber-400" /> {avgDisplay}
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-white/60 dark:bg-neutral-800/60 border border-white/20 flex items-center gap-1.5">
                <Heart className="h-4 w-4 text-rose-400" /> {movie.like_count ?? 0}
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-white/60 dark:bg-neutral-800/60 border border-white/20 flex items-center gap-1.5">
                <Eye className="h-4 w-4 text-blue-400" /> {movie.view_count ?? 0}
              </span>
            </div>

            <p className="mt-4 text-neutral-800 dark:text-neutral-200 leading-relaxed">{movie.overview || 'No overview available.'}</p>

            {/* Metadata grid */}
            <div className="mt-6 grid grid-cols-2 md:grid-cols-3 gap-3 text-sm">
              {movie.release_date && (
                <div className="flex items-center gap-2 rounded-lg bg-white/50 dark:bg-neutral-800/50 border border-white/20 px-3 py-2">
                  <Calendar className="h-4 w-4 text-neutral-500" />
                  <span className="text-neutral-700 dark:text-neutral-300">{movie.release_date}</span>
                </div>
              )}
              {typeof movie.runtime === 'number' && movie.runtime > 0 && (
                <div className="flex items-center gap-2 rounded-lg bg-white/50 dark:bg-neutral-800/50 border border-white/20 px-3 py-2">
                  <Clock className="h-4 w-4 text-neutral-500" />
                  <span className="text-neutral-700 dark:text-neutral-300">{movie.runtime} min</span>
                </div>
              )}
              {movie.languages && (
                <div className="flex items-center gap-2 rounded-lg bg-white/50 dark:bg-neutral-800/50 border border-white/20 px-3 py-2">
                  <Globe className="h-4 w-4 text-neutral-500" />
                  <span className="text-neutral-700 dark:text-neutral-300">{movie.languages}</span>
                </div>
              )}
              {movie.director && (
                <div className="flex items-center gap-2 rounded-lg bg-white/50 dark:bg-neutral-800/50 border border-white/20 px-3 py-2">
                  <Users className="h-4 w-4 text-neutral-500" />
                  <span className="text-neutral-700 dark:text-neutral-300">{movie.director}</span>
                </div>
              )}
              {(movie.production_companies || movie.production_countries) && (
                <div className="flex items-center gap-2 rounded-lg bg-white/50 dark:bg-neutral-800/50 border border-white/20 px-3 py-2">
                  <Clapperboard className="h-4 w-4 text-neutral-500" />
                  <span className="text-neutral-700 dark:text-neutral-300">{movie.production_companies || movie.production_countries}</span>
                </div>
              )}
              {movie.homepage && (
                <a href={movie.homepage} target="_blank" rel="noreferrer" className="flex items-center gap-2 rounded-lg bg-white/50 dark:bg-neutral-800/50 border border-white/20 px-3 py-2 hover:bg-white/70 dark:hover:bg-neutral-800/70 transition-colors">
                  <Globe className="h-4 w-4 text-neutral-500" />
                  <span className="text-blue-600 dark:text-blue-400 underline">Official Site</span>
                </a>
              )}
            </div>

            {/* Keyword and cast chips */}
            {(movie.keywords || movie.cast) && (
              <div className="mt-4 space-y-3">
                {movie.keywords && (
                  <div>
                    <div className="text-xs font-medium text-neutral-600 dark:text-neutral-400 mb-1">Keywords</div>
                    <div className="flex flex-wrap gap-2">
                      {(movie.keywords || '')
                        .split(',')
                        .map(k => k.trim())
                        .filter(Boolean)
                        .slice(0, 10)
                        .map((k, i) => (
                          <span key={`${k}-${i}`} className="px-2.5 py-1 rounded-full text-xs bg-white/60 dark:bg-white/10 border border-white/20 text-neutral-700 dark:text-neutral-300 hover:bg-white/80 dark:hover:bg-white/15 transition-colors">
                            {k}
                          </span>
                        ))}
                    </div>
                  </div>
                )}
                {movie.cast && (
                  <div>
                    <div className="text-xs font-medium text-neutral-600 dark:text-neutral-400 mb-1">Cast</div>
                    <div className="flex flex-wrap gap-2">
                      {(movie.cast || '')
                        .split(',')
                        .map(c => c.trim())
                        .filter(Boolean)
                        .slice(0, 8)
                        .map((c, i) => (
                          <span key={`${c}-${i}`} className="px-2.5 py-1 rounded-full text-xs bg-white/60 dark:bg-white/10 border border-white/20 text-neutral-700 dark:text-neutral-300 hover:bg-white/80 dark:hover:bg-white/15 transition-colors">
                            {c}
                          </span>
                        ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {isAuthenticated && (
              <div className="mt-5 flex flex-wrap items-center gap-3">
                {/* Like button */}
                <motion.button
                  whileHover={{ y: -2 }}
                  whileTap={{ scale: 0.98 }}
                  onClick={() => (liked ? unlikeMut.mutate() : likeMut.mutate())}
                  disabled={likeMut.isPending || unlikeMut.isPending}
                  className={`px-3 py-2 rounded-xl text-sm border flex items-center gap-1.5 transition-transform ${liked ? 'bg-rose-500/90 text-white border-rose-500' : 'bg-white/60 dark:bg-neutral-800/60 text-neutral-900 dark:text-neutral-100 border-white/20'} ${likeMut.isPending || unlikeMut.isPending ? 'opacity-60 cursor-not-allowed' : ''}`}
                  aria-label={liked ? 'Unlike' : 'Like'}
                  title={liked ? 'Unlike' : 'Like'}
                >
                  <Heart className={`h-4 w-4 ${liked ? 'text-white' : 'text-rose-500'}`} /> {liked ? 'Liked' : 'Like'}
                </motion.button>

                {/* Favorite button */}
                <motion.button
                  whileHover={{ y: -2 }}
                  whileTap={{ scale: 0.98 }}
                  onClick={() => (favorited ? unfavMut.mutate() : favMut.mutate())}
                  disabled={favMut.isPending || unfavMut.isPending}
                  className={`px-3 py-2 rounded-xl text-sm border flex items-center gap-1.5 transition-transform ${favorited ? 'bg-yellow-500/90 text-white border-yellow-500' : 'bg-white/60 dark:bg-neutral-800/60 text-neutral-900 dark:text-neutral-100 border-white/20'} ${favMut.isPending || unfavMut.isPending ? 'opacity-60 cursor-not-allowed' : ''}`}
                  aria-label={favorited ? 'Unfavorite' : 'Favorite'}
                  title={favorited ? 'Unfavorite' : 'Favorite'}
                >
                  <Bookmark className={`h-4 w-4 ${favorited ? 'text-white' : 'text-yellow-500'}`} /> {favorited ? 'Saved' : 'Save'}
                </motion.button>

                {/* Star rating (1-5) */}
                <div className="flex items-center gap-1 ml-2">
                  <span className="text-sm text-neutral-700 dark:text-neutral-300 mr-1">Your rating:</span>
                  {[1, 2, 3, 4, 5].map((r) => (
                    <motion.button
                      key={r}
                      whileHover={{ scale: 1.05 }}
                      whileTap={{ scale: 0.95 }}
                      onClick={() => rateMut.mutate(r)}
                      disabled={rateMut.isPending}
                      className={`w-8 h-8 rounded-full border border-white/20 bg-white/60 dark:bg-neutral-800/60 flex items-center justify-center transition-transform ${rateMut.isPending ? 'opacity-60 cursor-not-allowed' : ''}`}
                      aria-label={`Rate ${r}`}
                      title={`Rate ${r}`}
                    >
                      <Star className={`h-4 w-4 ${currentRating >= r ? 'text-amber-400' : 'text-neutral-400'}`} fill={currentRating >= r ? 'currentColor' : 'none'} />
                    </motion.button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Comments */}
        <div className="mt-8 relative">
          <h3 className="text-lg font-semibold text-neutral-900 dark:text-white">Comments</h3>

          {/* Comments list */}
          <div className="mt-3 space-y-3">
            <AnimatePresence initial={false}>
              {commentsLoading ? (
                <div className="text-sm text-neutral-600 dark:text-neutral-400">Loading comments...</div>
              ) : flatComments.length ? (
                flatComments.map((c) => (
                  <motion.div
                    key={c.id}
                    layout
                    layoutId={`comment-${c.id}`} // 帮助替换临时项时的平滑过渡
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -8 }}
                    transition={{ type: 'spring', stiffness: 320, damping: 26 }}
                    className="mt-3 rounded-lg border border-white/15 bg-white/60 dark:bg-neutral-800/50 p-3"
                  >
                    <div className="flex items-start gap-3">
                      {/* Avatar placeholder */}
                      <div className="w-9 h-9 rounded-full bg-gradient-to-br from-blue-500/40 to-purple-500/40 border border-white/30 shadow-inner" />

                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between">
                          <div className="truncate text-sm font-medium text-neutral-900 dark:text-white">
                            {c.user?.nickname || `User #${c.user_id}`}
                          </div>
                          <div className="text-xs text-neutral-500 dark:text-neutral-400" title={new Date(c.timestamp).toLocaleString()}>
                            {formatRelativeTime(c.timestamp)}
                          </div>
                        </div>
                        <div className="mt-1 text-sm text-neutral-700 dark:text-neutral-300 whitespace-pre-wrap break-words">
                          {c.content}
                        </div>

                        {/* Actions: like / delete */}
                        <div className="mt-2 flex items-center gap-3">
                          <button
                            onClick={() => {
                              if (!isAuthenticated) return toast.error('Please login to like')
                              const isLiked = likedCommentIds.has(c.id)
                              isLiked ? unlikeCommentMut.mutate(c.id) : likeCommentMut.mutate(c.id)
                            }}
                            className={`inline-flex items-center gap-1.5 text-xs px-2 py-1 rounded-lg border transition ${likedCommentIds.has(c.id) ? 'bg-rose-500/90 text-white border-rose-500' : 'bg-white/50 dark:bg-neutral-800/50 text-neutral-700 dark:text-neutral-300 border-white/20 hover:bg-white/70 dark:hover:bg-neutral-800/70'}`}
                            aria-label="Like comment"
                            title="Like comment"
                          >
                            <Heart className={`h-3.5 w-3.5 ${likedCommentIds.has(c.id) ? 'text-white' : 'text-rose-500'}`} />
                            <span>{commentLikeCounts[c.id] ?? (c as any).like_count ?? 0}</span>
                          </button>

                          {isCommentOwner(me, c) && (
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
                          )}
                        </div>
                      </div>
                    </div>
                  </motion.div>
                ))
              ) : (
                <div className="text-sm text-neutral-600 dark:text-neutral-400">No comments yet</div>
              )}
            </AnimatePresence>

            {/* Load more button（更健壮的 hasNextPage 判断已在 getNextPageParam） */}
            {hasNextPage && (
              <div className="pt-2">
                <motion.button
                  whileHover={{ scale: isFetchingNextPage ? 1 : 1.03 }}
                  whileTap={{ scale: isFetchingNextPage ? 1 : 0.97 }}
                  onClick={() => fetchNextPage()}
                  disabled={isFetchingNextPage}
                  className={`px-3 py-1.5 text-sm rounded-lg border bg-white/60 dark:bg-neutral-800/60 border-white/20 text-neutral-900 dark:text-neutral-100 hover:bg-white/70 dark:hover:bg-neutral-800/70 transition-colors ${isFetchingNextPage ? 'opacity-60 cursor-not-allowed' : ''}`}
                  aria-label="Load more comments"
                  title="Load more comments"
                >
                  {isFetchingNextPage ? 'Loading...' : 'Load more'}
                </motion.button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 悬浮输入框：固定在页面底部，宽度自适应，避免遮挡已在外层 pb-36 处理 */}
      <form
        className="fixed left-1/2 -translate-x-1/2 bottom-5 w-[min(900px,92vw)] z-40"
        onSubmit={(e) => {
          e.preventDefault()
          if (!isAuthenticated) return toast.error('Please login to comment')
          const text = commentText.trim()
          if (!text) return
          const clientId = crypto.randomUUID() // generate idempotency key for optimistic item
          commentMut.mutate({ content: text, clientId }, { onSuccess: () => setCommentText('') })
        }}
      >
        <div className="flex items-center gap-2 bg-white/90 dark:bg-neutral-900/90 border border-white/20 dark:border-white/10 backdrop-blur-md rounded-xl p-2 shadow-[0_8px_30px_rgba(0,0,0,0.20)]">
          <input
            value={commentText}
            onChange={(e) => setCommentText(e.target.value)}
            placeholder={isAuthenticated ? 'Write a comment...' : 'Login to comment'}
            className="flex-1 bg-transparent outline-none text-sm text-neutral-900 dark:text-neutral-100 placeholder:text-neutral-400 px-2"
            disabled={!isAuthenticated}
            aria-label="Comment input"
          />
          <motion.button
            whileTap={{ scale: 0.97 }}
            type="submit"
            disabled={!isAuthenticated || !commentText.trim() || commentMut.isPending}
            className={`px-3 py-1.5 rounded-lg text-sm border ${(!isAuthenticated || !commentText.trim() || commentMut.isPending) ? 'opacity-60 cursor-not-allowed' : ''} bg-blue-600 text-white border-blue-500 hover:bg-blue-500 transition-colors`}
            aria-label="Send comment"
            title="Send comment"
          >
            {commentMut.isPending ? 'Posting...' : 'Send'}
          </motion.button>
        </div>
      </form>
    </div>
  )
}

export default MovieDetail
