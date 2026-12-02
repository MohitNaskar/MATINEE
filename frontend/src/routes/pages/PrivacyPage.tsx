import { useQuery } from '@tanstack/react-query'
import { NavBar } from '@/components/NavBar'
import { LegalPage } from '@/components/LegalPage'
import { privacyContent } from '@/lib/legalContent'
import { api } from '@/api/client'

export default function PrivacyPage() {
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: api.getMe })

  return (
    <div className="flex-1 bg-cream flex flex-col">
      <NavBar variant={user ? 'app' : 'landing'} user={user ?? undefined} />
      <LegalPage content={privacyContent} />
    </div>
  )
}
