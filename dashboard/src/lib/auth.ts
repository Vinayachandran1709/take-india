// Credentials live in HttpOnly cookies. Only the CSRF nonce is kept in memory.
let csrf = ''
export const getCsrf = () => csrf
export function setCsrf(value: string) { csrf = value }
export function clearSessionState() {
  csrf = ''
  localStorage.removeItem('take_india_access_token')
}
