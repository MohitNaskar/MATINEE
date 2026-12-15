import { lazy, Suspense, useEffect } from 'react'
import { createBrowserRouter, RouterProvider, Outlet, useLocation } from 'react-router-dom'
import { ProtectedRoute } from './ProtectedRoute'
import { Footer } from '@/components/Footer'
import { WakingUpBanner } from '@/components/WakingUpBanner'

const Landing = lazy(() => import('./pages/Landing'))
const Signup = lazy(() => import('./pages/Signup'))
const Login = lazy(() => import('./pages/Login'))
const Onboarding = lazy(() => import('./pages/Onboarding'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const MovieDetailPage = lazy(() => import('./pages/MovieDetailPage'))
const NotFound = lazy(() => import('./pages/NotFound'))
const RatingsPage = lazy(() => import('./pages/RatingsPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))
const WatchlistPage = lazy(() => import('./pages/WatchlistPage'))
const TermsPage = lazy(() => import('./pages/TermsPage'))
const PrivacyPage = lazy(() => import('./pages/PrivacyPage'))
const ContactPage = lazy(() => import('./pages/ContactPage'))
const HowItWorksPage = lazy(() => import('./pages/HowItWorksPage'))

function PageLoader() {
  return (
    <div className="flex-1 bg-cream flex items-center justify-center">
      <span className="font-label text-muted">Loading…</span>
    </div>
  )
}

function RootLayout({ variant }: { variant: 'full' | 'compact' }) {
  const { pathname } = useLocation()

  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: 'instant' })
  }, [pathname])

  return (
    <div className="min-h-dvh bg-cream flex flex-col">
      <WakingUpBanner />
      <Outlet />
      <Footer variant={variant} />
    </div>
  )
}

const router = createBrowserRouter([
  {
    element: (
      <Suspense fallback={<PageLoader />}>
        <RootLayout variant="full" />
      </Suspense>
    ),
    children: [
      { path: '/', element: <Landing /> },
      {
        path: '/dashboard',
        element: <ProtectedRoute><DashboardPage /></ProtectedRoute>,
      },
      {
        path: '/movie/:id',
        element: <ProtectedRoute><MovieDetailPage /></ProtectedRoute>,
      },
      {
        path: '/ratings',
        element: <ProtectedRoute><RatingsPage /></ProtectedRoute>,
      },
      {
        path: '/watchlist',
        element: <ProtectedRoute><WatchlistPage /></ProtectedRoute>,
      },
      {
        path: '/settings',
        element: <ProtectedRoute><SettingsPage /></ProtectedRoute>,
      },
      { path: '/terms', element: <TermsPage /> },
      { path: '/privacy', element: <PrivacyPage /> },
      { path: '/contact', element: <ContactPage /> },
      { path: '/how-it-works', element: <HowItWorksPage /> },
      { path: '*', element: <NotFound /> },
    ],
  },
  {
    element: (
      <Suspense fallback={<PageLoader />}>
        <RootLayout variant="compact" />
      </Suspense>
    ),
    children: [
      { path: '/signup', element: <Signup /> },
      { path: '/login', element: <Login /> },
      {
        path: '/onboarding',
        element: <ProtectedRoute><Onboarding /></ProtectedRoute>,
      },
    ],
  },
])

export function AppRouter() {
  return <RouterProvider router={router} />
}
