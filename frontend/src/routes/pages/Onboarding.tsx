import { useState, useRef, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { useForm, Controller } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import { NavBar } from '@/components/NavBar'
import { TicketStub } from '@/components/TicketStub'
import { Poster } from '@/components/Poster'
import { TextAreaField } from '@/components/FormField'
import { LeaveDialog } from '@/components/LeaveDialog'
import { useUnsavedChangesGuard } from '@/lib/useUnsavedChangesGuard'
import { AGE_GROUPS, GENDERS, OCCUPATIONS, GENRES, FEATURED_FILMS } from '@/lib/profileConstants'
import type { Movie } from '@/api/types'

const schema = z.object({
  age_group: z.string().min(1, 'Please select an age group'),
  gender: z.string(),
  occupation: z.string(),
  genres: z.array(z.string()).min(1, 'Please select at least one genre'),
  favourite_movie_ids: z.array(z.number()),
  description: z.string(),
})

const DRAFT_KEY = 'matinee:onboarding-draft'

interface FormValues {
  age_group: string
  gender: string
  occupation: string
  genres: string[]
  favourite_movie_ids: number[]
  description: string
}

const DEFAULT_VALUES: FormValues = {
  age_group: '',
  gender: 'prefer_not_to_say',
  occupation: '',
  genres: [],
  favourite_movie_ids: [],
  description: '',
}

function shuffle<T>(arr: T[]): T[] {
  const a = [...arr]
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]]
  }
  return a
}

export default function Onboarding() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<Movie[]>([])
  const [isSearching, setIsSearching] = useState(false)

  const [displayedFilms, setDisplayedFilms] = useState<Movie[]>(() => shuffle(FEATURED_FILMS).slice(0, 6))
  const [enrichedFilms, setEnrichedFilms] = useState<Movie[]>([])
  const [filmsFadeIn, setFilmsFadeIn] = useState(true)

  const favIdsRef = useRef<number[]>([])
  const enrichedFilmsRef = useRef<Movie[]>([])

  useEffect(() => {
    Promise.all(displayedFilms.map(f => api.getMovie(f.id))).then(setEnrichedFilms).catch(() => setEnrichedFilms(displayedFilms))
  }, [displayedFilms])

  useEffect(() => {
    const id = setInterval(() => {
      setFilmsFadeIn(false)
      setTimeout(() => {
        const pinned = enrichedFilmsRef.current.filter(f => favIdsRef.current.includes(f.id))
        const newSlots = shuffle(FEATURED_FILMS.filter(f => !favIdsRef.current.includes(f.id))).slice(0, 6 - pinned.length)
        setDisplayedFilms([...pinned, ...newSlots])
        setFilmsFadeIn(true)
      }, 300)
    }, 60_000)
    return () => clearInterval(id)
  }, [])

  const { register, handleSubmit, watch, control, setValue, reset, formState: { isDirty, errors } } = useForm<FormValues>({
    defaultValues: DEFAULT_VALUES,
    resolver: zodResolver(schema),
  })
  const scrollRef = useRef<HTMLDivElement>(null)

  // Restore draft from sessionStorage on mount
  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(DRAFT_KEY)
      if (raw) {
        const draft = JSON.parse(raw) as Partial<FormValues>
        reset({ ...DEFAULT_VALUES, ...draft })
      }
    } catch { /* corrupted — ignore */ }
  }, [reset])

  const watchedValues = watch()

  // Debounced draft save (400ms) — never persists password fields (none exist on this form)
  const draftSaveValues = useCallback(() => {
    const { age_group, gender, occupation, genres, favourite_movie_ids, description } = watchedValues
    try {
      sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ age_group, gender, occupation, genres, favourite_movie_ids, description }))
    } catch { /* storage full — ignore */ }
  }, [watchedValues])

  useEffect(() => {
    const id = setTimeout(draftSaveValues, 400)
    return () => clearTimeout(id)
  }, [draftSaveValues])

  const blocker = useUnsavedChangesGuard(isDirty)

  const mutation = useMutation({
    mutationFn: (d: FormValues) => api.updateProfile({
      ...d,
      occupation: d.occupation || undefined,
      gender: d.gender || undefined,
    }),
    onSuccess: () => {
      sessionStorage.removeItem(DRAFT_KEY)
      reset(DEFAULT_VALUES)
      qc.setQueryData(['me'], (old: { profile_complete: boolean } | null | undefined) =>
        old ? { ...old, profile_complete: true } : old
      )
      setTimeout(() => navigate('/dashboard'), 0)
    },
  })

  async function handleSearch() {
    if (!searchQuery.trim()) return
    setIsSearching(true)
    try {
      const results = await api.searchMovies(searchQuery)
      setSearchResults(results)
    } finally {
      setIsSearching(false)
    }
  }

  const favIds = watchedValues.favourite_movie_ids ?? []
  favIdsRef.current = favIds
  enrichedFilmsRef.current = enrichedFilms

  function toggleFav(id: number) {
    const current = favIds
    if (current.includes(id)) {
      setValue('favourite_movie_ids', current.filter(x => x !== id))
    } else if (current.length < 5) {
      setValue('favourite_movie_ids', [...current, id])
    }
  }

  const allFilms = [...enrichedFilms, ...searchResults.filter(r => !enrichedFilms.find(f => f.id === r.id))]

  const FIELD_IDS: Record<string, string> = { age_group: 'field-age-group', genres: 'field-genres' }

  function scrollToFirstError(errs: typeof errors) {
    for (const key of ['age_group', 'genres']) {
      if (errs[key as keyof typeof errs]) {
        document.getElementById(FIELD_IDS[key])?.scrollIntoView({ behavior: 'smooth', block: 'center' })
        return
      }
    }
  }

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="auth" stepLabel="STEP 2 OF 3 · PROFILE" />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-6xl mx-auto grid md:grid-cols-[300px_1fr] gap-16 items-start">
          {/* Left: headline + live profile ticket */}
          <div className="md:sticky md:top-6">
            <h1 className="font-display text-5xl md:text-6xl text-ink leading-none mb-6">
              SET UP<br />YOUR<br />PROFILE.
            </h1>
            <p className="font-archivo text-muted mb-6">Five quick answers. They shape your first programme, and you can change them any time.</p>
            <div className="flex gap-2 mb-6">
              <div className="w-6 h-1 bg-ink" />
              <div className="w-6 h-1 bg-ink" />
              <div className="w-6 h-1 bg-sand" />
            </div>

            <TicketStub
              topLeft="Your Profile"
              topRight="Draft"
              mainContent={
                <div>
                  <p className="font-display text-3xl text-ink">{user?.display_name ?? '—'}</p>
                  <p className="font-meta text-muted mt-1">
                    {[AGE_GROUPS.find(a => a.value === watchedValues.age_group)?.label, watchedValues.occupation].filter(Boolean).join(' · ') || '—'}
                  </p>
                </div>
              }
              bottomContent={
                <span className="font-meta text-muted">
                  {watchedValues.genres?.length ? watchedValues.genres.join(' · ') : '—'}
                </span>
              }
            />
          </div>

          {/* Right: form */}
          <form onSubmit={handleSubmit(d => mutation.mutate(d), scrollToFirstError)} className="space-y-10">

            {/* 01 Age Group */}
            <section id="field-age-group">
              <p className="font-label text-bougainvillea mb-4">01 · Age Group</p>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                {AGE_GROUPS.map(age => (
                  <label key={age.value} className="flex items-center gap-3 cursor-pointer min-h-[44px]">
                    <input type="radio" value={age.value} className="accent-bougainvillea w-4 h-4" {...register('age_group')} />
                    <span className="font-archivo text-sm text-ink font-semibold">{age.label}</span>
                  </label>
                ))}
              </div>
              {errors.age_group && <p className="font-archivo text-xs text-bougainvillea mt-2">{errors.age_group.message}</p>}
            </section>

            <div className="border-t border-ink" />

            {/* 02 About you */}
            <section>
              <p className="font-label text-bougainvillea mb-4">02 · About You</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
                <div className="flex flex-col gap-1">
                  <label htmlFor="gender" className="font-label text-muted" style={{ fontSize: '0.625rem' }}>Gender (Optional)</label>
                  <select
                    id="gender"
                    className="bg-transparent border-b border-ink text-ink font-archivo text-base py-2 outline-none focus:border-bougainvillea appearance-none cursor-pointer"
                    {...register('gender')}
                  >
                    {GENDERS.map(g => <option key={g.value} value={g.value}>{g.label}</option>)}
                  </select>
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor="occupation" className="font-label text-muted" style={{ fontSize: '0.625rem' }}>Occupation</label>
                  <select
                    id="occupation"
                    className="bg-transparent border-b border-ink text-ink font-archivo text-base py-2 outline-none focus:border-bougainvillea appearance-none cursor-pointer"
                    {...register('occupation')}
                  >
                    <option value="">Select…</option>
                    {OCCUPATIONS.map(o => <option key={o} value={o}>{o}</option>)}
                  </select>
                </div>
              </div>
            </section>

            <div className="border-t border-ink" />

            {/* 03 Genres */}
            <section id="field-genres">
              <div className="flex items-baseline justify-between mb-4">
                <p className="font-label text-bougainvillea">03 · Genres You Love</p>
                <span className="font-label text-muted" style={{ fontSize: '0.625rem' }}>
                  {watchedValues.genres?.length ?? 0}/5 selected
                </span>
              </div>
              <Controller
                name="genres"
                control={control}
                render={({ field }) => {
                  const atLimit = field.value.length >= 5
                  return (
                    <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                      {GENRES.map(genre => {
                        const checked = field.value.includes(genre)
                        const disabled = atLimit && !checked
                        return (
                          <label key={genre} className={`flex items-center gap-3 min-h-[44px] ${disabled ? 'opacity-40 cursor-not-allowed' : 'cursor-pointer'}`}>
                            <input
                              type="checkbox"
                              checked={checked}
                              disabled={disabled}
                              onChange={() => {
                                field.onChange(checked ? field.value.filter((g: string) => g !== genre) : [...field.value, genre])
                              }}
                              className="accent-bougainvillea w-4 h-4"
                            />
                            <span className="font-archivo text-sm text-ink font-semibold">{genre}</span>
                          </label>
                        )
                      })}
                    </div>
                  )
                }}
              />
            {errors.genres && <p className="font-archivo text-xs text-bougainvillea mt-2">{errors.genres.message}</p>}
            </section>

            <div className="border-t border-ink" />

            {/* 04 Films */}
            <section>
              <p className="font-label text-bougainvillea mb-4">04 · Films You Love (pick up to 5)</p>
              <div ref={scrollRef} className={`flex gap-3 overflow-x-auto pb-2 snap-x snap-mandatory transition-opacity duration-300 ${filmsFadeIn ? 'opacity-100' : 'opacity-0'}`}>
                {allFilms.length === 0 && (
                  <p className="font-archivo text-sm text-muted py-4">No results — try another title.</p>
                )}
                {allFilms.map(film => {
                  const selected = favIds.includes(film.id)
                  return (
                    <button
                      key={film.id}
                      type="button"
                      onClick={() => toggleFav(film.id)}
                      className={`relative flex-shrink-0 snap-start focus:outline-none focus-visible:outline-2 focus-visible:outline-bougainvillea ${selected ? 'ring-2 ring-bougainvillea ring-offset-2 ring-offset-cream' : ''}`}
                      aria-pressed={selected}
                      aria-label={`${selected ? 'Deselect' : 'Select'} ${film.title}`}
                    >
                      {selected && (
                        <span className="absolute top-1 left-1 z-10 bg-bougainvillea text-cream w-5 h-5 flex items-center justify-center text-xs">✓</span>
                      )}
                      <Poster id={film.id} title={film.title} year={film.year} posterUrl={film.poster_url} size="sm" />
                    </button>
                  )
                })}
              </div>
              <div className="flex items-center gap-4 mt-3">
                <p className="font-meta text-muted">{favIds.length} of 5 picked</p>
                <span className="font-meta text-muted">·</span>
                <div className="flex gap-2 flex-1">
                  <input
                    type="text"
                    placeholder="Search for a film"
                    value={searchQuery}
                    onChange={e => setSearchQuery(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); void handleSearch() } }}
                    className="bg-transparent border-b border-ink text-ink font-archivo text-sm py-1 outline-none focus:border-bougainvillea flex-1 placeholder:text-muted"
                    aria-label="Search for a film"
                  />
                  <button
                    type="button"
                    onClick={() => void handleSearch()}
                    disabled={isSearching}
                    className="font-label text-bougainvillea text-xs hover:underline disabled:opacity-50"
                  >
                    {isSearching ? 'Searching…' : 'Search'}
                  </button>
                  {searchResults.length > 0 && (
                    <button
                      type="button"
                      onClick={() => { setSearchResults([]); setSearchQuery('') }}
                      className="font-label text-muted text-xs hover:underline"
                    >
                      Clear
                    </button>
                  )}
                </div>
              </div>
            </section>

            <div className="border-t border-ink" />

            {/* 05 In your own words */}
            <section>
              <p className="font-label text-bougainvillea mb-4">05 · In Your Own Words</p>
              <TextAreaField
                label=""
                id="description"
                placeholder="I like slow, clever sci-fi with big ideas and a bit of heart."
                {...register('description')}
              />
            </section>

            <div className="flex justify-end pt-4">
              <button
                type="submit"
                disabled={mutation.isPending}
                aria-busy={mutation.isPending}
                className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-4 hover:opacity-90 disabled:opacity-60 transition-opacity w-full sm:w-auto sm:min-w-[280px]"
              >
                <span aria-live="polite" aria-atomic="true">
                  {mutation.isPending ? 'Saving…' : 'Save Profile and Open My Programme'}
                </span>
              </button>
            </div>
          </form>
        </div>
      </main>

      <LeaveDialog
        open={blocker.state === 'blocked'}
        onKeep={() => blocker.reset?.()}
        onLeave={() => blocker.proceed?.()}
      />
    </div>
  )
}
