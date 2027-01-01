/** Meta's own window for owners who already use the WhatsApp Business app. */

export type Signup = { app_id: string; config_id: string; version: string }
export type SignupResult = { code: string; account_id: string; phone_number_id?: string }
/** Meta shows its reason in its own window. It tells us the reason only sometimes. */
export type Refusal = 'TOO_NEW' | 'AT_NUMBER' | 'CLOSED'

type LoginAnswer = { authResponse?: { code?: string } | null }
type FacebookSdk = {
  init: (options: Record<string, unknown>) => void
  login: (done: (answer: LoginAnswer) => void, options: Record<string, unknown>) => void
}
declare global { interface Window { FB?: FacebookSdk } }

const ADDRESS = 'https://connect.facebook.net/en_US/sdk.js'
/** "Not eligible yet": the number needs more use in the WhatsApp Business app. */
const TOO_NEW = new Set([3441045, 3441077])
const NUMBER_STEPS = /^(WHATSAPP_BUSINESS_APP_ONBOARDING|PHONE_NUMBER)_/
let loading: Promise<void> | null = null

/** Loaded only on the page with the button, because a phone opens the window only right after a tap. */
export function loadFacebook(signup: Signup) {
  loading ??= new Promise<void>((done, failed) => {
    const script = document.createElement('script')
    script.src = ADDRESS
    script.async = true
    script.crossOrigin = 'anonymous'
    script.onload = () => done()
    script.onerror = () => { loading = null; script.remove(); failed(new Error('Facebook did not load')) }
    document.head.append(script)
  })
  return loading.then(() => window.FB?.init({ appId: signup.app_id, version: signup.version, xfbml: false, cookie: false }))
}

const text = (value: unknown) => typeof value === 'string' && value ? value : undefined
const first = (value: unknown) => text(Array.isArray(value) ? value[0] : value)

/** The account and the number from Meta's message, or null when it is another message. */
export function readSignupMessage(origin: string, data: unknown) {
  let host = ''
  try { host = new URL(origin).hostname } catch { return null }
  if (host !== 'facebook.com' && !host.endsWith('.facebook.com')) return null
  let message: { type?: string; event?: string; data?: Record<string, unknown> }
  try { message = typeof data === 'string' ? JSON.parse(data) : data as typeof message } catch { return null }
  if (message?.type !== 'WA_EMBEDDED_SIGNUP') return null
  const details = message.data ?? {}
  const account = first(details.waba_id) ?? first(details.waba_ids) ?? first(details.messaging_account_ids)
  const refusal: Refusal | undefined = message.event === 'ERROR' && TOO_NEW.has(Number(details.error_code)) ? 'TOO_NEW'
    : message.event === 'CANCEL' && NUMBER_STEPS.test(String(details.current_step)) ? 'AT_NUMBER' : undefined
  return {
    finished: Boolean(message.event?.startsWith('FINISH')), refusal, account_id: account,
    phone_number_id: first(details.phone_number_id),
  }
}

/**
 * Opens the window. Resolves with a refusal when the owner closed it.
 * Without `version` in extras Meta uses Embedded Signup v4, where featureType is the supported way.
 */
export function signUp(signup: Signup) {
  return new Promise<SignupResult | Refusal>((done, failed) => {
    let code: string | undefined
    let account: string | undefined
    let phone: string | undefined
    let refusal: Refusal | undefined
    let closed = false
    let timer = 0
    const end = (result: SignupResult | Refusal, error?: Error) => {
      window.clearTimeout(timer)
      window.removeEventListener('message', listen)
      if (error) failed(error)
      else done(result)
    }
    const check = () => { if (code && account) end({ code, account_id: account, phone_number_id: phone }) }
    const listen = (event: MessageEvent) => {
      const message = readSignupMessage(event.origin, event.data)
      if (message?.refusal && refusal !== 'TOO_NEW') refusal = message.refusal
      if (closed && refusal) { end(refusal); return }
      if (!message?.finished) return
      account = message.account_id ?? account
      phone = message.phone_number_id ?? phone
      check()
    }
    if (!window.FB) { failed(new Error('Facebook did not load')); return }
    window.addEventListener('message', listen)
    window.FB.login(answer => {
      code = answer.authResponse?.code
      if (!code) {
        closed = true
        // The reason can come a moment after the window closed.
        if (refusal) end(refusal)
        else timer = window.setTimeout(() => end('CLOSED'), 500)
        return
      }
      check()
      // Both parts are needed, and the message can come a moment later.
      if (!account) timer = window.setTimeout(() => end('CLOSED', new Error('No account')), 5000)
    }, {
      config_id: signup.config_id, response_type: 'code', override_default_response_type: true,
      extras: { setup: {}, featureType: 'whatsapp_business_app_onboarding', sessionInfoVersion: '3' },
    })
  })
}
