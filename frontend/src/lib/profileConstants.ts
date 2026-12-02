import type { Movie } from '@/api/types'

export const AGE_GROUPS = ['Under 18', '18–24', '25–34', '35–44', '45–49', '50+'] as const
export const GENDERS = ['Prefer not to say', 'Woman', 'Man', 'Non-binary', 'Other'] as const
export const OCCUPATIONS = ['Student', 'Scientist', 'Engineer', 'Teacher', 'Artist', 'Healthcare', 'Business', 'Other'] as const
export const GENRES = ['Sci-Fi', 'Comedy', 'Thriller', 'Romance', 'Drama', 'Animation', 'Horror', 'Documentary', 'Adventure', 'Crime', 'Fantasy', 'War'] as const

export const FEATURED_FILMS: Movie[] = [
  { id: '1', title: 'Arrival', year: 2016, genres: ['Sci-Fi'] },
  { id: 'alien', title: 'Alien', year: 1979, genres: ['Sci-Fi'] },
  { id: '11', title: 'Amélie', year: 2001, genres: ['Romance'] },
  { id: '6f', title: 'Fargo', year: 1996, genres: ['Crime'] },
  { id: '9h', title: 'Heat', year: 1995, genres: ['Thriller'] },
  { id: '15u', title: 'Up', year: 2009, genres: ['Animation'] },
]
