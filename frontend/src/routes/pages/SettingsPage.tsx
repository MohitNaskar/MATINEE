import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import * as Tabs from '@radix-ui/react-tabs'
import * as Dialog from '@radix-ui/react-dialog'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { NavBar } from '@/components/NavBar'
import { FormField } from '@/components/FormField'
import { useToast } from '@/components/Toast'
import { api } from '@/api/client'

// ── Profile tab ──────────────────────────────────────────────────────────────

const profileSchema = z.object({
  display_name: z.string().min(1, 'Display name is required'),
  username: z
    .string()
    .min(2, 'At least 2 characters')
    .regex(/^[a-z0-9_]+$/, 'Lowercase letters, numbers and underscores only'),
})
type ProfileFields = z.infer<typeof profileSchema>

function ProfileTab() {
  const qc = useQueryClient()
  const { showToast } = useToast()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  const { register, handleSubmit, formState: { errors, isDirty } } = useForm<ProfileFields>({
    resolver: zodResolver(profileSchema),
    values: { display_name: user?.display_name ?? '', username: user?.username ?? '' },
  })

  const mutation = useMutation({
    mutationFn: api.patchMe,
    onSuccess: data => {
      qc.setQueryData(['me'], data)
      showToast({ title: 'Saved', description: 'Your profile has been updated.' })
    },
    onError: () => showToast({ title: 'Could not save', variant: 'error' }),
  })

  return (
    <form onSubmit={handleSubmit(d => mutation.mutate(d))} className="space-y-6 max-w-md">
      <FormField
        id="settings-display-name"
        label="Display name"
        type="text"
        autoComplete="name"
        error={errors.display_name?.message}
        {...register('display_name')}
      />
      <FormField
        id="settings-username"
        label="Username"
        type="text"
        autoComplete="username"
        error={errors.username?.message}
        {...register('username')}
      />
      <button
        type="submit"
        disabled={!isDirty || mutation.isPending}
        className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-8 py-3 hover:opacity-90 transition-opacity disabled:opacity-50"
      >
        {mutation.isPending ? 'Saving…' : 'Save changes'}
      </button>
    </form>
  )
}

// ── Account tab ───────────────────────────────────────────────────────────────

const emailSchema = z.object({
  email: z.string().email('Enter a valid email address'),
  current_password: z.string().min(1, 'Enter your current password'),
})
type EmailFields = z.infer<typeof emailSchema>

const passwordSchema = z.object({
  current_password: z.string().min(1, 'Enter your current password'),
  new_password: z
    .string()
    .min(8, 'Use at least 8 characters')
    .max(128, 'Use at most 128 characters')
    .regex(/[A-Z]/, 'Add at least one capital letter')
    .regex(/\d/, 'Add at least one digit')
    .regex(/[^A-Za-z0-9\s]/, 'Add at least one symbol (e.g. ! @ # $)'),
})
type PasswordFields = z.infer<typeof passwordSchema>

function AccountTab() {
  const qc = useQueryClient()
  const { showToast } = useToast()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  const emailForm = useForm<EmailFields>({
    resolver: zodResolver(emailSchema),
    defaultValues: { email: user?.email ?? '', current_password: '' },
  })

  const passwordForm = useForm<PasswordFields>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current_password: '', new_password: '' },
  })

  const emailMutation = useMutation({
    mutationFn: api.updateEmail,
    onSuccess: data => {
      qc.setQueryData(['me'], data)
      emailForm.setValue('current_password', '')
      showToast({ title: 'Email updated' })
    },
    onError: () => showToast({ title: 'Could not update email', variant: 'error' }),
  })

  const passwordMutation = useMutation({
    mutationFn: api.updatePassword,
    onSuccess: () => {
      passwordForm.reset()
      showToast({ title: 'Password updated' })
    },
    onError: () => showToast({ title: 'Could not update password', variant: 'error' }),
  })

  const exportMutation = useMutation({
    mutationFn: api.exportData,
    onSuccess: data => {
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'matinee-data.json'
      a.click()
      URL.revokeObjectURL(url)
      showToast({ title: 'Data exported' })
    },
    onError: () => showToast({ title: 'Export failed', variant: 'error' }),
  })

  return (
    <div className="space-y-10 max-w-md">
      {/* Email */}
      <section>
        <h3 className="font-label text-muted mb-4">Email address</h3>
        <form
          onSubmit={emailForm.handleSubmit(d => emailMutation.mutate(d))}
          className="space-y-4"
        >
          <FormField
            id="settings-email"
            label="New email address"
            type="email"
            autoComplete="email"
            error={emailForm.formState.errors.email?.message}
            {...emailForm.register('email')}
          />
          <FormField
            id="settings-email-password"
            label="Current password"
            type="password"
            autoComplete="current-password"
            error={emailForm.formState.errors.current_password?.message}
            {...emailForm.register('current_password')}
          />
          <button
            type="submit"
            disabled={emailMutation.isPending}
            className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-6 py-2.5 hover:opacity-90 transition-opacity disabled:opacity-50 text-sm"
          >
            {emailMutation.isPending ? 'Updating…' : 'Update email'}
          </button>
        </form>
      </section>

      <div className="border-t border-ink" />

      {/* Password */}
      <section>
        <h3 className="font-label text-muted mb-4">Password</h3>
        <form
          onSubmit={passwordForm.handleSubmit(d => passwordMutation.mutate(d))}
          className="space-y-4"
        >
          <FormField
            id="settings-current-password"
            label="Current password"
            type="password"
            autoComplete="current-password"
            error={passwordForm.formState.errors.current_password?.message}
            {...passwordForm.register('current_password')}
          />
          <FormField
            id="settings-new-password"
            label="New password"
            type="password"
            autoComplete="new-password"
            error={passwordForm.formState.errors.new_password?.message}
            {...passwordForm.register('new_password')}
          />
          <button
            type="submit"
            disabled={passwordMutation.isPending}
            className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-6 py-2.5 hover:opacity-90 transition-opacity disabled:opacity-50 text-sm"
          >
            {passwordMutation.isPending ? 'Updating…' : 'Update password'}
          </button>
        </form>
      </section>

      <div className="border-t border-ink" />

      {/* Export data */}
      <section>
        <h3 className="font-label text-muted mb-2">Your data</h3>
        <p className="font-archivo text-sm text-muted mb-4">
          Download a copy of everything we hold about you: your profile, ratings and interaction history.
        </p>
        <button
          type="button"
          onClick={() => exportMutation.mutate()}
          disabled={exportMutation.isPending}
          className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-6 py-2.5 hover:bg-ink hover:text-cream transition-colors disabled:opacity-50 text-sm"
        >
          {exportMutation.isPending ? 'Preparing…' : 'Download my data'}
        </button>
      </section>
    </div>
  )
}

// ── Danger zone tab ───────────────────────────────────────────────────────────

const deleteSchema = z.object({
  username: z.string().min(1, 'Enter your username'),
  password: z.string().min(1, 'Enter your password'),
})
type DeleteFields = z.infer<typeof deleteSchema>

function DangerTab() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const { showToast } = useToast()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })
  const [open, setOpen] = useState(false)

  const { register, handleSubmit, setError, reset, formState: { errors } } = useForm<DeleteFields>({
    resolver: zodResolver(deleteSchema),
  })

  const deleteMutation = useMutation({
    mutationFn: api.deleteAccount,
    onSuccess: async () => {
      qc.clear()
      await navigate('/')
    },
    onError: () => {
      setError('password', { message: 'Username or password is incorrect' })
      showToast({ title: 'Could not delete account', variant: 'error' })
    },
  })

  function onSubmit(data: DeleteFields) {
    if (data.username !== user?.username) {
      setError('username', { message: 'Username does not match your account' })
      return
    }
    deleteMutation.mutate(data)
  }

  return (
    <div className="max-w-md">
      <div className="border-2 border-bougainvillea p-6">
        <h3 className="font-label text-bougainvillea mb-2">Delete account</h3>
        <p className="font-archivo text-sm text-ink mb-4">
          Permanently delete your account and all associated data. This action cannot be undone.
        </p>
        <Dialog.Root open={open} onOpenChange={o => { setOpen(o); if (!o) reset() }}>
          <Dialog.Trigger asChild>
            <button
              type="button"
              className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-6 py-2.5 hover:opacity-90 transition-opacity text-sm"
            >
              Delete my account
            </button>
          </Dialog.Trigger>

          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 bg-ink/60 z-40" />
            <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 bg-cream border-2 border-ink p-8 w-full max-w-md z-50 focus:outline-none">
              <Dialog.Title className="font-display text-2xl text-ink mb-2">
                DELETE ACCOUNT
              </Dialog.Title>
              <Dialog.Description className="font-archivo text-sm text-muted mb-6">
                This will permanently remove your profile, ratings and all history. Enter your username and password to confirm.
              </Dialog.Description>

              <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
                <FormField
                  id="delete-username"
                  label="Your username"
                  type="text"
                  autoComplete="username"
                  placeholder={user?.username ?? ''}
                  error={errors.username?.message}
                  {...register('username')}
                />
                <FormField
                  id="delete-password"
                  label="Your password"
                  type="password"
                  autoComplete="current-password"
                  error={errors.password?.message}
                  {...register('password')}
                />

                <div className="flex gap-3 pt-2">
                  <button
                    type="submit"
                    disabled={deleteMutation.isPending}
                    className="bg-bougainvillea text-cream font-archivo font-semibold uppercase tracking-wide px-6 py-2.5 hover:opacity-90 transition-opacity disabled:opacity-50 text-sm"
                  >
                    {deleteMutation.isPending ? 'Deleting…' : 'Confirm delete'}
                  </button>
                  <Dialog.Close asChild>
                    <button
                      type="button"
                      className="border border-ink text-ink font-archivo font-semibold uppercase tracking-wide px-6 py-2.5 hover:bg-ink hover:text-cream transition-colors text-sm"
                    >
                      Cancel
                    </button>
                  </Dialog.Close>
                </div>
              </form>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>
    </div>
  )
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function SettingsPage() {
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant="app" user={user ?? undefined} />

      <main id="main-content" className="flex-1 px-6 md:px-12 py-12">
        <div className="max-w-4xl mx-auto">
          <header className="mb-10">
            <h1 className="font-display text-5xl md:text-6xl text-ink leading-none">
              SETTINGS.
            </h1>
          </header>

          <Tabs.Root defaultValue="profile">
            <Tabs.List
              className="flex border-b border-ink mb-8"
              aria-label="Settings sections"
            >
              {(['profile', 'account', 'danger'] as const).map(tab => (
                <Tabs.Trigger
                  key={tab}
                  value={tab}
                  className="font-label text-xs uppercase px-6 py-3 text-muted border-b-2 border-transparent -mb-px hover:text-ink transition-colors data-[state=active]:text-ink data-[state=active]:border-ink"
                >
                  {tab === 'profile' ? 'Profile' : tab === 'account' ? 'Account' : 'Danger zone'}
                </Tabs.Trigger>
              ))}
            </Tabs.List>

            <Tabs.Content value="profile">
              <ProfileTab />
            </Tabs.Content>
            <Tabs.Content value="account">
              <AccountTab />
            </Tabs.Content>
            <Tabs.Content value="danger">
              <DangerTab />
            </Tabs.Content>
          </Tabs.Root>
        </div>
      </main>
    </div>
  )
}
