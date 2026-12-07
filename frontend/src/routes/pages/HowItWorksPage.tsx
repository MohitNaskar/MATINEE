import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { NavBar } from '@/components/NavBar'
import { api } from '@/api/client'

export default function HowItWorksPage() {
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant={user ? 'app' : 'landing'} user={user ?? undefined} />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-4xl mx-auto">

          {/* Header */}
          <header className="mb-16">
            <p className="font-label text-bougainvillea mb-4">The method</p>
            <h1 className="font-display text-6xl md:text-8xl text-ink leading-none mb-6">
              HOW IT<br />WORKS.
            </h1>
            <p className="font-archivo text-lg text-muted max-w-xl">
              Matinée learns from real viewing patterns to recommend films that match your specific taste — not what's trending.
            </p>
          </header>

          {/* Step-by-step */}
          <section className="mb-16">
            <h2 className="font-label text-muted mb-8">The three steps</h2>
            <div className="space-y-0 divide-y divide-ink border-t border-ink">
              {[
                {
                  n: '01',
                  title: 'Tell us about you',
                  body: 'When you sign up you answer five quick questions: your age group, gender, occupation, the genres you love, and up to five films that mean something to you. You can also write a short sentence in your own words — something like "I like slow burns with morally complex characters." These answers are your starting profile. They shape your first programme before you have rated a single film.',
                },
                {
                  n: '02',
                  title: 'Get your programme',
                  body: 'Your dashboard shows a ranked list of picks with a score and a plain-English reason for each one — "Matches your Drama and Thriller taste" or "Popular with viewers like you." The score reflects how well a film matches your genre preferences weighted by how many people in our dataset watched and enjoyed it. Films you have already rated or added to your watchlist are never shown again.',
                },
                {
                  n: '03',
                  title: 'Rate films, improve picks',
                  body: 'Every time you rate a film your profile grows more precise. Future recommendations factor in what you have already seen and enjoyed. Rate enough films and the system stops relying on your initial answers and starts relying on your actual viewing history instead.',
                },
              ].map(({ n, title, body }) => (
                <div key={n} className="py-10 grid md:grid-cols-[120px_1fr] gap-6">
                  <span className="font-display text-5xl text-bougainvillea">{n}</span>
                  <div>
                    <h3 className="font-display text-3xl text-ink mb-4">{title}</h3>
                    <p className="font-archivo text-ink leading-relaxed">{body}</p>
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* Recommendation algorithm */}
          <section className="border-t border-ink pt-12 mb-16">
            <h2 className="font-label text-muted mb-8">How recommendations are made</h2>

            <div className="space-y-10">
              <div>
                <h3 className="font-display text-2xl text-ink mb-3">The dataset</h3>
                <p className="font-archivo text-ink leading-relaxed">
                  Recommendations are trained on the{' '}
                  <a
                    href="https://grouplens.org/datasets/movielens/1m/"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline underline-offset-2 hover:text-bougainvillea"
                  >
                    MovieLens 1M dataset
                  </a>
                  {' '}from GroupLens Research, University of Minnesota. It contains
                  1,000,209 anonymous ratings of 3,883 films made by 6,040 viewers.
                  Every rating is a 1–5 star score. This is one of the most widely
                  studied datasets in recommender system research.
                </p>
              </div>

              <div>
                <h3 className="font-display text-2xl text-ink mb-3">Genre overlap scoring</h3>
                <p className="font-archivo text-ink leading-relaxed">
                  The current engine scores each film using two signals. First, genre
                  overlap — how many of a film's genres match the ones you told us you
                  love. This accounts for 70% of the score. Second, log-popularity —
                  how many people in the dataset watched that film. A film rated by
                  5,000 people scores higher than one rated by 50, all else being
                  equal. This accounts for the remaining 30%. The two are combined into
                  a single score normalised to 0–100.
                </p>
              </div>

              <div>
                <h3 className="font-display text-2xl text-ink mb-3">What it does not do (yet)</h3>
                <p className="font-archivo text-ink leading-relaxed">
                  The current model does not use collaborative filtering — it does not
                  look at which other users have similar taste to yours and borrow their
                  ratings. That is the next step. For now, your genre preferences and
                  viewing history are the main inputs. Films you have rated or
                  watchlisted are excluded from future recommendations so the same pick
                  never appears twice.
                </p>
              </div>

              <div>
                <h3 className="font-display text-2xl text-ink mb-3">Why every pick has a reason</h3>
                <p className="font-archivo text-ink leading-relaxed">
                  Algorithmic recommendations feel like a black box. We disagree with
                  that. Every pick on your dashboard comes with a one-line explanation
                  — which of your preferred genres matched, or why it ranked highly
                  among viewers with similar taste. The goal is that you should always
                  be able to tell at a glance whether a pick makes sense for you, and
                  skip it quickly if it doesn't.
                </p>
              </div>
            </div>
          </section>

          {/* CTA */}
          <section className="border-t border-ink pt-12">
            {user ? (
              <div className="flex gap-4">
                <Link
                  to="/dashboard"
                  className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:opacity-90 min-h-[44px] flex items-center"
                >
                  Open my programme
                </Link>
              </div>
            ) : (
              <div className="flex flex-wrap gap-4">
                <Link
                  to="/signup"
                  className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:opacity-90 min-h-[44px] flex items-center"
                >
                  Create account
                </Link>
                <Link
                  to="/login"
                  className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:bg-ink hover:text-cream transition-colors min-h-[44px] flex items-center"
                >
                  Sign in
                </Link>
              </div>
            )}
          </section>

        </div>
      </main>
    </div>
  )
}
