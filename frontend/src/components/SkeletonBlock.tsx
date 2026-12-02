interface SkeletonProps {
  className?: string
}

export function SkeletonBlock({ className = '' }: SkeletonProps) {
  return <div className={`bg-sand ${className}`} aria-hidden="true" />
}
