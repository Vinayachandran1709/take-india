import { createContext, useContext } from 'react'

export type QuickAddSeed = {
  client?: { id: string; name: string; lastFour: string; messagesOkay: boolean }
  person?: { id: string; name: string }
  people?: { id: string; name: string }[]
  serviceId?: string
  day?: string
  staffId?: string | null
  batchId?: string
  batchStart?: string
}

export const QuickAddContext = createContext<((seed?: QuickAddSeed) => void) | null>(null)

export function useQuickAdd() {
  return useContext(QuickAddContext)
}
