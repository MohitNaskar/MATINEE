import { cn } from '@/lib/utils'
import type { ReactNode } from 'react'

interface TicketStubProps {
  topLeft?: ReactNode
  topRight?: ReactNode
  mainContent: ReactNode
  bottomContent: ReactNode
  className?: string
}

export function TicketStub({ topLeft, topRight, mainContent, bottomContent, className }: TicketStubProps) {
  return (
    <div className={cn('border border-ink bg-ticket', className)}>
      {(topLeft || topRight) && (
        <div className="flex justify-between items-start p-4 pb-0">
          {topLeft && <span className="font-label text-muted">{topLeft}</span>}
          {topRight && <span className="font-label text-muted">{topRight}</span>}
        </div>
      )}
      <div className="p-4">{mainContent}</div>
      <div className="border-t border-dashed border-ink" />
      <div className="p-4 font-label text-muted">{bottomContent}</div>
    </div>
  )
}
