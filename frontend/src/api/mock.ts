import type { User, Movie, Recommendations, Profile, Rating, RatingsPage } from './types'

export const MOCK_MOVIES: Movie[] = [
  { id: '1', title: 'Arrival', year: 2016, genres: ['Sci-Fi', 'Drama'], director: 'Denis Villeneuve', plot: 'A linguist is recruited to communicate with visitors who have landed on Earth.', score: 94, reason: 'Because you liked Interstellar and Contact: a thoughtful, slow-burning story about first contact.' },
  { id: '2', title: 'Moon', year: 2009, genres: ['Sci-Fi'], director: 'Duncan Jones', plot: 'A lone astronaut nears the end of his three-year stint on the Moon.', score: 91, reason: 'A lone worker, a quiet station and a question about identity.' },
  { id: '3', title: 'Coherence', year: 2013, genres: ['Thriller', 'Sci-Fi'], director: 'James Ward Byrkit', plot: 'Strange events unfold during a dinner party on the night of a comet.', score: 89, reason: 'One dinner party, one strange night, no budget needed.' },
  { id: '4', title: 'Wall-E', year: 2008, genres: ['Animation', 'Sci-Fi'], director: 'Andrew Stanton', plot: 'A robot is left to clean up an abandoned Earth.', score: 87, reason: 'Animation with the big ideas you like, and a lot of heart.' },
  { id: '5', title: 'Gattaca', year: 1997, genres: ['Sci-Fi'], director: 'Andrew Niccol', plot: 'A genetically inferior man assumes the identity of a superior one.', score: 85, reason: 'Near-future sci-fi built around one clever premise.' },
  { id: '6', title: 'The Thing', year: 1982, genres: ['Horror', 'Sci-Fi'], director: 'John Carpenter', plot: 'A research team in Antarctica is hunted by a shape-shifting alien.', score: 82, reason: 'Claustrophobic dread and a hidden threat.' },
  { id: '7', title: 'Aliens', year: 1986, genres: ['Action', 'Sci-Fi'], director: 'James Cameron', plot: 'The planet has been colonised, but contact is lost.', score: 88, reason: 'Same universe, same heroine, more action.' },
  { id: '8', title: 'Sunshine', year: 2007, genres: ['Sci-Fi'], director: 'Danny Boyle', plot: 'A crew travels to reignite the dying sun.', score: 80, reason: 'A crew in deep space where things go wrong.' },
  { id: '9', title: 'Predator', year: 1987, genres: ['Action', 'Sci-Fi'], director: 'John McTiernan', plot: 'An elite team is hunted by an extraterrestrial.', score: 76, reason: 'A small team hunted by something unseen.' },
  { id: '10', title: 'Event Horizon', year: 1997, genres: ['Horror', 'Sci-Fi'], director: 'Paul W.S. Anderson', plot: 'A rescue crew investigates a spaceship that disappeared.', score: 74, reason: 'Sci-fi horror aboard a silent ship.' },
  { id: '11', title: 'Interstellar', year: 2014, genres: ['Sci-Fi', 'Drama'], director: 'Christopher Nolan', plot: 'A team of explorers travel through a wormhole.', score: 92, reason: 'Big ideas and emotion across space and time.' },
  { id: '12', title: 'Contact', year: 1997, genres: ['Sci-Fi', 'Drama'], director: 'Robert Zemeckis', plot: 'A scientist receives a signal from outer space.', score: 86, reason: 'Another first-contact story led by a scientist.' },
  { id: '13', title: 'Solaris', year: 1972, genres: ['Sci-Fi', 'Drama'], director: 'Andrei Tarkovsky', plot: 'A psychologist is sent to a space station orbiting a distant planet.', score: 83, reason: 'Quiet, cerebral sci-fi about the unknown.' },
  { id: '14', title: 'Ex Machina', year: 2014, genres: ['Sci-Fi', 'Thriller'], director: 'Alex Garland', plot: 'A programmer is invited to administer the Turing test to an AI.', score: 90, reason: 'A tense, talky chamber piece.' },
  { id: '15', title: 'Annihilation', year: 2018, genres: ['Sci-Fi', 'Horror'], director: 'Alex Garland', plot: 'A biologist leads an expedition into a mysterious environmental disaster zone.', score: 88, reason: 'Strange encounters, strong female lead.' },
  { id: 'alien', title: 'Alien', year: 1979, genres: ['Horror', 'Sci-Fi'], director: 'Ridley Scott', plot: 'A crew encounters a deadly extraterrestrial on their ship.', score: 93, reason: 'The original claustrophobic horror in space.' },
]

export const MOCK_USER: User = {
  id: 'u1',
  display_name: 'Asha',
  username: 'asha_k',
  email: 'asha@example.com',
  profile_complete: true,
}

let _user: User | null = null
let _profile: Partial<Profile> = {
  age_group: '25-34',
  occupation: 'Scientist',
  genres: ['Sci-Fi', 'Thriller', 'Animation'],
  favourite_movie_ids: ['1', 'alien'],
  description: 'I like slow, clever sci-fi with big ideas and a bit of heart.',
}

let _ratings: Rating[] = [
  { id: 'r1', movie_id: '1', movie_title: 'Arrival', movie_year: 2016, movie_genres: ['Sci-Fi', 'Drama'], value: 5, created_at: '2024-11-01T10:00:00Z' },
  { id: 'r2', movie_id: '14', movie_title: 'Ex Machina', movie_year: 2014, movie_genres: ['Sci-Fi', 'Thriller'], value: 4, created_at: '2024-10-28T14:30:00Z' },
  { id: 'r3', movie_id: '11', movie_title: 'Interstellar', movie_year: 2014, movie_genres: ['Sci-Fi', 'Drama'], value: 5, created_at: '2024-10-15T09:00:00Z' },
  { id: 'r4', movie_id: 'alien', movie_title: 'Alien', movie_year: 1979, movie_genres: ['Horror', 'Sci-Fi'], value: 5, created_at: '2024-09-20T18:00:00Z' },
  { id: 'r5', movie_id: '4', movie_title: 'Wall-E', movie_year: 2008, movie_genres: ['Animation', 'Sci-Fi'], value: 4, created_at: '2024-09-10T12:00:00Z' },
]

function delay(ms = 400) {
  return new Promise(r => setTimeout(r, ms))
}

export const mockApi = {
  async signup(payload: { display_name: string; username: string; email: string; password: string }) {
    await delay()
    _user = { id: 'u1', display_name: payload.display_name, username: payload.username, email: payload.email, profile_complete: false }
    return _user
  },

  async login(_payload: { email: string; password: string }) {
    await delay()
    _user = MOCK_USER
    return _user
  },

  async logout() {
    await delay(200)
    _user = null
  },

  async getMe(): Promise<User | null> {
    await delay(300)
    return _user ?? MOCK_USER
  },

  async updateProfile(data: Partial<Profile>) {
    await delay()
    _profile = { ..._profile, ...data }
    if (_user) _user = { ..._user, profile_complete: true }
    return _profile
  },

  getProfile() {
    return _profile
  },

  async getRecommendations(): Promise<Recommendations> {
    await delay(600)
    return {
      top_pick: MOCK_MOVIES[0],
      ranked: MOCK_MOVIES.slice(1, 6),
      sections: [
        { title: 'Because you liked Alien', reason_source: 'alien', movies: MOCK_MOVIES.slice(5, 10) },
        { title: 'Popular with people like you', reason_source: 'collaborative', movies: MOCK_MOVIES.slice(10, 15) },
      ],
    }
  },

  async getMovie(id: string): Promise<Movie> {
    await delay(400)
    const m = MOCK_MOVIES.find(m => m.id === id) ?? MOCK_MOVIES[0]
    return m
  },

  async getSimilarMovies(id: string): Promise<Movie[]> {
    await delay(400)
    const idx = MOCK_MOVIES.findIndex(m => m.id === id)
    const start = (idx + 1) % MOCK_MOVIES.length
    return [...MOCK_MOVIES.slice(start, start + 5), ...MOCK_MOVIES.slice(0, Math.max(0, 5 - (MOCK_MOVIES.length - start)))]
  },

  async searchMovies(q: string): Promise<Movie[]> {
    await delay(300)
    const lower = q.toLowerCase()
    return MOCK_MOVIES.filter(m => m.title.toLowerCase().includes(lower)).slice(0, 8)
  },

  async postInteraction(_payload: { movie_id: string; type: string; value?: unknown }) {
    await delay(100)
  },

  async getRatings({ cursor, limit = 20, sort = 'recent', genre }: {
    cursor?: string
    limit?: number
    sort?: 'recent' | 'highest'
    genre?: string
  }): Promise<RatingsPage> {
    await delay()
    let items = [..._ratings]
    if (genre) {
      items = items.filter(r => r.movie_genres.includes(genre))
    }
    if (sort === 'highest') {
      items.sort((a, b) => b.value - a.value || new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
    } else {
      items.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
    }
    const startIdx = cursor ? items.findIndex(r => r.id === cursor) + 1 : 0
    const page = items.slice(startIdx, startIdx + limit)
    const hasMore = startIdx + limit < items.length
    return {
      items: page,
      next_cursor: hasMore && page.length > 0 ? page[page.length - 1].id : null,
      total: items.length,
    }
  },

  async putRating(ratingId: string, value: number): Promise<Rating> {
    await delay()
    const idx = _ratings.findIndex(r => r.id === ratingId)
    if (idx === -1) throw new Error('Rating not found')
    _ratings[idx] = { ..._ratings[idx], value }
    return _ratings[idx]
  },

  async deleteRating(ratingId: string): Promise<void> {
    await delay()
    _ratings = _ratings.filter(r => r.id !== ratingId)
  },

  async patchMe(payload: { display_name?: string; username?: string }): Promise<User> {
    await delay()
    const base = _user ?? { id: 'u1', display_name: 'Asha', username: 'asha_k', email: 'asha@example.com', profile_complete: true }
    _user = { ...base, ...payload }
    return _user
  },

  async updateEmail(payload: { email: string; current_password: string }): Promise<User> {
    await delay()
    const base = _user ?? { id: 'u1', display_name: 'Asha', username: 'asha_k', email: 'asha@example.com', profile_complete: true }
    _user = { ...base, email: payload.email }
    return _user
  },

  async updatePassword(_payload: { current_password: string; new_password: string }): Promise<void> {
    await delay()
  },

  async deleteAccount(_payload: { username: string; password: string }): Promise<void> {
    await delay()
    _user = null
    _profile = {}
  },

  async exportData(): Promise<Record<string, unknown>> {
    await delay()
    return { user: _user ?? MOCK_USER, profile: _profile, ratings: _ratings }
  },

  async postContact(_payload: { name: string; email: string; topic: string; message: string }): Promise<void> {
    await delay(600)
  },
}
