import { useEffect, useRef, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { NavBar } from '@/components/NavBar'
import { TicketStub } from '@/components/TicketStub'
import { ScoreStamp } from '@/components/ScoreStamp'
import { api } from '@/api/client'
import type { Movie } from '@/api/types'

function PosterCycler({ movies }: { movies: Movie[] }) {
  const [current, setCurrent] = useState(0)
  const [fading, setFading] = useState(false)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (movies.length < 2) return
    timerRef.current = setInterval(() => {
      setFading(true)
      setTimeout(() => {
        setCurrent(i => (i + 1) % movies.length)
        setFading(false)
      }, 400)
    }, 10000)
    return () => { if (timerRef.current) clearInterval(timerRef.current) }
  }, [movies.length])

  const movie = movies[current]
  if (!movie?.poster_url) return null

  return (
    <div className="relative w-full aspect-[2/3] max-w-[220px] overflow-hidden border border-ink">
      <img
        key={movie.id}
        src={movie.poster_url}
        alt={movie.title}
        className="absolute inset-0 w-full h-full object-cover transition-opacity duration-400"
        style={{ opacity: fading ? 0 : 1 }}
      />
      <div className="absolute bottom-0 left-0 right-0 bg-ink/70 px-3 py-2">
        <p className="font-display text-cream text-sm leading-tight truncate">{movie.title}</p>
        {movie.year && <p className="font-meta text-cream/70 text-xs">{movie.year}</p>}
      </div>
      <div className="absolute top-2 right-2 flex gap-1">
        {movies.map((_, i) => (
          <span
            key={i}
            className="block w-1 h-1 rounded-full"
            style={{ backgroundColor: i === current ? '#fff' : 'rgba(255,255,255,0.4)' }}
          />
        ))}
      </div>
    </div>
  )
}

export default function Landing() {
  const { data: user, isLoading } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  const { data: movies } = useQuery({
    queryKey: ['featured-movies'],
    queryFn: () => api.getFeaturedMovies(20),
    staleTime: Infinity,
  })

  if (!isLoading && user) return <Navigate to="/dashboard" replace />

  const withPosters = movies?.filter(m => m.poster_url) ?? []

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="landing" />

      <main id="main-content" className="flex-1">
        {/* Hero */}
        <section className="px-6 md:px-12 py-12 md:py-20">
          <div className="max-w-6xl mx-auto grid md:grid-cols-2 gap-12 items-start">
            <div>
              <p className="font-label text-bougainvillea mb-6">Recommendations for people, not crowds</p>
              <h1 className="font-display text-6xl sm:text-7xl md:text-8xl lg:text-9xl text-ink leading-none mb-8">
                FILMS<br />PICKED<br />FOR YOU.
              </h1>
              <p className="font-archivo text-lg text-ink mb-10 max-w-sm">
                Tell us your age, your genres and a sentence about your taste. We build your first programme, then learn from every film you open.
              </p>
              <div className="flex flex-wrap gap-3">
                <Link
                  to="/signup"
                  className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:opacity-90 min-h-[44px] flex items-center"
                >
                  Create Account
                </Link>
                <a
                  href="#how-it-works"
                  className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:bg-ink hover:text-cream transition-colors min-h-[44px] flex items-center"
                >
                  How it Works
                </a>
              </div>
            </div>

            <div className="flex flex-col items-center md:items-end gap-6">
              <TicketStub
                topLeft="ADMIT ONE"
                topRight="NO. 0001"
                mainContent={
                  <div>
                    <p className="font-label text-muted mb-2">Tonight's Pick</p>
                    <h2 className="font-display text-5xl text-ink mb-2">ARRIVAL</h2>
                    <p className="font-meta text-muted">2016 · Sci-Fi</p>
                  </div>
                }
                bottomContent={
                  <div className="flex items-start justify-between gap-4">
                    <p className="font-archivo text-sm text-ink">
                      Because you liked <strong>Interstellar</strong> and <strong>Contact</strong>.
                    </p>
                    <ScoreStamp score={94} />
                  </div>
                }
                className="w-full max-w-md"
              />
              {withPosters.length > 0 && (
                <div className="w-full max-w-md flex gap-4 overflow-hidden">
                  {[0, 1, 2, 3].map(offset => {
                    const sliceStart = offset * 15
                    const slice = withPosters.slice(sliceStart, sliceStart + 5)
                    return slice.length > 0
                      ? <PosterCycler key={offset} movies={slice} />
                      : null
                  })}
                </div>
              )}
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="border-t border-ink">
          <div className="max-w-6xl mx-auto grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-ink">
            {[
              { n: '01', title: 'Tell us about you', body: 'Age group, favourite genres, a line in your own words.' },
              { n: '02', title: 'Get your programme', body: 'Picks matched to viewers like you, from the first minute.' },
              { n: '03', title: 'Open a film, learn more', body: 'Every pick arrives with a plain-English reason.' },
            ].map(({ n, title, body }) => (
              <div key={n} className="px-8 py-10">
                <span className="font-label text-bougainvillea block mb-3">{n}</span>
                <h3 className="font-display text-2xl text-ink mb-3">{title}</h3>
                <p className="font-archivo text-muted">{body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Stats strip */}
        <section className="bg-bougainvillea border-t border-ink">
          <div className="max-w-6xl mx-auto grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-cream/30">
            {[
              '1,000,209 Ratings',
              '6,040 Viewers',
              'Every pick comes with a reason',
            ].map(stat => (
              <div key={stat} className="px-8 py-5 flex items-center">
                <span className="font-label text-cream">{stat}</span>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  )
}
