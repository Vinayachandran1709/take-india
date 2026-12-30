/** The partner link that brought someone to the sign-up page. The store site has the same rules. */
const ON = import.meta.env.VITE_AFFILIATE_TRACKING_ENABLED === 'true'
/** 'first' or 'last' creator. Keep it equal to storefront/src/lib/referral.ts; a test checks this. */
const REFERRAL_CREDIT: 'first' | 'last' = 'first'
const KEPT_SECONDS = 60 * 24 * 60 * 60

export type Referral = { code: string; seen: number }
let found: Referral | null | undefined

function fromCookie(now: number): Referral | null {
  try {
    const match = /(?:^|; )typein_ref=([A-Za-z0-9_-]{1,64})\.(\d{1,12})(?:;|$)/.exec(document.cookie)
    const seen = Number(match?.[2])
    return match && seen > now - KEPT_SECONDS ? { code: match[1], seen: Math.min(seen, now) } : null
  } catch { return null }
}

/** Call it only on the sign-up page. The code is also taken out of the address. */
export function referral(): Referral | null {
  if (!ON || found !== undefined) return found ?? null
  const now = Math.floor(Date.now() / 1000)
  const address = new URL(window.location.href)
  const given = address.searchParams.get('referralCode')
  const saved = fromCookie(now)
  const linked = given && /^[A-Za-z0-9_-]{1,64}$/.test(given) ? { code: given, seen: now } : null
  found = (REFERRAL_CREDIT === 'last' && linked?.code !== saved?.code ? linked ?? saved : saved ?? linked)
  if (given !== null) {
    address.searchParams.delete('referralCode')
    window.history.replaceState(window.history.state, '', address.pathname + address.search + address.hash)
  }
  if (found && found !== saved) {
    const shared = /(^|\.)typein\.co$/.test(address.hostname) ? '; Domain=typein.co' : ''
    const secure = address.protocol === 'https:' ? '; Secure' : ''
    try { document.cookie = `typein_ref=${found.code}.${found.seen}; Path=/; Max-Age=${KEPT_SECONDS}; SameSite=Lax${shared}${secure}` } catch { /* cookies are blocked */ }
  }
  return found
}
