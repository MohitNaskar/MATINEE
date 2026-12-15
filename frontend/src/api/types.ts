export interface User {
  id: string
  display_name: string
  username: string
  email: string
  profile_complete: boolean
}

export interface Profile {
  age_group: string
  gender?: string
  occupation?: string
  genres: string[]
  favourite_movie_ids: number[]
  description?: string
}

export interface Movie {
  id: number
  title: string
  year: number
  genres: string[]
  director?: string
  plot?: string
  poster_url?: string
  score?: number
  reason?: string
  user_rating?: number | null
  in_watchlist?: boolean
}

export interface Section {
  title: string
  reason_source: string
  movies: Movie[]
}

export interface Recommendations {
  top_pick: Movie
  ranked: Movie[]
  sections: Section[]
}

export interface SignupPayload {
  display_name: string
  username: string
  email: string
  password: string
}

export interface LoginPayload {
  email: string
  password: string
  keep_signed_in?: boolean
}

export interface InteractionPayload {
  movie_id: number
  type: 'view' | 'rate' | 'watchlist' | 'dismiss'
  value?: number
}

export interface Rating {
  id: string
  movie_id: number
  movie_title: string
  movie_year: number
  movie_genres: string[]
  value: number
  created_at: string
  updated_at: string
}

export interface RatingsPage {
  items: Rating[]
  next_cursor: string | null
  total: number
}

export type RatingsSortOrder = 'recent' | 'highest'

export interface PatchMePayload {
  display_name?: string
  username?: string
}

export interface UpdateEmailPayload {
  email: string
  current_password: string
}

export interface UpdatePasswordPayload {
  current_password: string
  new_password: string
}

export interface DeleteAccountPayload {
  username: string
  password: string
}

export interface ContactPayload {
  name: string
  email: string
  topic: string
  message: string
}

/** Thrown by the API client for non-2xx responses. */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly fields?: Record<string, string>,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}
