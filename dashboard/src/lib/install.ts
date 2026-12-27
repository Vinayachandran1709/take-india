import { useSyncExternalStore } from 'react'

interface InstallPrompt extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

let prompt: InstallPrompt | undefined
const standalone = window.matchMedia('(display-mode: standalone)')
let installed = standalone.matches || Boolean((navigator as Navigator & { standalone?: boolean }).standalone)
const listeners = new Set<() => void>()
let state = { installed, canPrompt: false }

function refresh() {
  state = { installed, canPrompt: Boolean(prompt) }
  listeners.forEach(change => change())
}

window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault()
  prompt = event as InstallPrompt
  refresh()
})
window.addEventListener('appinstalled', () => {
  installed = true
  prompt = undefined
  refresh()
})
standalone.addEventListener('change', event => {
  if (event.matches) {
    installed = true
    refresh()
  }
})

function subscribe(change: () => void) {
  listeners.add(change)
  return () => { listeners.delete(change) }
}
function snapshot() { return state }

export const useInstall = () => useSyncExternalStore(subscribe, snapshot)

export async function askToInstall() {
  const event = prompt
  if (!event) return
  prompt = undefined
  await event.prompt()
  const result = await event.userChoice
  if (result.outcome === 'accepted') installed = true
  refresh()
}

export function installHelp() {
  const agent = navigator.userAgent
  if (/Instagram|WhatsApp|FBAN|FBAV/i.test(agent)) return 'Open this page in Chrome or Safari first.'
  if (/iPhone|iPad|iPod/i.test(agent)) return 'Tap Share, then Add to Home Screen.'
  return 'Open your browser menu and choose Add to home screen.'
}

