import { useEffect, useState } from 'react'
import { onWakingUp } from '@/api/client'

export function WakingUpBanner() {
  const [active, setActive] = useState(false)
  const [dismissed, setDismissed] = useState(false)

  useEffect(() => onWakingUp(setActive), [])

  if (!active || dismissed) return null

  return (
    <div
      role="status"
      aria-live="polite"
      className="bg-ink text-cream font-label text-xs flex items-center justify-between gap-4 px-6 py-2"
    >
      <span>Server is waking up — first load may take 15–30 s on the free tier.</span>
      <button
        type="button"
        onClick={() => setDismissed(true)}
        aria-label="Dismiss"
        className="shrink-0 opacity-70 hover:opacity-100 transition-opacity"
      >
        ✕
      </button>
    </div>
  )
}
