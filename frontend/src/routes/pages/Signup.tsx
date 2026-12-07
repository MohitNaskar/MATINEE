import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useNavigate, Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import { NavBar } from '@/components/NavBar'
import { FormField } from '@/components/FormField'
import { TicketStub } from '@/components/TicketStub'
import { LeaveDialog } from '@/components/LeaveDialog'
import { useUnsavedChangesGuard } from '@/lib/useUnsavedChangesGuard'

const schema = z.object({
  display_name: z.string().min(1, 'Required').max(50, 'Max 50 characters'),
  username: z
    .string()
    .min(3, 'Min 3 characters')
    .max(30, 'Max 30 characters')
    .regex(/^[a-z0-9_]+$/, 'Lowercase letters, numbers and underscores only'),
  email: z.string().email('Invalid email'),
  password: z
    .string()
    .min(8, 'Use at least 8 characters')
    .max(128, 'Use at most 128 characters')
    .regex(/[A-Z]/, 'Add at least one capital letter')
    .regex(/\d/, 'Add at least one digit')
    .regex(/[^A-Za-z0-9\s]/, 'Add at least one symbol (e.g. ! @ # $)'),
  confirm_password: z.string(),
  consent: z.boolean().refine(v => v, 'You must agree to continue'),
}).refine(d => d.password === d.confirm_password, { message: 'Passwords do not match', path: ['confirm_password'] })

type FormData = z.infer<typeof schema>

export default function Signup() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { register, handleSubmit, watch, reset, formState: { errors } } = useForm<FormData>({ resolver: zodResolver(schema) })

  const values = watch()
  const isDirty = !!(values.display_name || values.username || values.email || values.password || values.confirm_password)

  const blocker = useUnsavedChangesGuard(isDirty)

  const mutation = useMutation({
    mutationFn: (d: FormData) => api.signup({ display_name: d.display_name, username: d.username, email: d.email, password: d.password }),
    onSuccess: (user) => {
      reset() // clears all fields including passwords BEFORE navigate
      qc.setQueryData(['me'], user)
      navigate('/onboarding')
    },
  })

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="auth" stepLabel="STEP 1 OF 3" />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-6xl mx-auto grid md:grid-cols-2 gap-16 items-start">
          {/* Left */}
          <div>
            <p className="font-label text-bougainvillea mb-6">New Members</p>
            <h1 className="font-display text-6xl md:text-7xl text-ink leading-none mb-8">
              CREATE<br />YOUR<br />ACCOUNT.
            </h1>

            <TicketStub
              topLeft="What happens next"
              mainContent={
                <div className="space-y-3">
                  {['Create your account (this page)', 'Tell us your age, genres and taste', 'Sign in and open your programme'].map((step, i) => (
                    <div key={i} className="flex items-start gap-4 border-b border-ink pb-3 last:border-0 last:pb-0">
                      <span className="font-label text-muted w-6 flex-shrink-0">0{i + 1}</span>
                      <span className="font-archivo text-sm text-ink">{step}</span>
                    </div>
                  ))}
                </div>
              }
              bottomContent="We never sell your data"
              className="max-w-sm"
            />
          </div>

          {/* Right */}
          <div>
            <h2 className="font-display text-3xl text-ink mb-8">YOUR DETAILS</h2>

            <form onSubmit={handleSubmit(d => mutation.mutate(d))} noValidate className="space-y-6">
              <div className="grid grid-cols-2 gap-6">
                <FormField
                  label="Display Name"
                  id="display_name"
                  hint="Shown on your dashboard"
                  error={errors.display_name?.message}
                  placeholder="Asha"
                  {...register('display_name')}
                />
                <FormField
                  label="Username"
                  id="username"
                  hint="Letters, numbers, underscore"
                  error={errors.username?.message}
                  placeholder="asha_k"
                  {...register('username')}
                />
              </div>

              <FormField
                label="Email"
                id="email"
                type="email"
                hint="Used to sign in and reset your password"
                error={errors.email?.message}
                placeholder="you@example.com"
                {...register('email')}
              />

              <div className="grid grid-cols-2 gap-6">
                <FormField
                  label="Password"
                  id="password"
                  type="password"
                  hint="8+ characters with a capital letter, digit and symbol (e.g. ! @ # $)."
                  error={errors.password?.message}
                  placeholder="At least 8 characters"
                  {...register('password')}
                />
                <FormField
                  label="Confirm Password"
                  id="confirm_password"
                  type="password"
                  error={errors.confirm_password?.message}
                  placeholder="Repeat password"
                  {...register('confirm_password')}
                />
              </div>

              <div className="flex items-start gap-3">
                <input
                  type="checkbox"
                  id="consent"
                  className="mt-1 w-4 h-4 accent-bougainvillea flex-shrink-0"
                  {...register('consent')}
                />
                <div>
                  <label htmlFor="consent" className="font-archivo text-sm text-ink leading-snug cursor-pointer">
                    I agree to the Terms of Use and Privacy Policy, and that my ratings are used to improve my recommendations.
                  </label>
                  {errors.consent && <p className="text-bougainvillea text-xs mt-1">{errors.consent.message}</p>}
                </div>
              </div>

              {mutation.isError && (
                <p className="text-bougainvillea text-sm font-archivo" role="alert">
                  {mutation.error instanceof Error ? mutation.error.message : 'Something went wrong.'}
                </p>
              )}

              <span className="sr-only" aria-live="polite" aria-atomic="true">
                {mutation.isPending ? 'Creating your account…' : ''}
              </span>
              <button
                type="submit"
                disabled={mutation.isPending}
                aria-busy={mutation.isPending}
                className="w-full bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide py-4 hover:opacity-90 disabled:opacity-60 transition-opacity"
              >
                {mutation.isPending ? 'Creating…' : 'Create Account and Continue'}
              </button>

              <div className="border-t border-ink pt-4">
                <p className="font-archivo text-sm text-ink">
                  Already a member?{' '}
                  <Link to="/login" className="underline hover:text-bougainvillea">Sign in</Link>
                </p>
              </div>
            </form>
          </div>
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
