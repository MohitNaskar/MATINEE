import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import { NavBar } from '@/components/NavBar'
import { FormField } from '@/components/FormField'
import { TicketStub } from '@/components/TicketStub'

const schema = z.object({
  email: z.string().email('Invalid email'),
  password: z.string().min(1, 'Required'),
  keep_signed_in: z.boolean().optional(),
})

type FormData = z.infer<typeof schema>

export default function Login() {
  const navigate = useNavigate()
  const location = useLocation()
  const qc = useQueryClient()
  const fromSignup = (location.state as { fromSignup?: boolean } | null)?.fromSignup === true
  const from = (location.state as { from?: { pathname: string } } | null)?.from?.pathname ?? '/dashboard'

  const { register, handleSubmit, formState: { errors } } = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: { keep_signed_in: true },
  })

  const mutation = useMutation({
    mutationFn: (d: FormData) => api.login({ email: d.email, password: d.password, keep_signed_in: d.keep_signed_in }),
    onSuccess: (user) => {
      qc.setQueryData(['me'], user)
      navigate(user?.profile_complete ? from : '/onboarding')
    },
  })

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="auth" backTo="/" />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-6xl mx-auto grid md:grid-cols-2 gap-16 items-start">
          {/* Left */}
          <div>
            <p className="font-label text-bougainvillea mb-6">Members' Entrance</p>
            <h1 className="font-display text-5xl sm:text-6xl md:text-8xl text-ink leading-none mb-10">
              WELCOME<br />BACK.
            </h1>

            <TicketStub
              topLeft="Admit One"
              topRight="Members Only"
              mainContent={
                <p className="font-archivo text-sm text-ink leading-relaxed">
                  Your programme is ready, and it learns a little more every time you open a film.
                </p>
              }
              bottomContent="Sign in to continue"
              className="max-w-sm"
            />
          </div>

          {/* Right */}
          <div className="space-y-6">
            {fromSignup && (
              <div className="border border-ink bg-ticket px-4 py-3">
                <p className="font-label text-ink text-xs">Account created. Sign in to continue.</p>
              </div>
            )}

            <h2 className="font-display text-3xl text-ink">SIGN IN</h2>

            <form onSubmit={handleSubmit(d => mutation.mutate(d))} noValidate className="space-y-6">
              <FormField
                label="Email"
                id="email"
                type="email"
                error={errors.email?.message}
                placeholder="you@example.com"
                {...register('email')}
              />
              <FormField
                label="Password"
                id="password"
                type="password"
                error={errors.password?.message}
                placeholder="Your password"
                {...register('password')}
              />

              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    id="keep_signed_in"
                    className="w-4 h-4 accent-bougainvillea"
                    {...register('keep_signed_in')}
                  />
                  <label htmlFor="keep_signed_in" className="font-archivo text-sm text-ink cursor-pointer">
                    Keep me signed in
                  </label>
                </div>
                <a href="#" className="font-archivo text-sm text-ink underline hover:text-bougainvillea">
                  Forgot password?
                </a>
              </div>

              {mutation.isError && (
                <div role="alert" className="space-y-2">
                  <p className="text-bougainvillea text-sm font-archivo">
                    Invalid email or password.
                  </p>
                  <p className="text-sm font-archivo text-ink">
                    Don't have an account?{' '}
                    <Link to="/signup" className="underline hover:text-bougainvillea">
                      Create one
                    </Link>
                  </p>
                </div>
              )}

              <span className="sr-only" aria-live="polite" aria-atomic="true">
                {mutation.isPending ? 'Signing in…' : ''}
              </span>
              <button
                type="submit"
                disabled={mutation.isPending}
                aria-busy={mutation.isPending}
                className="w-full bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide py-4 hover:opacity-90 disabled:opacity-60 transition-opacity"
              >
                {mutation.isPending ? 'Signing in…' : 'Sign In'}
              </button>

              <div className="border-t border-ink pt-4">
                <p className="font-archivo text-sm text-ink">
                  New here?{' '}
                  <Link to="/signup" className="underline hover:text-bougainvillea">Create an account</Link>
                </p>
              </div>
            </form>
          </div>
        </div>
      </main>
    </div>
  )
}
