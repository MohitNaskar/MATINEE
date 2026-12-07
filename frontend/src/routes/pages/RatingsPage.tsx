import { useState, useEffect } from 'react'
import * as RadioGroup from '@radix-ui/react-radio-group'
import { useInfiniteQuery, useMutation, useQueryClient, useQuery, type InfiniteData } from '@tanstack/react-query'
import { NavBar } from '@/components/NavBar'
import { TicketStub } from '@/components/TicketStub'
import { api } from '@/api/client'
import { useToast } from '@/components/Toast'
import type { RatingsPage, RatingsSortOrder } from '@/api/types'

const GENRES = ['Sci-Fi', 'Thriller', 'Drama', 'Romance', 'Animation', 'Horror', 'Comedy', 'Crime', 'Adventure', 'Documentary']

export default function RatingsPage() {
  const qc = useQueryClient()
  const { showToast } = useToast()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })
  const [sort, setSort] = useState<RatingsSortOrder>('recent')
  const [genreFilter, setGenreFilter] = useState('')

  const queryKey = ['ratings', sort, genreFilter] as const

  const {
    data,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
    isLoading,
  } = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam }: { pageParam: string | undefined }) =>
      api.getRatings({ cursor: pageParam, limit: 20, sort, genre: genreFilter || undefined }),
    getNextPageParam: (lastPage: RatingsPage) => lastPage.next_cursor ?? undefined,
    initialPageParam: undefined as string | undefined,
  })

  const updateMutation = useMutation({
    mutationFn: ({ movieId, value }: { movieId: number; value: number }) =>
      api.putRating(movieId, value),
    onMutate: async ({ movieId, value }) => {
      await qc.cancelQueries({ queryKey })
      const snapshot = qc.getQueryData<InfiniteData<RatingsPage>>(queryKey)
      qc.setQueryData<InfiniteData<RatingsPage>>(queryKey, old => {
        if (!old) return old
        return {
          ...old,
          pages: old.pages.map(page => ({
            ...page,
            items: page.items.map(item =>
              item.movie_id === movieId ? { ...item, value } : item
            ),
          })),
        }
      })
      return { snapshot }
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.snapshot) qc.setQueryData(queryKey, ctx.snapshot)
      showToast({ title: 'Could not save rating', variant: 'error' })
    },
    onSettled: () => qc.invalidateQueries({ queryKey }),
  })

  const deleteMutation = useMutation({
    mutationFn: (movieId: number) => api.deleteRating(movieId),
    onMutate: async movieId => {
      await qc.cancelQueries({ queryKey })
      const snapshot = qc.getQueryData<InfiniteData<RatingsPage>>(queryKey)
      qc.setQueryData<InfiniteData<RatingsPage>>(queryKey, old => {
        if (!old) return old
        return {
          ...old,
          pages: old.pages.map(page => ({
            ...page,
            items: page.items.filter(item => item.movie_id !== movieId),
            total: Math.max(0, page.total - 1),
          })),
        }
      })
      return { snapshot }
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.snapshot) qc.setQueryData(queryKey, ctx.snapshot)
      showToast({ title: 'Could not remove rating', variant: 'error' })
    },
    onSettled: () => qc.invalidateQueries({ queryKey }),
  })

  const anyPending = updateMutation.isPending || deleteMutation.isPending
  useEffect(() => {
    if (!anyPending) return
    const handler = (e: BeforeUnloadEvent) => { e.preventDefault() }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [anyPending])

  const allRatings = data?.pages.flatMap(p => p.items) ?? []
  const totalRatings = data?.pages[0]?.total ?? 0

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="app" user={user ?? undefined} />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-6xl mx-auto">
          <header className="mb-8">
            <h1 className="font-display text-5xl md:text-6xl text-ink leading-none mb-2">
              MY RATINGS.
            </h1>
            {!isLoading && (
              <p className="font-label text-muted">
                {totalRatings} film{totalRatings !== 1 ? 's' : ''} rated
              </p>
            )}
          </header>

          {/* Filters */}
          <div className="flex flex-wrap items-center gap-4 mb-8 pb-6 border-b border-ink">
            <div className="flex flex-col gap-1">
              <label htmlFor="sort" className="font-label text-muted" style={{ fontSize: '0.625rem' }}>Sort by</label>
              <select
                id="sort"
                value={sort}
                onChange={e => setSort(e.target.value as RatingsSortOrder)}
                className="bg-transparent border-b border-ink text-ink font-label text-xs py-1 outline-none focus:border-bougainvillea appearance-none cursor-pointer pr-4"
              >
                <option value="recent">Most recent</option>
                <option value="highest">Highest rated</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor="genre" className="font-label text-muted" style={{ fontSize: '0.625rem' }}>Genre</label>
              <select
                id="genre"
                value={genreFilter}
                onChange={e => setGenreFilter(e.target.value)}
                className="bg-transparent border-b border-ink text-ink font-label text-xs py-1 outline-none focus:border-bougainvillea appearance-none cursor-pointer pr-4"
              >
                <option value="">All genres</option>
                {GENRES.map(g => <option key={g} value={g}>{g}</option>)}
              </select>
            </div>
          </div>

          {/* Loading state */}
          {isLoading && (
            <div className="flex items-center justify-center py-20">
              <span className="font-label text-muted">Loading ratings…</span>
            </div>
          )}

          {/* Empty state */}
          {!isLoading && allRatings.length === 0 && (
            <div className="flex flex-col items-center py-20 gap-6">
              <TicketStub
                topLeft="YOUR RATINGS"
                topRight="EMPTY"
                mainContent={
                  <p className="font-display text-3xl text-ink">NO RATINGS YET.</p>
                }
                bottomContent={
                  <p className="font-archivo text-sm text-muted">
                    Open a film from your programme and rate it to see it here.
                  </p>
                }
                className="max-w-sm"
              />
            </div>
          )}

          {/* Ratings list */}
          {!isLoading && allRatings.length > 0 && (
            <ul className="divide-y divide-ink">
              {allRatings.map(rating => (
                <li key={rating.id} className="py-5 flex flex-col sm:flex-row sm:items-center gap-4">
                  <div className="flex-1 min-w-0">
                    <p className="font-display text-xl text-ink leading-tight">
                      {rating.movie_title}
                    </p>
                    <p className="font-label text-muted mt-1">
                      {rating.movie_year}
                      {rating.movie_genres.length > 0 && ` · ${rating.movie_genres.join(', ')}`}
                    </p>
                  </div>

                  <div className="flex items-center gap-4">
                    <RadioGroup.Root
                      value={String(rating.value)}
                      onValueChange={val => updateMutation.mutate({ movieId: rating.movie_id, value: Number(val) })}
                      className="flex gap-1"
                      aria-label="Your rating"
                    >
                      {[1, 2, 3, 4, 5].map(n => (
                        <RadioGroup.Item
                          key={n}
                          value={String(n)}
                          aria-label={`${n}`}
                          className={`w-9 h-9 border font-label text-xs flex items-center justify-center cursor-pointer transition-colors focus:outline-none focus-visible:outline-2 focus-visible:outline-bougainvillea ${
                            n <= rating.value
                              ? 'bg-bougainvillea border-bougainvillea text-cream'
                              : 'bg-transparent border-ink text-ink hover:border-bougainvillea'
                          }`}
                        >
                          {n}
                        </RadioGroup.Item>
                      ))}
                    </RadioGroup.Root>

                    <button
                      type="button"
                      onClick={() => deleteMutation.mutate(rating.movie_id)}
                      disabled={deleteMutation.isPending}
                      aria-label={`Remove rating for ${rating.movie_title}`}
                      className="font-label text-xs text-muted hover:text-bougainvillea transition-colors disabled:opacity-40 min-h-[44px] flex items-center px-2"
                    >
                      Remove
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {/* Load more */}
          {hasNextPage && (
            <div className="mt-8 flex justify-center">
              <button
                type="button"
                onClick={() => void fetchNextPage()}
                disabled={isFetchingNextPage}
                className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:bg-ink hover:text-cream transition-colors disabled:opacity-60"
              >
                {isFetchingNextPage ? 'Loading…' : 'Load more'}
              </button>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
