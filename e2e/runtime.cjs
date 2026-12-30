const path = require('node:path');
const names = ['PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'COMSPEC', 'PATHEXT',
  'LOCALAPPDATA', 'APPDATA', 'USERPROFILE', 'PROGRAMFILES', 'SYSTEMDRIVE'];
const env = Object.fromEntries(names.filter(name => process.env[name]).map(name => [name, process.env[name]]));
env.NODE_OPTIONS = `--require="${path.join(__dirname, 'no-env.cjs').replaceAll('\\', '/')}"`;
env.NEXT_PUBLIC_API_URL = 'http://127.0.0.1:3999/api/v1';
env.NEXT_PUBLIC_WAITLIST_API_URL = 'http://127.0.0.1:3997/api/v1';
env.NEXT_PUBLIC_AFFILIATE_TRACKING_ENABLED = env.VITE_AFFILIATE_TRACKING_ENABLED = 'true';
env.VITE_API_URL = 'http://127.0.0.1:3999/api/v1';
// Published non-secret test site key, only in this sanitized local test process.
env.NEXT_PUBLIC_TURNSTILE_SITE_KEY = '1x00000000000000000000AA';
env.NEXT_TELEMETRY_DISABLED = '1';
module.exports = { env, root: path.resolve(__dirname, '..') };
