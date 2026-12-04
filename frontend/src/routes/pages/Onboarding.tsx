import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useForm, Controller } from 'react-hook-form'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import { NavBar } from '@/components/NavBar'
import { TicketStub } from '@/components/TicketStub'
import { Poster } from '@/components/Poster'
import { TextAreaField } from '@/components/FormField'
import { AGE_GROUPS, GENDERS, OCCUPATIONS, GENRES, FEATURED_FILMS } from '@/lib/profileConstants'
import type { Movie } from '@/api/types'

interface FormValues {
  age_group: string
  gender: string
  occupation: string
  genres: string[]
  favourite_movie_ids: number[]
  description: string
}

export default function Onboarding() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<Movie[]>([])

  const { register, handleSubmit, watch, control, setValue } = useForm<FormValues>({
    defaultValues: { age_group: '', gender: 'prefer_not_to_say', occupation: '', genres: [], favourite_movie_ids: [], description: '' },
  })

  const watchedValues = watch()

  const mutation = useMutation({
    mutationFn: (d: FormValues) => api.updateProfile({ ...d }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['me'] })
      void navigate('/dashboard')
    },
  })

  async function handleSearch() {
    if (!searchQuery.trim()) return
    const results = await api.searchMovies(searchQuery)
    setSearchResults(results)
  }

  const favIds = watchedValues.favourite_movie_ids ?? []

  function toggleFav(id: number) {
    const current = favIds
    if (current.includes(id)) {
      setValue('favourite_movie_ids', current.filter(x => x !== id))
    } else if (current.length < 5) {
      setValue('favourite_movie_ids', [...current, id])
    }
  }

  const allFilms = [...FEATURED_FILMS, ...searchResults.filter(r => !FEATURED_FILMS.find(f => f.id === r.id))]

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
          <form onSubmit={handleSubmit(d => mutation.mutate(d))} className="space-y-10">

            {/* 01 Age Group */}
            <section>
              <p className="font-label text-bougainvillea mb-4">01 · Age Group</p>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                {AGE_GROUPS.map(age => (
                  <label key={age.value} className="flex items-center gap-3 cursor-pointer min-h-[44px]">
                    <input type="radio" value={age.value} className="accent-bougainvillea w-4 h-4" {...register('age_group')} />
                    <span className="font-archivo text-sm text-ink font-semibold">{age.label}</span>
                  </label>
                ))}
              </div>
            </section>

            <div className="border-t border-ink" />

            {/* 02 About you */}
            <section>
              <p className="font-label text-bougainvillea mb-4">02 · About You</p>
              <div className="grid grid-cols-2 gap-6">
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
            <section>
              <p className="font-label text-bougainvillea mb-4">03 · Genres You Love</p>
              <Controller
                name="genres"
                control={control}
                render={({ field }) => (
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                    {GENRES.map(genre => {
                      const checked = field.value.includes(genre)
                      return (
                        <label key={genre} className="flex items-center gap-3 cursor-pointer min-h-[44px]">
                          <input
                            type="checkbox"
                            checked={checked}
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
                )}
              />
            </section>

            <div className="border-t border-ink" />

            {/* 04 Films */}
            <section>
              <p className="font-label text-bougainvillea mb-4">04 · Films You Love (pick up to 5)</p>
              <div className="flex gap-3 overflow-x-auto pb-2 snap-x snap-mandatory">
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
                      <Poster id={film.id} title={film.title} year={film.year} size="sm" />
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
                    className="font-label text-bougainvillea text-xs hover:underline"
                  >
                    Search
                  </button>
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

            <div className="flex items-center justify-between pt-4">
              <button
                type="button"
                onClick={() => navigate('/dashboard')}
                className="font-archivo text-sm text-ink underline hover:text-bougainvillea"
              >
                Skip for now
              </button>
              <button
                type="submit"
                disabled={mutation.isPending}
                className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-4 hover:opacity-90 disabled:opacity-60 transition-opacity"
              >
                {mutation.isPending ? 'Saving…' : 'Save Profile and Open My Programme'}
              </button>
            </div>
          </form>
        </div>
      </main>
    </div>
  )
}
