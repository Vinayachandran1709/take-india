import { createContext, useContext } from 'react'

import type { Merchant } from './types'

export type Session = { status: 'loading' | 'anonymous' | 'authenticated' | 'unavailable'; merchant: Merchant | null }
export type SessionValue = Session & { accept: (merchant: Merchant, csrf?: string) => void; reload: () => Promise<void>; logout: () => Promise<void> }
export const SessionContext = createContext<SessionValue | null>(null)
export function useSession() {
  const context = useContext(SessionContext)
  if (!context) throw new Error('SessionProvider is required')
  return context
}
