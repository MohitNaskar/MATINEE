import { Link, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import type { User } from '@/api/types'

interface NavBarProps {
  user?: User | null
  variant?: 'landing' | 'auth' | 'app'
  stepLabel?: string
  backLabel?: string
  backTo?: string
}

export function NavBar({ user, variant = 'landing', stepLabel, backLabel, backTo }: NavBarProps) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  async function handleLogout() {
    await api.logout()
    queryClient.clear()
    navigate('/')
  }

  return (
    <header className="bg-cream border-b border-ink">
      <nav className="relative flex items-center justify-between px-6 py-4" aria-label="Main navigation">
        {variant === 'app' && backTo ? (
          <Link to={backTo} className="font-archivo text-sm text-ink hover:text-bougainvillea flex items-center gap-1">
            ← {backLabel ?? 'Back'}
          </Link>
        ) : (
          <Link to="/" className="font-display text-lg tracking-tight text-ink">
            MATINÉE
          </Link>
        )}

        {variant === 'app' && (
          <Link to="/" className="font-display text-lg tracking-tight text-ink absolute left-1/2 -translate-x-1/2">
            MATINÉE
          </Link>
        )}

        <div className="flex items-center gap-6">
          {variant === 'landing' && (
            <>
              <a href="#how-it-works" className="font-archivo text-sm text-ink hover:text-bougainvillea">How it works</a>
              <Link to="/login" className="font-archivo text-sm text-ink hover:text-bougainvillea">Sign in</Link>
              <Link to="/signup" className="bg-bougainvillea text-cream font-archivo font-semibold text-sm px-5 py-2 uppercase tracking-wide hover:opacity-90">JOIN</Link>
            </>
          )}
          {variant === 'auth' && (
            <>
              {stepLabel && <span className="font-label text-muted">{stepLabel}</span>}
              {backTo && !stepLabel && (
                <Link to={backTo} className="font-archivo text-sm text-ink hover:text-bougainvillea">← Back to home</Link>
              )}
            </>
          )}
          {variant === 'app' && user && (
            <>
              <Link to="/dashboard" className="font-archivo text-sm text-ink hover:text-bougainvillea">Programme</Link>
              <Link to="/ratings" className="font-archivo text-sm text-ink hover:text-bougainvillea">My ratings</Link>
              <button
                onClick={() => void handleLogout()}
                className="border border-ink font-label text-ink px-3 py-1 hover:bg-ink hover:text-cream transition-colors"
                aria-label="Account menu"
              >
                {user.username ?? user.display_name}
              </button>
            </>
          )}
        </div>
      </nav>
    </header>
  )
}
