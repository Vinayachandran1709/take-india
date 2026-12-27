import { X } from 'lucide-react'
import { useEffect, useId, useRef, type ReactNode } from 'react'

export function Sheet({ title, children, onClose }: {
  title: string
  children: ReactNode
  onClose: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    const opener = document.activeElement
    dialog.showModal()
    return () => {
      dialog.close()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [])

  return <dialog ref={ref} className="owner-sheet" aria-labelledby={titleId} onCancel={event => {
    event.preventDefault()
    onClose()
  }}>
    <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-[#dce4df] bg-white px-4 py-2">
      <h2 id={titleId} className="text-xl font-bold">{title}</h2>
      <button type="button" className="icon-button min-h-11 min-w-11" aria-label="Close" onClick={onClose}><X size={20}/></button>
    </header>
    <div className="sheet-content">{children}</div>
  </dialog>
}

