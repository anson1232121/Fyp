import React, { useEffect, useMemo, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { toast } from 'sonner'
import { Plus, Loader2, Wifi, WifiOff } from 'lucide-react'
import MovieCard from '../components/MovieCard'
import type { Movie } from '../types'

// ---------- Types ----------
interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  movies?: (Movie & { reason?: string })[]
}
interface ChatSession { id: string; name: string; createdAt: number }

// ---------- Helpers ----------
const LSK_SESSIONS = 'chat:sessions:v2'
const LSK_HISTORY = 'chat:history:v2'

const now = () => Date.now()
const uid = () => crypto.randomUUID()

const safeParse = <T,>(raw: string | null, fallback: T): T => {
  if (!raw) return fallback
  try { return JSON.parse(raw) as T } catch { return fallback }
}

function hashStr(s: string) {
  let h = 0
  for (let i = 0; i < s.length; i++) { h = (h << 5) - h + s.charCodeAt(i); h |= 0 }
  return String(h)
}

// Auto-scroll only when user is near the bottom
function useStickyScroll(containerRef: React.RefObject<HTMLDivElement>) {
  const stickToBottomRef = useRef(true)
  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const onScroll = () => {
      const threshold = 120 // px
      const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < threshold
      stickToBottomRef.current = atBottom
    }
    el.addEventListener('scroll', onScroll, { passive: true })
    return () => el.removeEventListener('scroll', onScroll)
  }, [containerRef])

  const scrollToBottom = (smooth = true) => {
    const el = containerRef.current
    if (!el) return
    if (!stickToBottomRef.current) return
    const behavior: ScrollBehavior = smooth ? 'smooth' : 'auto'
    requestAnimationFrame(() => { el.scrollTo({ top: el.scrollHeight, behavior }) })
  }
  return { scrollToBottom, stickToBottomRef }
}

// ---------- Component ----------
const ChatPro: React.FC = () => {
  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [messagesBySession, setMessagesBySession] = useState<Record<string, ChatMessage[]>>({})
  const [currentSessionId, setCurrentSessionId] = useState<string>('')

  const [input, setInput] = useState('')
  const [error, setError] = useState('')
  const [connecting, setConnecting] = useState(true)
  const [awaitingReply, setAwaitingReply] = useState(false)

  const wsRef = useRef<WebSocket | null>(null)
  const reconnectAttemptsRef = useRef(0)
  const shouldReconnectRef = useRef(true)

  const scrollAreaRef = useRef<HTMLDivElement | null>(null)
  const bottomRef = useRef<HTMLDivElement | null>(null)
  const { scrollToBottom } = useStickyScroll(scrollAreaRef)

  // Anti-spam: cooldown + recent duplicate guard
  const lastSubmitAtRef = useRef(0)
  const recentHashesRef = useRef<string[]>([])
  const SUBMIT_COOLDOWN_MS = 900

  // ---------- Bootstrap from localStorage ----------
  useEffect(() => {
    const s = safeParse<ChatSession[]>(localStorage.getItem(LSK_SESSIONS), [])
    const h = safeParse<Record<string, ChatMessage[]>>(localStorage.getItem(LSK_HISTORY), {})
    if (!s.length) {
      const firstId = uid()
      const first: ChatSession = { id: firstId, name: 'New chat', createdAt: now() }
      setSessions([first])
      setMessagesBySession({ [firstId]: [] })
      setCurrentSessionId(firstId)
    } else {
      setSessions(s)
      setMessagesBySession(h)
      setCurrentSessionId(s[0]?.id || '')
    }
  }, [])

  // Persist
  useEffect(() => { localStorage.setItem(LSK_SESSIONS, JSON.stringify(sessions)) }, [sessions])
  useEffect(() => { localStorage.setItem(LSK_HISTORY, JSON.stringify(messagesBySession)) }, [messagesBySession])

  // ---------- WS URL ----------
  const wsUrl = useMemo(() => {
    const api = import.meta.env.VITE_API_URL || 'http://localhost:8000'
    const base = api.replace('http', 'ws').replace(/\/$/, '')
    const token = localStorage.getItem('token') || 'public'
    const sid = currentSessionId || 'default'
    return `${base}/ws?token=${encodeURIComponent(token)}&session_id=${encodeURIComponent(sid)}`
  }, [currentSessionId])

  // ---------- Connect WS (with auto-reconnect) ----------
  useEffect(() => {
    if (!currentSessionId) return

    shouldReconnectRef.current = true
    setError('')
    setConnecting(true)

    const connect = () => {
      const ws = new WebSocket(wsUrl)
      wsRef.current = ws

      ws.onopen = () => {
        setConnecting(false)
        reconnectAttemptsRef.current = 0
      }
      ws.onerror = () => {
        setError('Connection error')
        setAwaitingReply(false)
      }
      ws.onclose = () => {
        setAwaitingReply(false)
        if (!shouldReconnectRef.current) return
        const attempt = Math.min(6, reconnectAttemptsRef.current + 1)
        reconnectAttemptsRef.current = attempt
        const delay = 300 * Math.pow(2, attempt) // 600..19200ms
        setTimeout(() => connect(), delay)
      }
      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data)
          if (data.error) {
            setError(data.error)
            toast.error(data.error)
            setAwaitingReply(false)
            return
          }
          const incomingMovies = Array.isArray(data.movies)
            ? (data.movies as any[]).map((m: any) => ({
                ...m,
                genres: typeof m.genres === 'string' ? m.genres.replaceAll('|', ', ') : m.genres,
                reason: m.reason || data?.explanations?.[m.movie_id] || data?.why?.[m.movie_id],
              }))
            : undefined

          const msg: ChatMessage = {
            id: uid(),
            role: 'assistant',
            content: data.content || '',
            movies: incomingMovies,
          }
          setMessagesBySession((prev) => ({
            ...prev,
            [currentSessionId]: [ ...(prev[currentSessionId] || []), msg ],
          }))
          // autoscroll
          scrollToBottom(true)
        } catch {
          setMessagesBySession((prev) => ({
            ...prev,
            [currentSessionId]: [ ...(prev[currentSessionId] || []), { id: uid(), role: 'assistant', content: String(ev.data) } ],
          }))
          scrollToBottom(true)
        } finally {
          setAwaitingReply(false)
        }
      }
    }

    connect()

    return () => {
      shouldReconnectRef.current = false
      wsRef.current?.close()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wsUrl, currentSessionId])

  // ---------- Derived ----------
  const currentMessages = messagesBySession[currentSessionId] || []

  // ---------- Actions ----------
  const createSession = () => {
    const id = uid()
    const s: ChatSession = { id, name: `Chat ${sessions.length + 1}`, createdAt: now() }
    setSessions((prev) => [s, ...prev])
    setMessagesBySession((prev) => ({ ...prev, [id]: [] }))
    // 小延时，给动画时间
    setTimeout(() => setCurrentSessionId(id), 50)
  }

  // removed: renameSession (unused)

  const handleSend = () => {
    const text = input.trim()
    if (!text) return
    const nowTs = now()
    if (nowTs - lastSubmitAtRef.current < SUBMIT_COOLDOWN_MS) {
      toast.warning('You are sending too fast')
      return
    }
    lastSubmitAtRef.current = nowTs

    const sig = hashStr(text)
    if (recentHashesRef.current.includes(sig)) {
      toast.warning('Duplicate message')
      return
    }
    recentHashesRef.current = [sig, ...recentHashesRef.current].slice(0, 20)

    const msg: ChatMessage = { id: uid(), role: 'user', content: text }
    setMessagesBySession((prev) => ({
      ...prev,
      [currentSessionId]: [ ...(prev[currentSessionId] || []), msg ],
    }))

    // Send to WS with inline history for better context if backend is stateless
    const ws = wsRef.current
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      toast.error('Not connected')
      return
    }

    const lastHistory = currentMessages.slice(-12).map(m => ({ role: m.role, content: m.content }))
    ws.send(JSON.stringify({ content: text, session_id: currentSessionId, history: lastHistory }))

    setInput('')
    setAwaitingReply(true)
    // Smooth scroll only if user near bottom; handled by hook on next render
  }

  // Keep bottom sentinel in view when we append assistant messages AND user is near bottom
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [awaitingReply])

  // ---------- UI ----------
  return (
    <div className="h-[calc(100vh-24px)] max-w-[1400px] mx-auto p-3 md:p-4">
      <div className="glass rounded-2xl overflow-hidden h-full flex border border-white/15 bg-white/40 dark:bg-neutral-900/40 backdrop-blur-md shadow-[0_30px_80px_-30px_rgba(59,130,246,0.35)]">
        {/* Sidebar */}
        <aside className="w-64 hidden md:flex flex-col border-r border-white/10 relative">
          <div className="sticky top-0 z-10 bg-white/60 dark:bg-neutral-900/60 backdrop-blur-md border-b border-white/10">
            <div className="p-3 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-neutral-900 dark:text-white">
                <span className="inline-flex size-2 rounded-full bg-emerald-400 mr-1" />
                Movie Chat
              </div>
              <motion.button
                whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.96 }}
                onClick={createSession}
                className="px-2.5 py-1.5 rounded-md text-xs bg-gradient-to-r from-blue-500 to-purple-600 text-white shadow-md flex items-center gap-1"
              >
                <Plus className="w-3.5 h-3.5"/> New
              </motion.button>
            </div>
          </div>
          <div className="flex-1 overflow-y-auto py-2 px-2 space-y-2">
            <AnimatePresence initial={false}>
              {sessions.map((s) => {
                const active = currentSessionId === s.id
                const lastPreview = (messagesBySession[s.id]?.at(-1)?.content || 'No messages yet')
                return (
                  <motion.button key={s.id}
                    layout
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -8 }}
                    onClick={() => setCurrentSessionId(s.id)}
                    className={`w-full text-left p-3 rounded-xl border transition group ${active ? 'bg-blue-600/90 text-white border-blue-500' : 'bg-white/60 dark:bg-neutral-800/60 text-neutral-800 dark:text-neutral-200 border-white/20 hover:bg-white/70 dark:hover:bg-neutral-800/70'}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="truncate font-medium text-sm">{s.name}</div>
                      <div className="text-[10px] opacity-70">{new Date(s.createdAt).toLocaleDateString()}</div>
                    </div>
                    <div className={`mt-1 text-[11px] line-clamp-2 ${active ? 'opacity-90' : 'opacity-80'}`}>{lastPreview}</div>
                  </motion.button>
                )
              })}
            </AnimatePresence>
          </div>
        </aside>

        {/* Main */}
        <section className="flex-1 flex flex-col">
          {/* Header */}
          <div className="h-12 px-4 md:px-6 flex items-center justify-between border-b border-white/10 bg-white/60 dark:bg-neutral-900/60 backdrop-blur-md">
            <div className="flex items-center gap-2">
              <h1 className="text-sm md:text-base font-semibold text-neutral-900 dark:text-white">AI Movie Chat</h1>
              <div className="text-[11px] text-neutral-600 dark:text-neutral-400 hidden md:block">Context-aware recommendations</div>
            </div>
            <div className="flex items-center gap-2 text-xs">
              {connecting ? (
                <span className="inline-flex items-center gap-1 text-amber-600"><Loader2 className="w-3.5 h-3.5 animate-spin" /> Connecting</span>
              ) : (
                <span className="inline-flex items-center gap-1 text-emerald-600"><Wifi className="w-3.5 h-3.5" /> Connected</span>
              )}
              {!!error && <span className="inline-flex items-center gap-1 text-rose-600"><WifiOff className="w-3.5 h-3.5" /> {error}</span>}
            </div>
          </div>

          {/* Messages */}
          <div ref={scrollAreaRef} className="flex-1 overflow-y-auto p-3 md:p-6 space-y-3">
            {currentMessages.map((m) => (
              <div key={m.id} className={m.role === 'user' ? 'text-right' : 'text-left'}>
                <motion.div
                  layout
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ type: 'spring', stiffness: 300, damping: 26 }}
                  className={`inline-block max-w-[820px] w-fit px-3 py-2 rounded-2xl text-sm ${m.role === 'user' ? 'bg-blue-600 text-white' : 'bg-white/70 dark:bg-neutral-800/70 border border-white/20 text-neutral-900 dark:text-neutral-100'}`}
                >
                  {m.role === 'assistant' ? (
                    <div className="space-y-3">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                      {Array.isArray(m.movies) && m.movies.length > 0 && (
                        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                          {m.movies.map((mv) => (
                            <motion.div key={`card-${mv.movie_id}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} whileHover={{ y: -2 }}>
                              <MovieCard movie={{ ...mv, genres: typeof mv.genres === 'string' ? mv.genres : (mv.genres as any) }} />
                              {mv.reason && (
                                <div className="mt-1 text-[11px] text-neutral-600 dark:text-neutral-300 bg-white/70 dark:bg-neutral-800/60 border border-white/20 rounded-md p-2">
                                  <span className="font-medium">Why: </span>{mv.reason}
                                </div>
                              )}
                            </motion.div>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : (
                    <span>{m.content}</span>
                  )}
                </motion.div>
              </div>
            ))}

            {awaitingReply && (
              <div className="text-left">
                <div className="inline-block max-w-[820px] w-fit px-3 py-2 rounded-2xl text-sm bg-white/70 dark:bg-neutral-800/70 border border-white/20 text-neutral-900 dark:text-neutral-100">
                  <div className="h-5 w-28 bg-gradient-to-r from-transparent via-neutral-300/50 to-transparent dark:via-neutral-700/50 animate-[shimmer_1.2s_infinite] rounded"/>
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Composer */}
          <div className="p-3 md:p-4 border-t border-white/10 bg-white/60 dark:bg-neutral-900/60 backdrop-blur-md">
            <div className="max-w-[980px] mx-auto flex gap-2">
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSend()}
                placeholder="Ask for a genre, mood, actor..."
                className="flex-1 px-3 py-2 rounded-xl border border-white/20 bg-white/80 dark:bg-neutral-800/80 text-neutral-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <motion.button
                whileHover={{ scale: 1.03 }}
                whileTap={{ scale: 0.97 }}
                onClick={handleSend}
                disabled={!input.trim() || connecting}
                className="px-4 py-2 rounded-xl bg-gradient-to-r from-blue-500 to-purple-600 text-white text-sm shadow-md disabled:opacity-60"
              >
                Send
              </motion.button>
            </div>
          </div>
        </section>
      </div>

      <style>{`
        @keyframes shimmer { 0%{background-position:-200px 0} 100%{background-position:200px 0} }
      `}</style>
    </div>
  )
}

export default ChatPro
