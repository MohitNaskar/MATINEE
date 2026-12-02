import * as RadixToast from '@radix-ui/react-toast'
import { createContext, useCallback, useContext, useRef, useState } from 'react'

interface ToastMessage {
  id: string
  title: string
  description?: string
  variant?: 'default' | 'error'
}

interface ToastContextValue {
  showToast: (opts: Omit<ToastMessage, 'id'>) => void
}

const ToastContext = createContext<ToastContextValue>({ showToast: () => {} })

export function useToast() {
  return useContext(ToastContext)
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastMessage[]>([])
  const idRef = useRef(0)

  const showToast = useCallback((opts: Omit<ToastMessage, 'id'>) => {
    const id = String(++idRef.current)
    setToasts(prev => [...prev, { ...opts, id }])
  }, [])

  function dismiss(id: string) {
    setToasts(prev => prev.filter(t => t.id !== id))
  }

  return (
    <ToastContext.Provider value={{ showToast }}>
      <RadixToast.Provider swipeDirection="right" duration={5000}>
        {children}
        {toasts.map(toast => (
          <RadixToast.Root
            key={toast.id}
            open
            onOpenChange={open => { if (!open) dismiss(toast.id) }}
            className={`bg-cream border-2 border-ink px-5 py-4 flex items-start gap-4 shadow-none w-80 data-[state=open]:animate-none data-[state=closed]:opacity-0 transition-opacity ${
              toast.variant === 'error' ? 'border-bougainvillea' : ''
            }`}
          >
            <div className="flex-1 min-w-0">
              <RadixToast.Title
                className={`font-label text-xs uppercase tracking-widest ${toast.variant === 'error' ? 'text-bougainvillea' : 'text-ink'}`}
              >
                {toast.title}
              </RadixToast.Title>
              {toast.description && (
                <RadixToast.Description className="font-archivo text-sm text-muted mt-1">
                  {toast.description}
                </RadixToast.Description>
              )}
            </div>
            <RadixToast.Close
              aria-label="Dismiss"
              className="font-label text-xs text-muted hover:text-ink mt-0.5 flex-shrink-0"
            >
              ✕
            </RadixToast.Close>
          </RadixToast.Root>
        ))}
        <RadixToast.Viewport className="fixed bottom-6 right-6 flex flex-col gap-2 z-50 outline-none" />
      </RadixToast.Provider>
    </ToastContext.Provider>
  )
}
