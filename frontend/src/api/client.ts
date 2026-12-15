import type { Movie, Recommendations, Profile, User, SignupPayload, LoginPayload, InteractionPayload, Rating, RatingsPage, RatingsSortOrder, PatchMePayload, UpdateEmailPayload, UpdatePasswordPayload, DeleteAccountPayload, ContactPayload } from './types'
import { ApiError } from './types'
import { mockApi } from './mock'

const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'
const BASE = import.meta.env.VITE_API_URL ?? ''

// CSRF header required on all state-changing requests.
const CSRF_HEADER = { 'X-Requested-With': 'matinee' }

// --- Waking-up detection ---
// Tracks whether the first real request is pending so components can show
// a "Waking up the recommender…" banner after 3 seconds.
let _firstRequestSettled = false
const _wakingUpListeners = new Set<(active: boolean) => void>()

export function onWakingUp(cb: (active: boolean) => void): () => void {
  _wakingUpListeners.add(cb)
  return () => _wakingUpListeners.delete(cb)
}

function _notifyWakingUp(active: boolean) {
  _wakingUpListeners.forEach(cb => cb(active))
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const fetchInit = init ?? {}
  const isMutating = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(
    (fetchInit.method ?? 'GET').toUpperCase()
  )

  // Show "Waking up…" after 3 s if this is the very first request
  let wakingTimer: ReturnType<typeof setTimeout> | null = null
  const isFirst = !_firstRequestSettled && !isMutating
  if (isFirst) {
    wakingTimer = setTimeout(() => _notifyWakingUp(true), 3000)
  }

  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(isMutating ? CSRF_HEADER : {}),
        ...(fetchInit.headers ?? {}),
      },
      ...fetchInit,
    })
  } finally {
    if (wakingTimer !== null) {
      clearTimeout(wakingTimer)
      _notifyWakingUp(false)
    }
    if (isFirst) _firstRequestSettled = true
  }

  if (res.ok) {
    if (res.status === 204 || res.headers.get('content-length') === '0') {
      return undefined as T
    }
    return res.json() as Promise<T>
  }

  // Redirect to login on 401
  if (res.status === 401 && !path.includes('/auth/')) {
    window.location.href = '/login'
    return undefined as T
  }

  // Rate limited: surface Retry-After so callers can display a countdown
  if (res.status === 429) {
    const retryAfter = res.headers.get('Retry-After')
    const secs = retryAfter ? parseInt(retryAfter, 10) : 60
    throw new ApiError(429, 'rate_limited', `Too many requests. Retry in ${secs}s.`)
  }

  // Parse error body
  let detail = `HTTP ${res.status}`
  let code = 'unknown_error'
  let fields: Record<string, string> | undefined

  try {
    const body = await res.json()
    detail = body.detail ?? detail
    code = body.code ?? code
    fields = body.fields
  } catch {
    // ignore parse errors
  }

  throw new ApiError(res.status, code, detail, fields)
}

export const api = {
  signup: (p: SignupPayload) =>
    USE_MOCK
      ? mockApi.signup(p)
      : req<User>('/api/auth/signup', { method: 'POST', body: JSON.stringify(p) }),

  login: (p: LoginPayload) =>
    USE_MOCK
      ? mockApi.login(p)
      : req<User>('/api/auth/login', { method: 'POST', body: JSON.stringify(p) }),

  logout: () =>
    USE_MOCK ? mockApi.logout() : req<void>('/api/auth/logout', { method: 'DELETE' }),

  getMe: () =>
    USE_MOCK
      ? mockApi.getMe()
      : req<User | null>('/api/auth/me').catch((e: unknown) => {
          if (e instanceof ApiError && e.status === 401) return null
          throw e
        }),

  updateProfile: (p: Partial<Profile>) =>
    USE_MOCK ? mockApi.updateProfile(p) : req<Profile>('/api/users/me/profile', { method: 'PUT', body: JSON.stringify(p) }),

  getRecommendations: () =>
    USE_MOCK ? mockApi.getRecommendations() : req<Recommendations>('/api/recommendations?limit=20'),

  getMovie: (id: string | number) =>
    USE_MOCK ? mockApi.getMovie(Number(id)) : req<Movie>('/api/movies/' + id),

  getSimilarMovies: (id: string | number) =>
    USE_MOCK ? mockApi.getSimilarMovies(Number(id)) : req<Movie[]>('/api/movies/' + id + '/similar'),

  searchMovies: (q: string) =>
    USE_MOCK ? mockApi.searchMovies(q) : req<Movie[]>('/api/movies/search?q=' + encodeURIComponent(q)),

  getFeaturedMovies: (limit = 20) =>
    req<Movie[]>(`/api/movies?limit=${limit}&has_poster=true`),

  postInteraction: (p: InteractionPayload) =>
    USE_MOCK ? mockApi.postInteraction(p) : req<void>('/api/interactions', { method: 'POST', body: JSON.stringify(p) }),

  getProfile: () =>
    USE_MOCK ? Promise.resolve(mockApi.getProfile()) : req<Partial<Profile>>('/api/users/me/profile'),

  getRatings: (_params: { cursor?: string; limit?: number; sort?: RatingsSortOrder; genre?: string }) =>
    USE_MOCK
      ? mockApi.getRatings(_params)
      : req<Rating[]>('/api/users/me/ratings?limit=200').then((items): RatingsPage => ({
          items,
          next_cursor: null,
          total: items.length,
        })),

  putRating: (movieId: number, value: number) =>
    USE_MOCK
      ? mockApi.putRating(movieId, value)
      : req<Rating>('/api/ratings/' + movieId, { method: 'PUT', body: JSON.stringify({ value }) }),

  deleteRating: (movieId: number) =>
    USE_MOCK ? mockApi.deleteRating(movieId) : req<void>('/api/ratings/' + movieId, { method: 'DELETE' }),

  patchMe: (p: PatchMePayload) =>
    USE_MOCK ? mockApi.patchMe(p) : req<User>('/api/users/me', { method: 'PATCH', body: JSON.stringify(p) }),

  updateEmail: (p: UpdateEmailPayload) =>
    USE_MOCK ? mockApi.updateEmail(p) : req<User>('/api/users/me', { method: 'PATCH', body: JSON.stringify(p) }),

  updatePassword: (p: UpdatePasswordPayload) =>
    USE_MOCK ? mockApi.updatePassword(p) : req<void>('/api/users/me', { method: 'PATCH', body: JSON.stringify(p) }),

  deleteAccount: (p: DeleteAccountPayload) =>
    USE_MOCK ? mockApi.deleteAccount(p) : req<void>('/api/users/me', { method: 'DELETE', body: JSON.stringify(p) }),

  exportData: () =>
    USE_MOCK ? mockApi.exportData() : req<Record<string, unknown>>('/api/users/me/export').catch(() => ({} as Record<string, unknown>)),

  getWatchlist: () =>
    USE_MOCK ? mockApi.getWatchlist() : req<Movie[]>('/api/users/me/watchlist'),

  addToWatchlist: (movieId: number) =>
    USE_MOCK ? mockApi.addToWatchlist(movieId) : req<{ movie_id: number }>('/api/users/me/watchlist/' + movieId, { method: 'POST' }),

  removeFromWatchlist: (movieId: number) =>
    USE_MOCK ? mockApi.removeFromWatchlist(movieId) : req<void>('/api/users/me/watchlist/' + movieId, { method: 'DELETE' }),

  postContact: (p: ContactPayload) =>
    USE_MOCK ? mockApi.postContact(p) : req<void>('/api/contact', { method: 'POST', body: JSON.stringify(p) }),
}
