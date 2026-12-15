import { Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { api } from '@/api/client'
import { NavBar } from '@/components/NavBar'
import { Poster } from '@/components/Poster'
import { SectionHeading } from '@/components/SectionHeading'
import { SkeletonBlock } from '@/components/SkeletonBlock'
import type { Movie } from '@/api/types'

function ProgrammeRow({ movie, rank }: { movie: Movie; rank: number }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2, delay: rank * 0.05 }}
    >
      <Link
        to={`/movie/${movie.id}`}
        className="flex items-baseline gap-6 py-4 border-b border-ink hover:bg-ticket transition-colors px-2 -mx-2 group"
      >
        <span className="font-label text-muted w-8 flex-shrink-0">0{rank + 2}</span>
        <div className="flex-1 min-w-0">
          <p className="font-display text-xl text-ink group-hover:text-bougainvillea transition-colors leading-tight">{movie.title}</p>
          <p className="font-meta text-muted mt-0.5">{movie.year} · {movie.genres[0]}</p>
        </div>
        <p className="font-archivo text-sm text-muted hidden md:block flex-1">{movie.reason}</p>
        <span className="font-display text-3xl text-bougainvillea flex-shrink-0">{movie.score}</span>
      </Link>
    </motion.div>
  )
}

function PosterCard({ movie }: { movie: Movie }) {
  return (
    <Link to={`/movie/${movie.id}`} className="flex-shrink-0 snap-start group">
      <Poster id={movie.id} title={movie.title} year={movie.year} posterUrl={movie.poster_url} size="md" />
      <p className="font-archivo text-xs text-muted mt-2 max-w-[144px] leading-snug group-hover:text-ink transition-colors">{movie.reason}</p>
    </Link>
  )
}

export default function DashboardPage() {
  const qc = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })
  const { data: recs, isLoading, isError, refetch } = useQuery({
    queryKey: ['recommendations'],
    queryFn: api.getRecommendations,
    staleTime: 5 * 60 * 1000,
  })

  const dismissMutation = useMutation({
    mutationFn: (id: number) => api.postInteraction({ movie_id: id, type: 'dismiss' }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['recommendations'] }) },
  })

  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
  const name = user?.display_name ?? ''

  const genreStr = recs?.sections?.[0]?.movies?.[0]?.genres?.slice(0, 3).join(', ')

  if (isLoading) {
    return (
      <div className="flex-1 bg-cream flex flex-col">
        <NavBar variant="app" user={user ?? undefined} />
        <main id="main-content" className="flex-1 px-6 md:px-12 py-12 max-w-6xl mx-auto w-full space-y-8">
          <SkeletonBlock className="h-16 w-80" />
          <SkeletonBlock className="h-64 w-full" />
          <SkeletonBlock className="h-96 w-full" />
        </main>
      </div>
    )
  }

  if (isError || !recs) {
    return (
      <div className="flex-1 bg-cream flex flex-col">
        <NavBar variant="app" user={user ?? undefined} />
        <main id="main-content" className="flex-1 flex flex-col items-center justify-center gap-4 px-6">
          <p className="font-archivo text-ink">Could not load recommendations.</p>
          <button onClick={() => void refetch()} className="border border-ink font-label text-xs px-4 py-2 hover:bg-ink hover:text-cream transition-colors">
            Try again
          </button>
        </main>
      </div>
    )
  }

  const top = recs.top_pick

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="app" user={user ?? undefined} />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-10 max-w-6xl mx-auto w-full">
        {genreStr && (
          <p className="font-label text-muted mb-2">Tonight · Tuned to {genreStr}</p>
        )}
        <h1 className="font-display text-5xl md:text-7xl text-ink leading-none mb-8">
          {greeting.toUpperCase()}, {name.toUpperCase()}.
        </h1>

        <div className="border-t border-ink mb-10" />

        {/* Top pick */}
        <section className="grid md:grid-cols-[auto_1fr] gap-8 mb-10 items-start">
          <Link to={`/movie/${top.id}`} onClick={() => void api.postInteraction({ movie_id: top.id, type: 'view' })}>
            <Poster id={top.id} title={top.title} year={top.year} posterUrl={top.poster_url} size="lg" />
          </Link>
          <div className="flex flex-col justify-center">
            <p className="font-label text-bougainvillea mb-3">Top Pick · {top.score} Match</p>
            <h2 className="font-display text-5xl md:text-7xl text-ink leading-none mb-4">{top.title.toUpperCase()}</h2>
            <p className="font-archivo text-ink mb-6 max-w-md">{top.reason}</p>
            <div className="flex gap-3 flex-wrap">
              <Link
                to={`/movie/${top.id}`}
                className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:opacity-90 min-h-[44px] flex items-center"
              >
                Open Film
              </Link>
              <button
                onClick={() => dismissMutation.mutate(top.id)}
                className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:bg-ink hover:text-cream transition-colors min-h-[44px]"
              >
                Not For Me
              </button>
            </div>
          </div>
        </section>

        <div className="border-t border-ink mb-8" />

        {/* Programme list */}
        <section className="mb-12">
          <SectionHeading right="Ranked by match" className="mb-4">
            YOUR PROGRAMME
          </SectionHeading>
          <div>
            {recs.ranked.map((movie, i) => (
              <ProgrammeRow key={movie.id} movie={movie} rank={i} />
            ))}
          </div>
        </section>

        <div className="border-t border-ink mb-8" />

        {/* Sections */}
        {recs.sections.map(section => (
          <section key={section.title} className="mb-12">
            <SectionHeading className="mb-6">{section.title.toUpperCase()}</SectionHeading>
            <div className="flex gap-4 overflow-x-auto pb-3 snap-x snap-mandatory">
              {section.movies.map(movie => (
                <PosterCard key={movie.id} movie={movie} />
              ))}
            </div>
          </section>
        ))}
      </main>
    </div>
  )
}
