import { Link } from 'react-router-dom'
import { NavBar } from '@/components/NavBar'

export default function NotFound() {
  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="landing" />
      <main className="flex-1 flex flex-col items-center justify-center px-6 text-center" id="main-content">
        <span className="font-label text-bougainvillea mb-4 block">404</span>
        <h1 className="font-display text-5xl md:text-7xl text-ink mb-6">PAGE NOT FOUND.</h1>
        <p className="font-archivo text-muted mb-8">That screening doesn't exist. Perhaps it's already over.</p>
        <Link to="/" className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:opacity-90">
          Back to Home
        </Link>
      </main>
    </div>
  )
}
