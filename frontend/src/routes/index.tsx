import { lazy, Suspense } from 'react'
import { BrowserRouter, Routes, Route, Outlet } from 'react-router-dom'
import { ProtectedRoute } from './ProtectedRoute'
import { Footer } from '@/components/Footer'

const Landing = lazy(() => import('./pages/Landing'))
const Signup = lazy(() => import('./pages/Signup'))
const Login = lazy(() => import('./pages/Login'))
const Onboarding = lazy(() => import('./pages/Onboarding'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const MovieDetailPage = lazy(() => import('./pages/MovieDetailPage'))
const NotFound = lazy(() => import('./pages/NotFound'))
const RatingsPage = lazy(() => import('./pages/RatingsPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))
const TermsPage = lazy(() => import('./pages/TermsPage'))
const PrivacyPage = lazy(() => import('./pages/PrivacyPage'))
const ContactPage = lazy(() => import('./pages/ContactPage'))

function PageLoader() {
  return (
    <div className="flex-1 bg-cream flex items-center justify-center">
      <span className="font-label text-muted">Loading…</span>
    </div>
  )
}

function RootLayout({ variant }: { variant: 'full' | 'compact' }) {
  return (
    <div className="min-h-dvh bg-cream flex flex-col">
      <Outlet />
      <Footer variant={variant} />
    </div>
  )
}

export function AppRouter() {
  return (
    <BrowserRouter>
      <Suspense fallback={<PageLoader />}>
        <Routes>
          {/* Full footer: landing, dashboard, movie detail, ratings, settings, legal, 404 */}
          <Route element={<RootLayout variant="full" />}>
            <Route path="/" element={<Landing />} />
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <DashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/movie/:id"
              element={
                <ProtectedRoute>
                  <MovieDetailPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/ratings"
              element={
                <ProtectedRoute>
                  <RatingsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/settings"
              element={
                <ProtectedRoute>
                  <SettingsPage />
                </ProtectedRoute>
              }
            />
            <Route path="/terms" element={<TermsPage />} />
            <Route path="/privacy" element={<PrivacyPage />} />
            <Route path="/contact" element={<ContactPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>

          {/* Compact footer: auth + onboarding */}
          <Route element={<RootLayout variant="compact" />}>
            <Route path="/signup" element={<Signup />} />
            <Route path="/login" element={<Login />} />
            <Route
              path="/onboarding"
              element={
                <ProtectedRoute>
                  <Onboarding />
                </ProtectedRoute>
              }
            />
          </Route>
        </Routes>
      </Suspense>
    </BrowserRouter>
  )
}
