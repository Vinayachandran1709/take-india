import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'

import { useSession } from '../lib/session'

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const location = useLocation()
  const session = useSession()
  if (session.status === 'loading') return <p role="status" className="p-8">Checking sign-in…</p>
  if (session.status === 'unavailable') return <div className="p-8"><p role="alert">Sign-in could not be checked.</p><button className="secondary mt-3" onClick={() => void session.reload()}>Try again</button></div>
  if (session.status === 'anonymous') return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (session.merchant?.onboarding_status !== 'complete' && location.pathname !== '/onboarding' && location.pathname !== '/dashboard/billing') return <Navigate to="/onboarding" replace />
  return children
}
