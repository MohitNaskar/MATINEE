import { Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { NavBar } from '@/components/NavBar'
import { Poster } from '@/components/Poster'
import { TicketStub } from '@/components/TicketStub'
import { SectionHeading } from '@/components/SectionHeading'
import { api } from '@/api/client'
import type { Movie } from '@/api/types'

export default function WatchlistPage() {
  const qc = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })
  const { data: movies, isLoading } = useQuery({
    queryKey: ['watchlist'],
    queryFn: api.getWatchlist,
  })

  const removeMutation = useMutation({
    mutationFn: (movieId: number) => api.removeFromWatchlist(movieId),
    onMutate: async (movieId: number) => {
      await qc.cancelQueries({ queryKey: ['watchlist'] })
      const snapshot = qc.getQueryData<Movie[]>(['watchlist'])
      qc.setQueryData<Movie[]>(['watchlist'], old => old?.filter(m => m.id !== movieId) ?? [])
      return { snapshot }
    },
    onError: (_err, _id, ctx) => {
      if (ctx?.snapshot) qc.setQueryData(['watchlist'], ctx.snapshot)
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ['watchlist'] })
    },
  })

  const count = movies?.length ?? 0

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="app" user={user ?? undefined} />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-6xl mx-auto">
          <header className="mb-8">
            <h1 className="font-display text-5xl md:text-6xl text-ink leading-none mb-2">
              MY WATCHLIST.
            </h1>
            {!isLoading && (
              <p className="font-label text-muted">
                {count} film{count !== 1 ? 's' : ''} saved
              </p>
            )}
          </header>

          <div className="border-t border-ink mb-8" />

          {isLoading && (
            <div className="flex items-center justify-center py-20">
              <span className="font-label text-muted">Loading watchlist…</span>
            </div>
          )}

          {!isLoading && count === 0 && (
            <div className="flex flex-col items-center py-20 gap-6">
              <TicketStub
                topLeft="YOUR WATCHLIST"
                topRight="EMPTY"
                mainContent={
                  <p className="font-display text-3xl text-ink">NOTHING SAVED YET.</p>
                }
                bottomContent={
                  <p className="font-archivo text-sm text-muted">
                    Open a film from your programme and tap "Add to Watchlist".
                  </p>
                }
                className="max-w-sm"
              />
              <Link
                to="/dashboard"
                className="border border-ink font-label text-xs px-6 py-3 hover:bg-ink hover:text-cream transition-colors"
              >
                Go to Programme
              </Link>
            </div>
          )}

          {!isLoading && count > 0 && (
            <>
              <SectionHeading className="mb-6">SAVED FILMS</SectionHeading>
              <ul className="divide-y divide-ink">
                {movies!.map(movie => (
                  <li key={movie.id} className="py-5 flex items-center gap-6">
                    <Link to={`/movie/${movie.id}`} className="flex-shrink-0 group">
                      <Poster
                        id={movie.id}
                        title={movie.title}
                        year={movie.year}
                        posterUrl={movie.poster_url}
                        size="sm"
                        className="group-hover:opacity-90 transition-opacity"
                      />
                    </Link>

                    <div className="flex-1 min-w-0">
                      <Link to={`/movie/${movie.id}`} className="group">
                        <p className="font-display text-2xl text-ink leading-tight group-hover:text-bougainvillea transition-colors">
                          {movie.title}
                        </p>
                      </Link>
                      <p className="font-label text-muted mt-1">
                        {movie.year}
                        {(movie.genres?.length ?? 0) > 0 && ` · ${movie.genres!.join(' · ')}`}
                      </p>
                    </div>

                    <div className="flex items-center gap-4 flex-shrink-0">
                      <Link
                        to={`/movie/${movie.id}`}
                        className="font-label text-xs text-ink border border-ink px-4 py-2 hover:bg-ink hover:text-cream transition-colors min-h-[36px] flex items-center hidden sm:flex"
                      >
                        Open
                      </Link>
                      <button
                        type="button"
                        onClick={() => removeMutation.mutate(movie.id)}
                        disabled={removeMutation.isPending && removeMutation.variables === movie.id}
                        aria-label={`Remove ${movie.title} from watchlist`}
                        className="font-label text-xs text-muted hover:text-bougainvillea transition-colors disabled:opacity-40 min-h-[44px] flex items-center px-2"
                      >
                        Remove
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </main>
    </div>
  )
}
