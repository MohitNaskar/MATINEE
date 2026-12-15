import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useMutation, useQuery } from '@tanstack/react-query'
import emailjs from '@emailjs/browser'
import { NavBar } from '@/components/NavBar'
import { FormField, TextAreaField } from '@/components/FormField'
import { LeaveDialog } from '@/components/LeaveDialog'
import { useUnsavedChangesGuard } from '@/lib/useUnsavedChangesGuard'
import { api } from '@/api/client'

const TOPICS = ['General enquiry', 'Technical issue', 'Account question', 'Privacy request', 'Other']

const schema = z.object({
  name: z.string().min(1, 'Please enter your name'),
  email: z.string().email('Please enter a valid email address'),
  topic: z.string().min(1, 'Please select a topic'),
  message: z.string().min(10, 'Please write at least 10 characters'),
  _hp: z.string().max(0, ''),
})

type Fields = z.infer<typeof schema>

export default function ContactPage() {
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<Fields>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: user?.display_name ?? '',
      email: user?.email ?? '',
      topic: '',
      message: '',
      _hp: '',
    },
  })

  const blocker = useUnsavedChangesGuard(isDirty)

  const mutation = useMutation({
    mutationFn: (data: Fields) =>
      emailjs.send(
        import.meta.env.VITE_EMAILJS_SERVICE_ID,
        import.meta.env.VITE_EMAILJS_TEMPLATE_ID,
        {
          from_name: data.name,
          from_email: data.email,
          topic: data.topic,
          message: data.message,
        },
        { publicKey: import.meta.env.VITE_EMAILJS_PUBLIC_KEY },
      ),
    onSuccess: () => reset(),
  })

  function onSubmit(data: Fields) {
    mutation.mutate(data)
  }

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant={user ? 'app' : 'landing'} user={user ?? undefined} />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-2xl mx-auto">
          <header className="mb-10">
            <h1 className="font-display text-5xl md:text-6xl text-ink leading-none mb-3">
              CONTACT.
            </h1>
            <p className="font-archivo text-ink">We read every message and reply within two working days.</p>
          </header>

          {mutation.isSuccess ? (
            <div className="border-2 border-ink px-8 py-10 text-center">
              <p className="font-display text-3xl text-ink mb-3">MESSAGE SENT.</p>
              <p className="font-archivo text-muted mb-6">
                Thanks for getting in touch. We'll reply to you at the email address you provided.
              </p>
              <button
                type="button"
                onClick={() => mutation.reset()}
                className="font-label text-sm text-muted underline-offset-2 hover:underline"
              >
                Send another message
              </button>
            </div>
          ) : (
            <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-6">
              {/* Honeypot — hidden from real users */}
              <div aria-hidden="true" style={{ position: 'absolute', left: '-9999px', top: '-9999px' }}>
                <label htmlFor="_hp">Leave this field empty</label>
                <input id="_hp" tabIndex={-1} autoComplete="off" {...register('_hp')} />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
                <FormField
                  id="contact-name"
                  label="Your name"
                  type="text"
                  autoComplete="name"
                  error={errors.name?.message}
                  {...register('name')}
                />
                <FormField
                  id="contact-email"
                  label="Email address"
                  type="email"
                  autoComplete="email"
                  error={errors.email?.message}
                  {...register('email')}
                />
              </div>

              {/* Topic select — FormField only handles inputs, so inline */}
              <div className="flex flex-col gap-1">
                <label htmlFor="contact-topic" className="font-label text-bougainvillea">Topic</label>
                <select
                  id="contact-topic"
                  className={`w-full bg-transparent border-b text-ink font-archivo text-base py-2 outline-none focus:border-bougainvillea transition-colors appearance-none cursor-pointer ${
                    errors.topic ? 'border-bougainvillea' : 'border-ink'
                  }`}
                  {...register('topic')}
                >
                  <option value="">Select a topic…</option>
                  {TOPICS.map(t => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>
                {errors.topic && (
                  <span className="text-bougainvillea text-xs font-archivo" role="alert">
                    {errors.topic.message}
                  </span>
                )}
              </div>

              <TextAreaField
                id="contact-message"
                label="Message"
                rows={6}
                error={errors.message?.message}
                {...register('message')}
              />

              {mutation.isError && (
                <p className="font-label text-bougainvillea text-xs" role="alert">
                  Something went wrong. Please try again.
                </p>
              )}

              <span className="sr-only" aria-live="polite" aria-atomic="true">
                {mutation.isPending ? 'Sending your message…' : ''}
              </span>
              <button
                type="submit"
                disabled={mutation.isPending}
                aria-busy={mutation.isPending}
                className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:opacity-90 transition-opacity disabled:opacity-60 min-w-[160px]"
              >
                {mutation.isPending ? 'Sending…' : 'Send message'}
              </button>
            </form>
          )}
        </div>
      </main>

      <LeaveDialog
        open={blocker.state === 'blocked'}
        onKeep={() => blocker.reset?.()}
        onLeave={() => blocker.proceed?.()}
      />
    </div>
  )
}
