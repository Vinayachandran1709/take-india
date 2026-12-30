import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'

import { HelpButton } from './HelpButton'
import { useSession } from '../lib/session'

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const location = useLocation()
  const session = useSession()
  if (session.status === 'loading') return <div role="status" aria-label="Checking sign-in" className="mx-auto max-w-5xl space-y-6 p-8"><div className="h-10 w-40 animate-pulse rounded-xl bg-[#dce4df]" /><div className="h-48 animate-pulse rounded-2xl bg-[#eaf0ec]" /></div>
  if (session.status === 'unavailable') return <div className="p-8"><p role="alert">Sign-in could not be checked.</p><div className="mt-3 flex gap-3"><button className="secondary" onClick={() => void session.reload()}>Try again</button><HelpButton/></div></div>
  if (session.status === 'anonymous') return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  if (session.merchant?.onboarding_status !== 'complete' && location.pathname !== '/onboarding' && location.pathname !== '/dashboard/billing') return <Navigate to="/onboarding" replace />
  return children
}
