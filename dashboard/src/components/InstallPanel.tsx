import { useState } from 'react'

import { askToInstall, installHelp, useInstall } from '../lib/install'
import { Sheet } from './Sheet'

export function InstallPanel({ onClose }: { onClose: () => void }) {
  const { installed, canPrompt } = useInstall()
  const [error, setError] = useState('')
  return <Sheet title="Add to home screen" onClose={onClose}>
    {installed ? <p>typein is on your home screen.</p> : canPrompt
      ? <button className="primary w-full" onClick={() => void askToInstall().catch(() => setError(installHelp()))}>
        Add to home screen
      </button>
      : <p>{installHelp()}</p>}
    {error && <p role="alert" className="mt-3">{error}</p>}
  </Sheet>
}

