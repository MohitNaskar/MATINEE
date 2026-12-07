import { useCallback } from 'react'
import { useBlocker, useBeforeUnload } from 'react-router-dom'

export function useUnsavedChangesGuard(isDirty: boolean) {
  useBeforeUnload(
    useCallback(
      (e: BeforeUnloadEvent) => {
        if (isDirty) e.preventDefault()
      },
      [isDirty],
    ),
  )

  return useBlocker(isDirty)
}
