import * as Dialog from '@radix-ui/react-dialog'

interface LeaveDialogProps {
  open: boolean
  onKeep: () => void
  onLeave: () => void
}

export function LeaveDialog({ open, onKeep, onLeave }: LeaveDialogProps) {
  return (
    <Dialog.Root open={open} onOpenChange={o => { if (!o) onKeep() }}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-ink/60 z-40" />
        <Dialog.Content
          role="alertdialog"
          className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 bg-cream border-2 border-ink p-8 w-full max-w-md z-50 focus:outline-none"
          onInteractOutside={e => e.preventDefault()}
          onEscapeKeyDown={e => { e.preventDefault(); onKeep() }}
        >
          <Dialog.Title className="font-display text-2xl text-ink mb-2">
            LEAVE THIS PAGE?
          </Dialog.Title>
          <Dialog.Description className="font-archivo text-sm text-muted mb-6">
            You have unsaved changes. If you leave now, they will be lost.
          </Dialog.Description>

          <div className="flex gap-3">
            <button
              type="button"
              autoFocus
              onClick={onKeep}
              className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-6 py-2.5 hover:opacity-90 transition-opacity text-sm"
            >
              Keep editing
            </button>
            <button
              type="button"
              onClick={onLeave}
              className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-6 py-2.5 hover:bg-ink hover:text-cream transition-colors text-sm"
            >
              Leave without saving
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
