import type { Movie, Recommendations, Profile, User, SignupPayload, LoginPayload, InteractionPayload, Rating, RatingsPage, RatingsSortOrder, PatchMePayload, UpdateEmailPayload, UpdatePasswordPayload, DeleteAccountPayload, ContactPayload } from './types'
import { mockApi } from './mock'

const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'
const BASE = import.meta.env.VITE_API_URL ?? ''

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

function ratingsQs(params: { cursor?: string; limit?: number; sort?: RatingsSortOrder; genre?: string }): string {
  const p = new URLSearchParams()
  if (params.cursor) p.set('cursor', params.cursor)
  if (params.limit != null) p.set('limit', String(params.limit))
  if (params.sort) p.set('sort', params.sort)
  if (params.genre) p.set('genre', params.genre)
  return p.toString()
}

export const api = {
  signup: (p: SignupPayload) =>
    USE_MOCK ? mockApi.signup(p) : req<User>('/api/auth/signup', { method: 'POST', body: JSON.stringify(p) }),

  login: (p: LoginPayload) =>
    USE_MOCK ? mockApi.login(p) : req<User>('/api/auth/login', { method: 'POST', body: JSON.stringify(p) }),

  logout: () =>
    USE_MOCK ? mockApi.logout() : req<void>('/api/auth/logout', { method: 'POST' }),

  getMe: () =>
    USE_MOCK ? mockApi.getMe() : req<User | null>('/api/me'),

  updateProfile: (p: Partial<Profile>) =>
    USE_MOCK ? mockApi.updateProfile(p) : req<Profile>('/api/profile', { method: 'PUT', body: JSON.stringify(p) }),

  getRecommendations: () =>
    USE_MOCK ? mockApi.getRecommendations() : req<Recommendations>('/api/recommendations?limit=20'),

  getMovie: (id: string) =>
    USE_MOCK ? mockApi.getMovie(id) : req<Movie>('/api/movies/' + id),

  getSimilarMovies: (id: string) =>
    USE_MOCK ? mockApi.getSimilarMovies(id) : req<Movie[]>('/api/movies/' + id + '/similar'),

  searchMovies: (q: string) =>
    USE_MOCK ? mockApi.searchMovies(q) : req<Movie[]>('/api/movies/search?q=' + encodeURIComponent(q)),

  postInteraction: (p: InteractionPayload) =>
    USE_MOCK ? mockApi.postInteraction(p) : req<void>('/api/interactions', { method: 'POST', body: JSON.stringify(p) }),

  getProfile: () =>
    USE_MOCK ? Promise.resolve(mockApi.getProfile()) : req<Partial<Profile>>('/api/profile'),

  getRatings: (params: { cursor?: string; limit?: number; sort?: RatingsSortOrder; genre?: string }) =>
    USE_MOCK ? mockApi.getRatings(params) : req<RatingsPage>('/api/ratings?' + ratingsQs(params)),

  putRating: (ratingId: string, value: number) =>
    USE_MOCK ? mockApi.putRating(ratingId, value) : req<Rating>('/api/ratings/' + ratingId, { method: 'PUT', body: JSON.stringify({ value }) }),

  deleteRating: (ratingId: string) =>
    USE_MOCK ? mockApi.deleteRating(ratingId) : req<void>('/api/ratings/' + ratingId, { method: 'DELETE' }),

  patchMe: (p: PatchMePayload) =>
    USE_MOCK ? mockApi.patchMe(p) : req<User>('/api/me', { method: 'PATCH', body: JSON.stringify(p) }),

  updateEmail: (p: UpdateEmailPayload) =>
    USE_MOCK ? mockApi.updateEmail(p) : req<User>('/api/me/email', { method: 'PUT', body: JSON.stringify(p) }),

  updatePassword: (p: UpdatePasswordPayload) =>
    USE_MOCK ? mockApi.updatePassword(p) : req<void>('/api/me/password', { method: 'PUT', body: JSON.stringify(p) }),

  deleteAccount: (p: DeleteAccountPayload) =>
    USE_MOCK ? mockApi.deleteAccount(p) : req<void>('/api/me', { method: 'DELETE', body: JSON.stringify(p) }),

  exportData: () =>
    USE_MOCK ? mockApi.exportData() : req<Record<string, unknown>>('/api/me/export'),

  postContact: (p: ContactPayload) =>
    USE_MOCK ? mockApi.postContact(p) : req<void>('/api/contact', { method: 'POST', body: JSON.stringify(p) }),
}
