import { Link, useParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { api } from '@/api/client'
import { NavBar } from '@/components/NavBar'
import { Poster } from '@/components/Poster'
import { TicketStub } from '@/components/TicketStub'
import { ScoreStamp } from '@/components/ScoreStamp'
import { SectionHeading } from '@/components/SectionHeading'
import { SkeletonBlock } from '@/components/SkeletonBlock'

export default function MovieDetailPage() {
  const { id } = useParams<{ id: string }>()
  const qc = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  const { data: movie, isLoading, isError } = useQuery({
    queryKey: ['movie', id],
    queryFn: () => api.getMovie(parseInt(id!)),
    enabled: !!id,
  })

  const { data: similar } = useQuery({
    queryKey: ['similar', id],
    queryFn: () => api.getSimilarMovies(parseInt(id!)),
    enabled: !!id,
  })

  const watchlistMutation = useMutation({
    mutationFn: async () => {
      if (movie?.in_watchlist) {
        await api.removeFromWatchlist(parseInt(id!))
      } else {
        await api.addToWatchlist(parseInt(id!))
      }
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['movie', id] })
      void qc.invalidateQueries({ queryKey: ['watchlist'] })
    },
  })

  const rateMutation = useMutation({
    mutationFn: (value: number) => api.putRating(parseInt(id!), value),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['movie', id] })
      void qc.invalidateQueries({ queryKey: ['ratings'] })
    },
  })

  const anyPending = rateMutation.isPending || watchlistMutation.isPending
  useEffect(() => {
    if (!anyPending) return
    const handler = (e: BeforeUnloadEvent) => { e.preventDefault() }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [anyPending])

  if (isLoading) {
    return (
      <div className="flex-1 bg-cream flex flex-col">
        <NavBar variant="app" user={user ?? undefined} backTo="/dashboard" backLabel="Back to programme" />
        <main id="main-content" className="flex-1 px-6 md:px-12 py-12 max-w-6xl mx-auto w-full">
          <div className="grid md:grid-cols-[280px_1fr] gap-10">
            <SkeletonBlock className="w-56 h-80" />
            <div className="space-y-4">
              <SkeletonBlock className="h-16 w-64" />
              <SkeletonBlock className="h-4 w-full" />
              <SkeletonBlock className="h-4 w-3/4" />
              <SkeletonBlock className="h-24 w-full" />
            </div>
          </div>
        </main>
      </div>
    )
  }

  if (isError || !movie) {
    return (
      <div className="flex-1 bg-cream flex flex-col">
        <NavBar variant="app" user={user ?? undefined} backTo="/dashboard" backLabel="Back to programme" />
        <main id="main-content" className="flex-1 flex flex-col items-center justify-center gap-4 px-6">
          <p className="font-archivo text-ink">Film not found.</p>
          <Link to="/dashboard" className="border border-ink font-label text-xs px-4 py-2 hover:bg-ink hover:text-cream transition-colors">
            Back to Programme
          </Link>
        </main>
      </div>
    )
  }

  const metaRows: { label: string; value: string | number }[] = [
    { label: 'Year', value: movie.year },
    { label: 'Genres', value: movie.genres.join(' · ') },
    ...(movie.director ? [{ label: 'Director', value: movie.director }] : []),
    ...(movie.plot ? [{ label: 'Plot', value: movie.plot }] : []),
  ]

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="app" user={user ?? undefined} backTo="/dashboard" backLabel="Back to programme" />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12 max-w-6xl mx-auto w-full">
        {/* Main detail */}
        <section className="grid md:grid-cols-[280px_1fr] gap-10 mb-12 items-start">
          <Poster id={movie.id} title={movie.title} year={movie.year} posterUrl={movie.poster_url} size="lg" />

          <div>
            <p className="font-label text-bougainvillea mb-3">Film No. {String(movie.id).padStart(4, '0')}</p>
            <h1 className="font-display text-5xl md:text-7xl text-ink leading-none mb-6">{movie.title.toUpperCase()}</h1>

            {/* Meta table */}
            <table className="w-full mb-6 border-t border-ink">
              <tbody>
                {metaRows.map(r => (
                  <tr key={r.label} className="border-b border-ink">
                    <td className="font-label text-muted py-3 pr-6 w-28 align-top">{r.label}</td>
                    <td className="font-archivo text-sm text-ink py-3 leading-relaxed">{r.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* Ticket stub */}
            {movie.reason && (
              <TicketStub
                topLeft="Why this for you"
                mainContent={
                  <p className="font-archivo text-sm text-ink leading-relaxed">
                    {movie.reason}
                  </p>
                }
                bottomContent={
                  <div className="flex items-center justify-between">
                    <span className="font-label text-muted">
                      {movie.user_rating ? `Your rating: ${movie.user_rating}/5` : 'Your rating: not yet'}
                    </span>
                    {movie.score && <ScoreStamp score={movie.score} />}
                  </div>
                }
                className="mb-6"
              />
            )}

            {/* Actions */}
            <div className="flex flex-col gap-4">
              <div>
                <p className="font-label text-muted mb-2" style={{ fontSize: '0.625rem' }}>
                  {movie.user_rating ? `YOUR RATING: ${movie.user_rating}/5` : 'RATE THIS FILM'}
                </p>
                <div className="flex gap-1">
                  {[1, 2, 3, 4, 5].map(n => (
                    <button
                      key={n}
                      type="button"
                      onClick={() => rateMutation.mutate(n)}
                      disabled={rateMutation.isPending}
                      aria-label={`Rate ${n} out of 5`}
                      className={`w-10 h-10 border font-label text-xs flex items-center justify-center transition-colors focus-visible:outline-2 focus-visible:outline-bougainvillea disabled:opacity-60 ${
                        n <= (rateMutation.isPending ? (rateMutation.variables ?? 0) : (movie.user_rating ?? 0))
                          ? 'bg-bougainvillea border-bougainvillea text-cream'
                          : 'bg-transparent border-ink text-ink hover:border-bougainvillea'
                      }`}
                    >
                      {n}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex gap-3 flex-wrap">
                <button
                  onClick={() => watchlistMutation.mutate()}
                  disabled={watchlistMutation.isPending}
                  aria-busy={watchlistMutation.isPending}
                  className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:bg-ink hover:text-cream transition-colors disabled:opacity-60 min-h-[44px] min-w-[180px]"
                >
                  {watchlistMutation.isPending
                    ? (movie.in_watchlist ? 'Removing…' : 'Adding…')
                    : (movie.in_watchlist ? 'In Watchlist ✓' : 'Add to Watchlist')}
                </button>
              </div>
            </div>
          </div>
        </section>

        <div className="border-t border-ink mb-8" />

        {/* More like this */}
        {similar && similar.length > 0 && (
          <section>
            <SectionHeading className="mb-6">MORE LIKE THIS</SectionHeading>
            <div className="flex gap-4 overflow-x-auto pb-3 snap-x snap-mandatory">
              {similar.map(film => (
                <Link key={film.id} to={`/movie/${film.id}`} className="flex-shrink-0 snap-start group">
                  <Poster id={film.id} title={film.title} year={film.year} posterUrl={film.poster_url} size="md" />
                  <p className="font-archivo text-xs text-muted mt-2 max-w-[144px] leading-snug group-hover:text-ink transition-colors">{film.reason}</p>
                </Link>
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  )
}
