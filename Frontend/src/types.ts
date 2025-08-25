// Shared TypeScript interfaces for domain models

export interface Movie {
  movie_id: number
  title: string
  genres?: string
  overview?: string
  director?: string
  cast?: string
  keywords?: string
  release_date?: string
  tagline?: string
  homepage?: string
  popularity?: number
  vote_count?: number
  vote_average?: number
  runtime?: number
  production_companies?: string
  production_countries?: string
  languages?: string
  average_rating: number
  view_count: number
  like_count: number
  poster_url?: string
  recommender_type?: string
}

export interface User {
  id: number
  email: string
  nickname: string
  gender?: string
  age?: number
  occupation?: string
}

export interface Comment {
  id: number
  movie_id: number
  user_id: number
  content: string
  // optional client id for idempotency mapping between optimistic UI and server confirmation
  client_id?: string
  timestamp: string
  user: User
  like_count: number // server-calculated like count for this comment
  liked_by_me?: boolean // whether current user liked this comment (server provided)
}

export interface Interaction {
  id: number
  user_id: number
  movie_id: number
  action_type: string
  value?: number
  timestamp: string
}

export interface LoginRequest {
  username: string
  password: string
}

export interface RegisterRequest {
  email: string
  nickname: string
  password: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
}

export interface InteractionResponse {
  message: string
  created?: boolean
  deleted?: number
  rating?: number
}

export interface ChatMessage {
  content: string
  isUser: boolean
  timestamp: Date
}

export interface RecommendationSection {
  title: string
  type: 'popular' | 'content' | 'collaborative' | 'hybrid'
  movies: Movie[]
}

export interface ApiListResponse<T> {
  items: T[]
  total?: number
}