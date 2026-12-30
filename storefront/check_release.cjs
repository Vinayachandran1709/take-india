// Runs before bundler env loading. Public origins only; prints NAMES, never values.
function waitlistEndpoint(raw, bookingApi) {
  if (!raw?.trim()) return null;
  try {
    const url = new URL(raw.trim());
    const path = url.pathname.replace(/\/$/, '');
    const local = ['localhost', '127.0.0.1'].includes(url.hostname);
    if ((url.protocol !== 'https:' && !(url.protocol === 'http:' && local)) ||
        url.username || url.password || url.search || url.hash ||
        !['', '/api/v1'].includes(path) || url.origin === new URL(bookingApi).origin ||
        ['api.typein.co', 'typein-v1-api-staging.up.railway.app'].includes(url.hostname)) return null;
    return `${url.origin}/api/v1/waitlist`;
  } catch { return null; }
}
function problems(surface, environment) {
  if (!['dashboard', 'storefront'].includes(surface)) return ['BUILD_SURFACE'];
  const name = surface === 'dashboard' ? 'VITE_API_URL' : 'NEXT_PUBLIC_API_URL';
  const expected = environment.VERCEL_ENV === 'preview' ?
    'https://typein-v1-api-staging.up.railway.app/api/v1' : 'https://api.typein.co/api/v1';
  const failed = environment[name] === expected ? [] : [name];
  if (surface === 'storefront' && !environment.NEXT_PUBLIC_TURNSTILE_SITE_KEY) failed.push('NEXT_PUBLIC_TURNSTILE_SITE_KEY');
  if (surface === 'storefront' && !waitlistEndpoint(environment.NEXT_PUBLIC_WAITLIST_API_URL,
    environment.NEXT_PUBLIC_API_URL)) failed.push('NEXT_PUBLIC_WAITLIST_API_URL');
  for (const key of Object.keys(environment)) {
    if (/^(?:(?:NEXT_PUBLIC|VITE)_)?(?:DATABASE_URL|DIRECT_DATABASE_URL|JWT_SECRET_KEY|WHATSAPP_API_TOKEN|WHATSAPP_APP_SECRET|META_APP_SECRET|RESEND_API_KEY|RAZORPAY_KEY_SECRET|RAZORPAY_WEBHOOK_SECRET|TURNSTILE_SECRET_KEY|MEDIA_S3_ACCESS_KEY_ID|MEDIA_S3_SECRET_ACCESS_KEY|AFFILIATE_API_KEY)$/.test(key)) failed.push(key);
  }
  return [...new Set(failed)].sort();
}
if (require.main === module) {
  const failed = problems(process.argv[2], process.env);
  if (failed.length) { failed.forEach(name => console.error(`FRONTEND_BUILD_REVIEW_REQUIRED=${name}`)); process.exitCode = 1; }
  else console.log('FRONTEND_RELEASE_CONFIGURATION=PASS');
}
module.exports = { problems, waitlistEndpoint };
