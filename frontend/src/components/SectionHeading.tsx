import type { ReactNode } from 'react'

interface SectionHeadingProps {
  children: ReactNode
  right?: ReactNode
  className?: string
}

export function SectionHeading({ children, right, className = '' }: SectionHeadingProps) {
  return (
    <div className={`flex items-baseline justify-between ${className}`}>
      <h2 className="font-display text-2xl md:text-3xl text-ink">{children}</h2>
      {right && <span className="font-label text-muted">{right}</span>}
    </div>
  )
}
