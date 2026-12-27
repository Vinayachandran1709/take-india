import { createContext, useContext } from 'react'

export const QuickAddContext = createContext<(() => void) | null>(null)

export function useQuickAdd() {
  return useContext(QuickAddContext)
}

