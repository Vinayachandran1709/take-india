import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { env, root } = require('./runtime.cjs');
Object.keys(process.env).forEach(name => { if (!(name in env)) delete process.env[name]; });
Object.assign(process.env, env);
if (process.argv[2] === 'dashboard') {
  const { preview } = await import('../dashboard/node_modules/vite/dist/node/index.js');
  await preview({ root: `${root}/dashboard`, envDir: false,
    preview: { host: '127.0.0.1', port: 3517, strictPort: true } });
} else if (process.argv[2] === 'storefront') {
  const { default: next } = await import('../storefront/node_modules/next/dist/server/next.js');
  const http = await import('node:http');
  const app = next({ dev: false, dir: `${root}/storefront`, hostname: '127.0.0.1', port: 3300 });
  await app.prepare();
  http.createServer(app.getRequestHandler()).listen(3300, '127.0.0.1');
} else throw new Error('Unknown local surface');
