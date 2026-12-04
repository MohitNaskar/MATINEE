import { forwardRef, type InputHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { cn } from '@/lib/utils'

interface FormFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  hint?: string
  error?: string
  id: string
}

export const FormField = forwardRef<HTMLInputElement, FormFieldProps>(
  function FormField({ label, hint, error, id, className, ...props }, ref) {
    return (
      <div className="flex flex-col gap-1">
        {label && (
          <label htmlFor={id} className="font-label text-bougainvillea">
            {label}
          </label>
        )}
        <input
          ref={ref}
          id={id}
          className={cn(
            'bg-transparent border-b border-ink text-ink font-archivo text-base py-2 outline-none focus:border-bougainvillea transition-colors placeholder:text-muted',
            error && 'border-bougainvillea',
            className
          )}
          {...props}
        />
        {hint && !error && <span className="text-muted text-xs font-archivo">{hint}</span>}
        {error && <span className="text-bougainvillea text-xs font-archivo" role="alert">{error}</span>}
      </div>
    )
  }
)

interface TextAreaFieldProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  hint?: string
  error?: string
  id: string
}

export const TextAreaField = forwardRef<HTMLTextAreaElement, TextAreaFieldProps>(
  function TextAreaField({ label, hint, error, id, className, ...props }, ref) {
    return (
      <div className="flex flex-col gap-1">
        {label && (
          <label htmlFor={id} className="font-label text-bougainvillea">
            {label}
          </label>
        )}
        <textarea
          ref={ref}
          id={id}
          className={cn(
            'bg-transparent border-b border-ink text-ink font-archivo text-base py-2 outline-none focus:border-bougainvillea transition-colors placeholder:text-muted resize-none min-h-[80px]',
            error && 'border-bougainvillea',
            className
          )}
          {...props}
        />
        {hint && !error && <span className="text-muted text-xs font-archivo">{hint}</span>}
        {error && <span className="text-bougainvillea text-xs font-archivo" role="alert">{error}</span>}
      </div>
    )
  }
)
