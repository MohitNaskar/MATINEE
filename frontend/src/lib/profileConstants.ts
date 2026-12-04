import type { Movie } from '@/api/types'

// Values MUST match backend constants (app/constants.py slugs / CHECK constraints)

export const AGE_GROUPS = [
  { value: 'under_18', label: 'Under 18' },
  { value: '18_24',    label: '18–24' },
  { value: '25_34',    label: '25–34' },
  { value: '35_44',    label: '35–44' },
  { value: '45_49',    label: '45–49' },
  { value: '50_plus',  label: '50+' },
] as const

export const AGE_GROUP_VALUES = AGE_GROUPS.map(a => a.value)
export const AGE_GROUP_LABELS = AGE_GROUPS.map(a => a.label)

export const GENDERS = [
  { value: 'prefer_not_to_say', label: 'Prefer not to say' },
  { value: 'female',            label: 'Woman' },
  { value: 'male',              label: 'Man' },
] as const

export const GENDER_VALUES = GENDERS.map(g => g.value)

// All 21 ML1M occupation labels
export const OCCUPATIONS = [
  'other',
  'academic/educator',
  'artist',
  'clerical/admin',
  'college/grad student',
  'customer service',
  'doctor/health care',
  'executive/managerial',
  'farmer',
  'homemaker',
  'K-12 student',
  'lawyer',
  'programmer',
  'retired',
  'sales/marketing',
  'scientist',
  'self-employed',
  'technician/engineer',
  'tradesman/craftsman',
  'unemployed',
  'writer',
] as const

// All 18 ML1M canonical genres
export const GENRES = [
  'Action', 'Adventure', 'Animation', "Children's", 'Comedy', 'Crime',
  'Documentary', 'Drama', 'Fantasy', 'Film-Noir', 'Horror', 'Musical',
  'Mystery', 'Romance', 'Sci-Fi', 'Thriller', 'War', 'Western',
] as const

// Featured films using real MovieLens 1M movie IDs (integer).
// IDs reference backend/data/ml-1m/movies.dat.
export const FEATURED_FILMS: Movie[] = [
  { id: 1,    title: 'Toy Story',                   year: 1995, genres: ['Animation', "Children's", 'Comedy'] },
  { id: 2571, title: 'The Matrix',                  year: 1999, genres: ['Action', 'Sci-Fi', 'Thriller'] },
  { id: 296,  title: 'Pulp Fiction',                year: 1994, genres: ['Crime', 'Drama'] },
  { id: 589,  title: 'Terminator 2: Judgment Day',  year: 1991, genres: ['Action', 'Sci-Fi', 'Thriller'] },
  { id: 1198, title: 'Raiders of the Lost Ark',     year: 1981, genres: ['Action', 'Adventure'] },
  { id: 1270, title: 'Back to the Future',          year: 1985, genres: ['Comedy', 'Sci-Fi'] },
]
