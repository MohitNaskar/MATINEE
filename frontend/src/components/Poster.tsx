import { posterColor, posterTextColor } from '@/lib/utils'

interface PosterProps {
  id: string | number
  title: string
  year?: number
  posterUrl?: string
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

const SIZE_CLASSES = {
  sm: 'w-28 h-40',
  md: 'w-36 h-52',
  lg: 'w-56 h-80',
}

export function Poster({ id, title, year, posterUrl, size = 'md', className = '' }: PosterProps) {
  const bg = posterColor(id)
  const fg = posterTextColor(bg)

  return (
    <div
      className={`relative overflow-hidden border border-ink flex-shrink-0 ${SIZE_CLASSES[size]} ${className}`}
      style={{ backgroundColor: bg }}
    >
      {posterUrl ? (
        <img
          src={posterUrl}
          alt={title}
          className="absolute inset-0 w-full h-full object-cover"
          loading="lazy"
          decoding="async"
          width={size === 'lg' ? 224 : size === 'md' ? 144 : 112}
          height={size === 'lg' ? 320 : size === 'md' ? 208 : 160}
        />
      ) : null}
      {year && (
        <span
          className="absolute top-2 left-2 font-meta text-[10px]"
          style={{ color: fg }}
        >
          {year}
        </span>
      )}
      <span
        className="absolute bottom-0 left-0 right-0 p-2 font-display text-xs leading-tight"
        style={{ color: fg }}
      >
        {title}
      </span>
    </div>
  )
}
