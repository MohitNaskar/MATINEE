import { cn } from '@/lib/utils'

interface ScoreStampProps {
  score: number
  className?: string
  rotate?: boolean
}

export function ScoreStamp({ score, className, rotate = true }: ScoreStampProps) {
  return (
    <span
      className={cn(
        'inline-block border-2 border-bougainvillea text-bougainvillea font-mono font-medium text-xs uppercase tracking-widest px-2 py-1',
        rotate && '-rotate-3',
        className
      )}
    >
      {score} MATCH
    </span>
  )
}
