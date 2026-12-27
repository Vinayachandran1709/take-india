import { useSession } from '../lib/session'
import { SharePage } from './SharePage'

export function ShareRoute() {
  const { merchant } = useSession()
  return merchant ? <SharePage key={merchant.slug} full/> : null
}
