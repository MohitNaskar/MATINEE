import { Link, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'

function AccountSection() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const { data: user, isLoading } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  const logoutMutation = useMutation({
    mutationFn: api.logout,
    onMutate: async () => {
      await qc.cancelQueries({ queryKey: ['me'] })
      qc.setQueryData(['me'], null)
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['me'] })
      void navigate('/')
    },
  })

  if (isLoading) {
    return <div className="h-[132px]" aria-hidden="true" />
  }

  if (user) {
    return (
      <ul className="space-y-0">
        <li>
          <Link
            to="/settings"
            className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center"
          >
            Profile settings
          </Link>
        </li>
        <li>
          <button
            type="button"
            onClick={() => logoutMutation.mutate()}
            disabled={logoutMutation.isPending}
            className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center disabled:opacity-60"
          >
            Sign out
          </button>
        </li>
      </ul>
    )
  }

  return (
    <ul className="space-y-0">
      <li>
        <Link
          to="/login"
          className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center"
        >
          Sign in
        </Link>
      </li>
      <li>
        <Link
          to="/signup"
          className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center"
        >
          Create account
        </Link>
      </li>
    </ul>
  )
}

interface FooterProps {
  variant?: 'full' | 'compact'
}

export function Footer({ variant = 'full' }: FooterProps) {
  const year = new Date().getFullYear()

  if (variant === 'compact') {
    return (
      <footer className="bg-cream border-t border-ink" style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}>
        <div className="max-w-6xl mx-auto px-6 py-4 flex flex-wrap items-center gap-x-6 gap-y-1">
          <Link to="/" className="font-display text-sm text-ink">
            MATINÉE
          </Link>
          <span className="font-label text-muted">© {year}</span>
          <Link
            to="/terms"
            className="font-archivo text-sm text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center"
          >
            Terms of Use
          </Link>
          <Link
            to="/privacy"
            className="font-archivo text-sm text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center"
          >
            Privacy Policy
          </Link>
        </div>
      </footer>
    )
  }

  return (
    <footer className="bg-cream">
      {/* 2px solid rule + dashed perforation */}
      <div className="border-t-2 border-ink" />
      <div className="border-t border-dashed border-ink" />

      <div className="max-w-6xl mx-auto px-6 pt-10 pb-8">
        {/* Brand + link columns */}
        <div className="grid grid-cols-1 lg:grid-cols-[5fr_7fr] gap-10">
          {/* Brand */}
          <div>
            <Link
              to="/"
              className="font-display text-2xl text-ink hover:text-bougainvillea transition-colors"
            >
              MATINÉE
            </Link>
            <p className="font-label text-muted mt-2">Films picked for you</p>
          </div>

          {/* Link groups */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-8">
            {/* Explore */}
            <nav aria-label="Explore">
              <h2 className="font-label text-muted mb-2">Explore</h2>
              <ul className="space-y-0">
                <li>
                  <Link to="/" className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center">
                    Home
                  </Link>
                </li>
                <li>
                  <Link to="/dashboard" className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center">
                    My programme
                  </Link>
                </li>
                <li>
                  <Link to="/ratings" className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center">
                    My ratings
                  </Link>
                </li>
                <li>
                  <Link to="/how-it-works" className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center">
                    How it works
                  </Link>
                </li>
              </ul>
            </nav>

            {/* Account */}
            <nav aria-label="Account">
              <h2 className="font-label text-muted mb-2">Account</h2>
              <AccountSection />
            </nav>

            {/* About */}
            <nav aria-label="About">
              <h2 className="font-label text-muted mb-2">About</h2>
              <ul className="space-y-0">
                <li>
                  <Link to="/terms" className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center">
                    Terms of Use
                  </Link>
                </li>
                <li>
                  <Link to="/privacy" className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center">
                    Privacy Policy
                  </Link>
                </li>
                <li>
                  <Link to="/contact" className="font-archivo text-sm font-semibold text-ink underline-offset-2 hover:underline min-h-[44px] flex items-center">
                    Contact
                  </Link>
                </li>
              </ul>
            </nav>
          </div>
        </div>

        {/* Data credits */}
        <div className="border-t border-ink mt-10 pt-6 grid grid-cols-1 lg:grid-cols-2 gap-4">
          <p className="font-archivo text-xs text-muted leading-relaxed">
            Recommendations are trained on the MovieLens dataset from{' '}
            <a
              href="https://grouplens.org"
              target="_blank"
              rel="noopener noreferrer"
              aria-label="GroupLens Research, University of Minnesota (opens in new tab)"
              className="underline underline-offset-2 hover:text-ink"
            >
              GroupLens Research, University of Minnesota
            </a>
            .
          </p>
          <p className="font-archivo text-xs text-muted leading-relaxed">
            This product uses the{' '}
            <a
              href="https://www.themoviedb.org"
              target="_blank"
              rel="noopener noreferrer"
              aria-label="TMDB API (opens in new tab)"
              className="underline underline-offset-2 hover:text-ink"
            >
              TMDB API
            </a>{' '}
            but is not endorsed or certified by TMDB.
          </p>
        </div>
      </div>

      {/* Bottom bougainvillea strip */}
      <div
        className="bg-bougainvillea"
        style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
      >
        <div className="max-w-6xl mx-auto px-6 py-4 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-2">
          <span className="font-label text-cream">© {year} Matinée</span>
          <span className="font-label text-cream">Every pick comes with a reason</span>
        </div>
      </div>
    </footer>
  )
}
