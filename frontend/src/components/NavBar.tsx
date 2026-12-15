import { useState, useEffect, useLayoutEffect, useRef } from 'react'
import { Link, useNavigate, useLocation } from 'react-router-dom'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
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

interface MobileMenuPanelProps {
  open: boolean
  onClose: () => void
  user: User
  onLogout: () => void
  triggerRef: React.RefObject<HTMLButtonElement>
  currentPath: string
}

const APP_NAV_LINKS = [
  { to: '/dashboard', label: 'Programme' },
  { to: '/ratings', label: 'My ratings' },
  { to: '/watchlist', label: 'Watchlist' },
]

function MobileMenuPanel({ open, onClose, user, onLogout, triggerRef, currentPath }: MobileMenuPanelProps) {
  const panelRef = useRef<HTMLDivElement>(null)
  const shouldReduceMotion = useReducedMotion()

  // Return focus to trigger button when closed
  const prevOpenRef = useRef(open)
  useEffect(() => {
    if (prevOpenRef.current && !open) {
      triggerRef.current?.focus()
    }
    prevOpenRef.current = open
  }, [open, triggerRef])

  // Focus trap + Escape key
  useEffect(() => {
    if (!open) return
    const panel = panelRef.current
    if (!panel) return

    const FOCUSABLE = 'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'
    const getFocusable = () => Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE))

    // Focus first element on open
    requestAnimationFrame(() => { getFocusable()[0]?.focus() })

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
        return
      }
      if (e.key !== 'Tab') return
      const els = getFocusable()
      if (!els.length) return
      const first = els[0]
      const last = els[els.length - 1]
      if (e.shiftKey) {
        if (document.activeElement === first) { e.preventDefault(); last.focus() }
      } else {
        if (document.activeElement === last) { e.preventDefault(); first.focus() }
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose])

  const duration = shouldReduceMotion ? 0 : 0.15
  const yOffset = shouldReduceMotion ? 0 : -8

  return (
    <AnimatePresence>
      {open && (
        <>
          {/* Invisible backdrop — tap outside to close */}
          <motion.div
            className="fixed inset-0 z-40 lg:hidden"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration }}
            onClick={onClose}
            aria-hidden="true"
          />

          {/* Menu panel */}
          <motion.div
            ref={panelRef}
            id="mobile-menu"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="fixed inset-x-0 bottom-0 z-50 bg-cream border-t border-ink flex flex-col overflow-y-auto lg:hidden"
            style={{
              top: 'var(--navbar-h, 56px)',
              paddingBottom: 'env(safe-area-inset-bottom)',
            }}
            initial={{ opacity: 0, y: yOffset }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: yOffset }}
            transition={{ duration, ease: 'easeOut' }}
          >
            {/* Nav links */}
            <nav className="flex-1" aria-label="Mobile navigation">
              {APP_NAV_LINKS.map(({ to, label }) => (
                <Link
                  key={to}
                  to={to}
                  onClick={onClose}
                  aria-current={currentPath.startsWith(to) ? 'page' : undefined}
                  className="flex items-center px-6 min-h-[56px] border-b border-ink font-display text-3xl text-ink uppercase hover:text-bougainvillea transition-colors aria-[current=page]:text-bougainvillea"
                >
                  {label}
                </Link>
              ))}
            </nav>

            {/* Auth actions at bottom */}
            <div className="border-t border-ink p-6 space-y-3">
              <p className="font-label text-muted" style={{ fontSize: '0.625rem' }}>
                Signed in as {user.display_name ?? user.username}
              </p>
              <Link
                to="/settings"
                onClick={onClose}
                aria-current={currentPath === '/settings' ? 'page' : undefined}
                className="w-full border border-ink font-label text-ink px-6 py-3 text-center hover:bg-ink hover:text-cream transition-colors min-h-[44px] flex items-center justify-center aria-[current=page]:bg-ink aria-[current=page]:text-cream"
              >
                Profile Settings
              </Link>
              <button
                type="button"
                onClick={() => { onLogout(); onClose() }}
                className="w-full font-archivo text-sm text-ink underline hover:text-bougainvillea min-h-[44px] flex items-center justify-center"
              >
                Sign out
              </button>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}

export function NavBar({ user, variant = 'landing', stepLabel, backLabel, backTo }: NavBarProps) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const headerRef = useRef<HTMLElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)

  // Measure header height and expose as CSS var for panel positioning
  useLayoutEffect(() => {
    const measure = () => {
      const h = headerRef.current?.offsetHeight ?? 56
      document.documentElement.style.setProperty('--navbar-h', `${h}px`)
    }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [])

  // Close menu on route change
  useEffect(() => { setMenuOpen(false) }, [location.pathname])

  // Close menu when viewport reaches lg breakpoint (1024px)
  useEffect(() => {
    const mq = window.matchMedia('(min-width: 1024px)')
    const handler = (e: MediaQueryListEvent) => { if (e.matches) setMenuOpen(false) }
    mq.addEventListener('change', handler)
    return () => mq.removeEventListener('change', handler)
  }, [])

  // Body scroll lock — paddingRight prevents layout shift when scrollbar disappears
  useEffect(() => {
    if (!menuOpen) {
      document.body.style.overflow = ''
      document.body.style.paddingRight = ''
      return
    }
    const scrollbarW = window.innerWidth - document.documentElement.clientWidth
    document.body.style.overflow = 'hidden'
    document.body.style.paddingRight = `${scrollbarW}px`
    return () => {
      document.body.style.overflow = ''
      document.body.style.paddingRight = ''
    }
  }, [menuOpen])

  async function handleLogout() {
    setMenuOpen(false)
    await api.logout()
    queryClient.clear()
    navigate('/')
  }

  return (
    <>
      <header ref={headerRef} className="bg-cream border-b border-ink">
        <nav className="relative flex items-center justify-between px-6 py-4" aria-label="Main navigation">
          {/* Left: logo or back link */}
          {variant === 'app' && backTo ? (
            <Link to={backTo} className="font-archivo text-sm text-ink hover:text-bougainvillea flex items-center gap-1">
              ← {backLabel ?? 'Back'}
            </Link>
          ) : (
            <Link to={variant === 'app' ? '/dashboard' : '/'} className="font-display text-lg tracking-tight text-ink">
              MATINÉE
            </Link>
          )}

          {/* Center logo — app variant only, hidden on mobile to avoid overlap with hamburger */}
          {variant === 'app' && (
            <Link
              to="/dashboard"
              className="font-display text-lg tracking-tight text-ink absolute left-1/2 -translate-x-1/2 hidden lg:block"
            >
              MATINÉE
            </Link>
          )}

          {/* Right: desktop nav links (hidden below lg) */}
          <div className="hidden lg:flex items-center gap-6">
            {variant === 'landing' && (
              <>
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
                <Link to="/watchlist" className="font-archivo text-sm text-ink hover:text-bougainvillea">Watchlist</Link>
                <Link
                  to="/settings"
                  className="border border-ink font-label text-ink px-3 py-1 hover:bg-ink hover:text-cream transition-colors"
                >
                  {user.username ?? user.display_name}
                </Link>
                <button
                  onClick={() => void handleLogout()}
                  className="font-archivo text-sm text-ink hover:text-bougainvillea"
                >
                  Sign out
                </button>
              </>
            )}
          </div>

          {/* Mobile: show auth/step label for auth variant */}
          {variant === 'auth' && (
            <div className="lg:hidden flex items-center gap-4">
              {stepLabel && <span className="font-label text-muted text-xs">{stepLabel}</span>}
              {backTo && !stepLabel && (
                <Link to={backTo} className="font-archivo text-sm text-ink hover:text-bougainvillea">← Back</Link>
              )}
            </div>
          )}

          {/* Mobile: show sign in / join for landing variant */}
          {variant === 'landing' && (
            <div className="lg:hidden flex items-center gap-4">
              <Link to="/login" className="font-archivo text-sm text-ink hover:text-bougainvillea">Sign in</Link>
              <Link to="/signup" className="bg-bougainvillea text-cream font-archivo font-semibold text-sm px-4 py-2 uppercase tracking-wide hover:opacity-90">JOIN</Link>
            </div>
          )}

          {/* Mobile: hamburger button for app variant */}
          {variant === 'app' && (
            <button
              ref={triggerRef}
              type="button"
              className="lg:hidden w-11 h-11 flex items-center justify-center text-ink focus-visible:outline-2 focus-visible:outline-bougainvillea"
              aria-label={menuOpen ? 'Close menu' : 'Open menu'}
              aria-expanded={menuOpen}
              aria-controls="mobile-menu"
              onClick={() => setMenuOpen(v => !v)}
            >
              <svg width="20" height="14" viewBox="0 0 20 14" fill="none" aria-hidden="true">
                <line
                  x1="0" y1="1" x2="20" y2="1"
                  stroke="currentColor" strokeWidth="1.5" strokeLinecap="square"
                  style={{
                    transformOrigin: '10px 1px',
                    transform: menuOpen ? 'translateY(6px) rotate(45deg)' : 'none',
                    transition: 'transform 150ms ease',
                  }}
                />
                <line
                  x1="0" y1="7" x2="20" y2="7"
                  stroke="currentColor" strokeWidth="1.5" strokeLinecap="square"
                  style={{
                    opacity: menuOpen ? 0 : 1,
                    transition: 'opacity 150ms ease',
                  }}
                />
                <line
                  x1="0" y1="13" x2="20" y2="13"
                  stroke="currentColor" strokeWidth="1.5" strokeLinecap="square"
                  style={{
                    transformOrigin: '10px 13px',
                    transform: menuOpen ? 'translateY(-6px) rotate(-45deg)' : 'none',
                    transition: 'transform 150ms ease',
                  }}
                />
              </svg>
            </button>
          )}
        </nav>
      </header>

      {/* Mobile menu — rendered outside header so it can position relative to viewport */}
      {variant === 'app' && user && (
        <MobileMenuPanel
          open={menuOpen}
          onClose={() => setMenuOpen(false)}
          user={user}
          onLogout={handleLogout}
          triggerRef={triggerRef}
          currentPath={location.pathname}
        />
      )}
    </>
  )
}
