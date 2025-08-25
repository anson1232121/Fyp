import axios from 'axios'
import type { AxiosError, AxiosInstance } from 'axios'
import type {
  Movie,
  User,
  Comment as CommentType,
  RegisterRequest,
  InteractionResponse,
  ApiListResponse,
} from '../types'

// WebSocket write confirmation payload for optimistic operations
export interface WriteConfirmationPayload {
  // server event type, e.g., "comment_created"
  event_type: string
  // the client-generated id used for idempotency
  client_id: string
  // created/updated resource id
  resource_id?: number
  // operation success or failure
  success: boolean
  // optional error message from server
  error_message?: string
  // ISO timestamp from server
  timestamp: string
}
export interface ServerEvent<T = unknown> {
  type: string
  payload: T
}

// Create configured Axios instance for API communication
export const createApiClient = (): AxiosInstance => {
  const baseURL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
  const instance = axios.create({ baseURL, timeout: 10000 })

  // Attach Authorization header if token exists
  instance.interceptors.request.use((config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers = config.headers || {}
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  })

  // Centralized error logging
  instance.interceptors.response.use(
    (res) => res,
    (error: AxiosError) => {
      console.error('API Error:', error.message)
      throw error
    }
  )

  return instance
}

// Helper to build WS URL (shared by Chat and other pages)
export function buildWsUrl(path = '/ws', sessionId = 'default'): string {
  const api = import.meta.env.VITE_API_URL || 'http://localhost:8000'
  const base = api.replace('http', 'ws').replace(/\/$/, '')
  const token = localStorage.getItem('token') || 'public'
  return `${base}${path}?token=${encodeURIComponent(token)}&session_id=${encodeURIComponent(sessionId)}`
}

// Singleton API client
export const api = createApiClient()

// Helper GET wrapper with generic typing
export async function apiGet<T>(url: string, params?: Record<string, unknown>): Promise<T> {
  const { data } = await api.get<T>(url, { params })
  return data
}

// Helper POST wrapper with generic typing
export async function apiPost<T, B = unknown>(url: string, body?: B): Promise<T> {
  const { data } = await api.post<T>(url, body)
  return data
}

// Helper DELETE wrapper with generic typing
export async function apiDelete<T>(url: string): Promise<T> {
  // Performs a DELETE request and returns typed response
  const { data } = await api.delete<T>(url)
  return data
}

// -------- Auth Endpoints --------
// Register a new user
export async function registerUser(body: RegisterRequest): Promise<User> {
  // Calls FastAPI /auth/register to create a user
  return apiPost<User, RegisterRequest>('/auth/register', body)
}

// -------- Movies & Recommendations --------
// Fetch movies list (basic)
export async function fetchMoviesApi(skip = 0, limit = 100): Promise<Movie[]> {
  return apiGet<Movie[]>('/movies', { skip, limit })
}

// Fetch a single movie
export async function fetchMovieApi(id: number): Promise<Movie> {
  return apiGet<Movie>(`/movies/${id}`)
}

// Popular movies
export async function fetchPopularMoviesApi(): Promise<Movie[]> {
  return apiGet<Movie[]>('/movies/popular')
}

// Search movies via backend semantic search
export async function searchMoviesApi(query: string, k = 10): Promise<Movie[]> {
  return apiGet<Movie[]>('/movies/search/', { query, k })
}

// Recommendation endpoints (require auth)
export async function fetchContentBasedApi(): Promise<Movie[]> {
  return apiGet<Movie[]>('/recommend/content-based')
}
export async function fetchCollaborativeApi(): Promise<Movie[]> {
  return apiGet<Movie[]>('/recommend/collaborative')
}
export async function fetchHybridApi(k = 10, alpha = 0.5): Promise<Movie[]> {
  return apiGet<Movie[]>('/recommend/hybrid', { k, alpha })
}

// -------- Interactions (require auth) --------
// Like a movie
export async function likeMovieApi(movieId: number): Promise<InteractionResponse> {
  return apiPost<InteractionResponse>(`/movies/${movieId}/like`)
}
// Unlike a movie
export async function unlikeMovieApi(movieId: number): Promise<InteractionResponse> {
  return apiPost<InteractionResponse>(`/movies/${movieId}/unlike`)
}
// Favorite a movie
export async function favoriteMovieApi(movieId: number): Promise<InteractionResponse> {
  return apiPost<InteractionResponse>(`/movies/${movieId}/favorite`)
}
// Unfavorite a movie
export async function unfavoriteMovieApi(movieId: number): Promise<InteractionResponse> {
  return apiPost<InteractionResponse>(`/movies/${movieId}/unfavorite`)
}
// Check liked status
export async function isLikedApi(movieId: number): Promise<{ liked: boolean }> {
  return apiGet<{ liked: boolean }>(`/movies/${movieId}/liked`)
}
// Check favorited status
export async function isFavoritedApi(movieId: number): Promise<{ favorited: boolean }> {
  return apiGet<{ favorited: boolean }>(`/movies/${movieId}/favorited`)
}
// Rate a movie
export async function rateMovieApi(movieId: number, rating: number): Promise<InteractionResponse> {
  return apiPost<InteractionResponse, { rating: number }>(`/movies/${movieId}/rate`, { rating })
}
// Get current user rating
export async function getUserRatingApi(movieId: number): Promise<{ rating: number | null }> {
  return apiGet<{ rating: number | null }>(`/movies/${movieId}/rating`)
}
// Record a view interaction
export async function recordViewApi(movieId: number): Promise<{ message: string }> {
  return apiPost<{ message: string }>(`/movies/${movieId}/view`)
}

// -------- Comments (Interactions) --------
export async function likeCommentApi(commentId: number): Promise<{ like_count: number }> {
  // Like a comment and return updated like_count
  return apiPost<{ like_count: number }>(`/comments/${commentId}/like`)
}

export async function unlikeCommentApi(commentId: number): Promise<{ like_count: number }> {
  // Unlike a comment and return updated like_count
  return apiPost<{ like_count: number }>(`/comments/${commentId}/unlike`)
}

export async function deleteCommentApi(commentId: number): Promise<{ deleted?: number; message?: string }> {
  // Delete a comment by id (author only)
  return apiDelete<{ deleted?: number; message?: string }>(`/comments/${commentId}`)
}

// Paged comments for a movie (for infinite scroll)
export async function fetchCommentsPagedApi(
  movieId: number,
  page = 1,
  page_size = 10
): Promise<ApiListResponse<CommentType>> {
  // Fetch paginated comments list for a movie
  return apiGet<ApiListResponse<CommentType>>(`/comments/${movieId}/paged`, { page, page_size })
}

// -------- Me --------
export async function getMeApi(): Promise<User> {
  // Get current authenticated user profile
  return apiGet<User>('/users/me')
}

// Fetch comments for a movie
export async function fetchCommentsApi(movieId: number): Promise<CommentType[]> {
  return apiGet<CommentType[]>(`/comments/${movieId}`)
}

// Create a new comment (202 ACK with idempotency)
export async function createCommentApi(
  movieId: number,
  content: string,
  clientId?: string
): Promise<{ ack: boolean; client_id: string }> {
  // Generate a client id if not provided
  const cid = clientId || crypto.randomUUID()
  // Backend expects client_id for idempotency and returns 202 ACK
  return apiPost<{ ack: boolean; client_id: string }, { movie_id: number; content: string; client_id: string }>(
    `/comments`,
    { movie_id: movieId, content, client_id: cid }
  )
}

// -------- Users --------
// Fetch current user's liked movies
export async function fetchMyLikesApi(): Promise<Movie[]> {
  return apiGet<Movie[]>(`/users/me/likes`)
}
// Fetch current user's favorite movies
export async function fetchMyFavoritesApi(): Promise<Movie[]> {
  return apiGet<Movie[]>(`/users/me/favorites`)
}
// Fetch current user's comments (paginated optional)
export async function fetchMyCommentsApi(params?: { page?: number; page_size?: number }): Promise<ApiListResponse<CommentType>> {
  return apiGet<ApiListResponse<CommentType>>('/users/me/comments', params)
}