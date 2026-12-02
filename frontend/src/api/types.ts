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
  favourite_movie_ids: string[]
  description?: string
}

export interface Movie {
  id: string
  title: string
  year: number
  genres: string[]
  director?: string
  plot?: string
  poster_url?: string
  score?: number
  reason?: string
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
  movie_id: string
  type: 'view' | 'rate' | 'watchlist'
  value?: number | boolean
}

export interface Rating {
  id: string
  movie_id: string
  movie_title: string
  movie_year: number
  movie_genres: string[]
  value: number
  created_at: string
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
