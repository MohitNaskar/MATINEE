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
  { value: 'female',            label: 'Female' },
  { value: 'male',              label: 'Male' },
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
  { id: 318,  title: 'The Shawshank Redemption',    year: 1994, genres: ['Drama'] },
  { id: 527,  title: "Schindler's List",            year: 1993, genres: ['Drama', 'War'] },
  { id: 2959, title: 'Fight Club',                  year: 1999, genres: ['Crime', 'Drama', 'Thriller'] },
  { id: 50,   title: 'The Usual Suspects',          year: 1995, genres: ['Crime', 'Thriller'] },
  { id: 480,  title: 'Jurassic Park',               year: 1993, genres: ['Action', 'Adventure', 'Sci-Fi'] },
  { id: 260,  title: 'Star Wars: Episode IV',       year: 1977, genres: ['Action', 'Adventure', 'Sci-Fi'] },
  { id: 858,  title: 'The Godfather',               year: 1972, genres: ['Crime', 'Drama'] },
  { id: 593,  title: 'The Silence of the Lambs',    year: 1991, genres: ['Drama', 'Thriller'] },
  { id: 4993, title: 'The Fellowship of the Ring',  year: 2001, genres: ['Action', 'Adventure', 'Fantasy'] },
  { id: 7153, title: 'The Return of the King',      year: 2003, genres: ['Action', 'Adventure', 'Fantasy'] },
  { id: 1136, title: 'Monty Python and Holy Grail', year: 1975, genres: ['Comedy'] },
  { id: 3578, title: 'Gladiator',                   year: 2000, genres: ['Action', 'Drama'] },
]
