// Applied to build/server/test workers. Never open an environment file.
const fs = require('node:fs');
const path = require('node:path');
function blocked(value) {
  if (typeof value !== 'string' && !Buffer.isBuffer(value) && !(value instanceof URL)) return false;
  const name = path.basename(value instanceof URL ? value.pathname : value.toString()).toLowerCase();
  return name === '.env' || name.startsWith('.env.');
}
const denied = () => Object.assign(new Error('Environment file loading disabled'), { code: 'ENOENT' });
for (const name of ['readFileSync', 'readFile', 'openSync', 'open', 'statSync']) {
  const original = fs[name];
  fs[name] = function (value, ...args) {
    if (blocked(value)) {
      if (typeof args.at(-1) === 'function') return args.at(-1)(denied());
      throw denied();
    }
    return original.call(this, value, ...args);
  };
}
for (const name of ['readFile', 'open', 'stat']) {
  const original = fs.promises[name];
  fs.promises[name] = function (value, ...args) {
    if (blocked(value)) return Promise.reject(denied());
    return original.call(this, value, ...args);
  };
}
