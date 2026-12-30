import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, Outlet, RouterProvider } from 'react-router-dom'
import './index.css'
import App from './App.tsx'
import { SessionProvider } from './components/SessionProvider'
import { ErrorPage } from './pages/ErrorPage'

window.addEventListener('vite:preloadError', event => {
  const lastReload = Number(sessionStorage.getItem('typein.last-release-reload') ?? 0)
  if (!navigator.onLine || Date.now() - lastReload < 60_000) return
  event.preventDefault()
  sessionStorage.setItem('typein.last-release-reload', String(Date.now()))
  window.location.reload()
})
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    void navigator.serviceWorker.register('/sw.js').catch(() => undefined)
  }, { once: true })
}

const router = createBrowserRouter([{
  element: <SessionProvider><Outlet /></SessionProvider>,
  errorElement: <ErrorPage />,
  children: [{ path: '*', element: <App />, errorElement: <ErrorPage /> }],
}])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
