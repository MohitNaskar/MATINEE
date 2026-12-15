import type { LegalDoc } from '@/lib/legalContent'

interface LegalPageProps {
  content: LegalDoc
}

export function LegalPage({ content }: LegalPageProps) {
  const hasPlaceholders = content.sections.some(s =>
    s.paragraphs.some(p => p.includes('['))
  )

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-6xl mx-auto">

          {/* Dev notice */}
          {hasPlaceholders && import.meta.env.DEV && (
            <div className="border-2 border-bougainvillea bg-blush/30 px-5 py-3 mb-8 flex items-start gap-3">
              <span className="font-label text-bougainvillea text-xs mt-0.5 flex-shrink-0">DEV</span>
              <p className="font-archivo text-sm text-ink">
                This page contains placeholder values (e.g. <code>[OPERATOR_NAME]</code>). Replace them in{' '}
                <code>src/lib/legalConfig.ts</code> before deploying.
              </p>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-[200px_1fr] gap-10 items-start">

            {/* Sidebar nav — sticky on desktop */}
            <aside className="md:sticky md:top-6">
              {/* Mobile: collapsible */}
              <details className="md:hidden border border-ink mb-6">
                <summary className="font-label text-muted px-4 py-3 cursor-pointer list-none flex justify-between items-center">
                  On this page
                  <span className="font-label text-xs">▾</span>
                </summary>
                <nav className="px-4 pb-3">
                  <ul className="space-y-0.5">
                    {content.sections.map(s => {
                      const titlePart = s.heading.includes(' · ') ? s.heading.split(' · ').slice(1).join(' · ') : s.heading
                      return (
                        <li key={s.id}>
                          <a
                            href={`#${s.id}`}
                            className="font-archivo text-sm text-muted hover:text-ink underline-offset-2 hover:underline flex items-baseline gap-2 py-1"
                          >
                            {titlePart}
                          </a>
                        </li>
                      )
                    })}
                  </ul>
                </nav>
              </details>

              {/* Desktop: always visible */}
              <nav className="hidden md:block" aria-label="On this page">
                <p className="font-label text-muted mb-3">On this page</p>
                <ul className="space-y-0.5">
                  {content.sections.map(s => {
                    const titlePart = s.heading.includes(' · ') ? s.heading.split(' · ').slice(1).join(' · ') : s.heading
                    return (
                      <li key={s.id}>
                        <a
                          href={`#${s.id}`}
                          className="font-archivo text-sm text-muted hover:text-ink underline-offset-2 hover:underline flex items-baseline gap-2 py-1"
                        >
                          {titlePart}
                        </a>
                      </li>
                    )
                  })}
                </ul>
              </nav>
            </aside>

            {/* Main content */}
            <article className="max-w-[70ch]">
              <header className="mb-10">
                <h1 className="font-display text-5xl md:text-6xl text-ink leading-none mb-3">
                  {content.title.toUpperCase()}
                </h1>
                <p className="font-label text-muted">Last updated {content.updatedDate}</p>
              </header>

              <div className="space-y-10">
                {content.sections.map((section, i) => (
                  <section key={section.id} id={section.id}>
                    <h2 className="font-label text-sm mb-4">
                      <span className="text-bougainvillea">{section.heading.split(' · ')[0]}</span>
                      {section.heading.includes(' · ') && (
                        <span className="text-ink"> · {section.heading.split(' · ').slice(1).join(' · ')}</span>
                      )}
                    </h2>
                    <div className="space-y-4">
                      {section.paragraphs.filter(Boolean).map((para, j) => (
                        <p key={j} className="font-archivo text-ink leading-relaxed">
                          {para}
                        </p>
                      ))}
                    </div>
                    {i < content.sections.length - 1 && (
                      <div className="border-t border-ink mt-8" />
                    )}
                  </section>
                ))}
              </div>
            </article>
          </div>
        </div>
      </main>
    </div>
  )
}
