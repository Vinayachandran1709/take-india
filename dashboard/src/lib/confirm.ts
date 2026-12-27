import { createContext, useContext } from 'react'

type Choice = { confirmed: boolean; note?: string }
type Confirmation = (title: string, options?: { note?: string; accept?: string }) => Promise<Choice>
export const ConfirmContext = createContext<Confirmation | null>(null)

export function useConfirm() {
  const confirm = useContext(ConfirmContext)
  if (!confirm) throw Error('ConfirmProvider is required')
  return confirm
}

