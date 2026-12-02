import { Link } from 'react-router-dom'
import { NavBar } from '@/components/NavBar'
import { TicketStub } from '@/components/TicketStub'
import { ScoreStamp } from '@/components/ScoreStamp'

export default function Landing() {
  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="landing" />

      <main id="main-content" className="flex-1">
        {/* Hero */}
        <section className="px-6 md:px-12 py-12 md:py-20">
          <div className="max-w-6xl mx-auto grid md:grid-cols-2 gap-12 items-start">
            <div>
              <p className="font-label text-bougainvillea mb-6">Recommendations for people, not crowds</p>
              <h1 className="font-display text-6xl sm:text-7xl md:text-8xl lg:text-9xl text-ink leading-none mb-8">
                FILMS<br />PICKED<br />FOR YOU.
              </h1>
              <p className="font-archivo text-lg text-ink mb-10 max-w-sm">
                Tell us your age, your genres and a sentence about your taste. We build your first programme, then learn from every film you open.
              </p>
              <div className="flex flex-wrap gap-3">
                <Link
                  to="/signup"
                  className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:opacity-90 min-h-[44px] flex items-center"
                >
                  Create Account
                </Link>
                <a
                  href="#how-it-works"
                  className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:bg-ink hover:text-cream transition-colors min-h-[44px] flex items-center"
                >
                  How it Works
                </a>
              </div>
            </div>

            <div className="flex justify-center md:justify-end">
              <TicketStub
                topLeft="ADMIT ONE"
                topRight="NO. 0001"
                mainContent={
                  <div>
                    <p className="font-label text-muted mb-2">Tonight's Pick</p>
                    <h2 className="font-display text-5xl text-ink mb-2">ARRIVAL</h2>
                    <p className="font-meta text-muted">2016 · Sci-Fi</p>
                  </div>
                }
                bottomContent={
                  <div className="flex items-start justify-between gap-4">
                    <p className="font-archivo text-sm text-ink">
                      Because you liked <strong>Interstellar</strong> and <strong>Contact</strong>.
                    </p>
                    <ScoreStamp score={94} />
                  </div>
                }
                className="w-full max-w-md"
              />
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="border-t border-ink">
          <div className="max-w-6xl mx-auto grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-ink">
            {[
              { n: '01', title: 'Tell us about you', body: 'Age group, favourite genres, a line in your own words.' },
              { n: '02', title: 'Get your programme', body: 'Picks matched to viewers like you, from the first minute.' },
              { n: '03', title: 'Open a film, learn more', body: 'Every pick arrives with a plain-English reason.' },
            ].map(({ n, title, body }) => (
              <div key={n} className="px-8 py-10">
                <span className="font-label text-bougainvillea block mb-3">{n}</span>
                <h3 className="font-display text-2xl text-ink mb-3">{title}</h3>
                <p className="font-archivo text-muted">{body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Stats strip */}
        <section className="bg-bougainvillea border-t border-ink">
          <div className="max-w-6xl mx-auto grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-cream/30">
            {[
              '1,000,209 Ratings',
              '6,040 Viewers',
              'Every pick comes with a reason',
            ].map(stat => (
              <div key={stat} className="px-8 py-5 flex items-center">
                <span className="font-label text-cream">{stat}</span>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  )
}
