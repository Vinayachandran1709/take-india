import { useContext } from 'react'
import { useLocation } from 'react-router-dom'

import { helpLink, pageName } from '../lib/help'
import { SessionContext } from '../lib/session'

/** Opens a WhatsApp chat with typein. Works also when nobody is signed in. */
export function HelpButton({ page, className = 'help-button' }: { page?: string; className?: string }) {
  const { pathname } = useLocation()
  const business = useContext(SessionContext)?.merchant?.business_name
  return <a className={className} href={helpLink(page ?? pageName(pathname), business)} target="_blank" rel="noreferrer"
    aria-label="Help, opens WhatsApp">
    <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true">
      <path d="M12.04 2a9.86 9.86 0 0 0-8.46 14.92L2.05 22l5.21-1.5A9.9 9.9 0 1 0 12.04 2Zm0 1.8a8.1 8.1 0 1 1-4.3 14.97l-.33-.2-2.8.81.83-2.72-.22-.35A8.1 8.1 0 0 1 12.04 3.8Zm-3.2 3.96c-.18 0-.46.07-.7.34-.25.27-.93.9-.93 2.2 0 1.3.95 2.56 1.08 2.74.13.17 1.84 2.94 4.54 4 2.25.89 2.7.71 3.2.67.48-.05 1.56-.64 1.78-1.26.22-.62.22-1.15.15-1.26-.06-.11-.24-.18-.5-.31-.27-.13-1.57-.78-1.82-.87-.24-.09-.42-.13-.6.14-.17.26-.68.86-.84 1.03-.15.18-.3.2-.57.07-.27-.14-1.12-.42-2.14-1.32-.79-.7-1.32-1.57-1.48-1.84-.15-.26-.01-.4.12-.54.12-.12.27-.31.4-.46.13-.16.18-.27.27-.45.08-.17.04-.33-.03-.46-.07-.13-.58-1.44-.82-1.97-.2-.46-.43-.45-.6-.45Z"/>
    </svg>Help</a>
}
