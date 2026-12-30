// Export only static identifiers and bounded numbers. Never serialize raw errors/requests.
const path = require('node:path');
const phases = new Set(['setup', 'test', 'cleanup']);
const files = new Set(['demo-stores.spec.mjs', 'release-3-journeys.spec.mjs', 'release-3.spec.mjs', 'release-3-owner.spec.mjs', 'release-3-partner.spec.mjs', 'stage-2.spec.mjs', 'journeys.spec.mjs', 'final-inputs.spec.mjs', 'diagnosis.spec.mjs', 'helpers.mjs', 'flows.spec.mjs', 'stage-1.spec.mjs', 'stage-1-journeys.spec.mjs', 'stage-2-journeys.spec.mjs',
  'reporter-lifecycle.spec.mjs', 'reporter.test.cjs', 'fixtures.mjs', 'time-input.mjs', 'owner.spec.mjs', 'sender.spec.mjs', 'navigation.spec.mjs']);
const routes = new Map([
  ['/api/v1/auth/signup', 'auth.signup'], ['/api/v1/auth/login', 'auth.login'],
  ['/api/v1/auth/me', 'auth.me'], ['/api/v1/auth/csrf', 'auth.csrf'],
  ['/api/v1/auth/refresh', 'auth.refresh'], ['/api/v1/auth/logout', 'auth.logout'],
  ['/api/v1/onboarding', 'onboarding.state'], ['/api/v1/onboarding/identity', 'onboarding.identity'],
  ['/api/v1/onboarding/first-service', 'onboarding.first-service'],
  ['/api/v1/onboarding/finish', 'onboarding.finish'], ['/api/v1/services', 'services'],
  ['/api/v1/bookings/initiate', 'booking.initiate'], ['/scenario', 'control.scenario'],
  ['/api/v1/merchants/me/schedule-exceptions/confirm', 'exceptions.confirm'],
  ['/api/v1/merchants/me/bookings', 'owner.bookings'], ['/api/v1/billing', 'billing.summary'],
  ['/idle', 'control.idle'], ['/diagnostics', 'control.diagnostics'],
]);
const routeNames = new Set([...routes.values(), 'other']);
const numeric = value => Number.isInteger(value) && value >= 0 && value < 10000000 ? value : null;
const httpStatus = value => Number.isInteger(value) && value >= 100 && value <= 599 ? value : null;
const applicationCodes = new Set(['SLOT_UNAVAILABLE', 'BATCH_FULL', 'VALIDATION_ERROR', 'VERIFICATION_REQUIRED',
  'VERIFICATION_FAILED', 'VERIFICATION_UNAVAILABLE', 'UPI_UNAVAILABLE', 'NOT_FOUND']);
function source(location) {
  const file = typeof location?.file === 'string' ? path.basename(location.file.replaceAll('\\', '/')) : '';
  return files.has(file) && numeric(location.line) > 0 ? { file, line: location.line } : null;
}
function routeFor(url) {
  try {
    const value = new URL(url);
    if (value.protocol !== 'http:' || value.hostname !== '127.0.0.1' ||
        !['3998', '3999'].includes(value.port)) return 'other';
    return routes.get(value.pathname) ?? 'other';
  } catch { return 'other'; }
}
function annotation(step, type) {
  for (let cursor = step; cursor; cursor = cursor.parent) {
    const value = cursor.annotations?.find(item => item.type === type)?.description;
    if (value !== undefined) return value;
  }
}
function phaseFor(step) {
  const explicit = annotation(step, 'typein-phase');
  if (phases.has(explicit)) return explicit;
  for (let cursor = step; cursor; cursor = cursor.parent) {
    if (['After Hooks', 'Worker Cleanup', 'afterEach hook', 'afterAll hook'].includes(cursor.title)) return 'cleanup';
    if (['Before Hooks', 'beforeEach hook', 'beforeAll hook'].includes(cursor.title)) return 'setup';
  }
  return 'test';
}
function failureSource(step, error) {
  for (let cursor = step; cursor; cursor = cursor.parent) {
    const value = source(cursor.location);
    if (value) return value;
  }
  return source(error?.location);
}
function diagnosis(step, error = step?.error) {
  const route = annotation(step, 'typein-route');
  const actual = httpStatus(Number(annotation(step, 'typein-status')));
  const expected = httpStatus(Number(annotation(step, 'typein-expected-status')));
  const category = actual !== null && expected !== null && actual !== expected ? 'http-status' :
    error?.name === 'TimeoutError' ? 'timeout' : step?.category === 'expect' ? 'assertion' : 'failure';
  const applicationCode = annotation(step, 'typein-application-code');
  return { phase: phaseFor(step), source: failureSource(step, error),
    ...(applicationCodes.has(applicationCode) ? { applicationCode } : {}),
    route: routeNames.has(route) ? route : 'other', httpStatus: actual, expectedStatus: expected, category };
}
function testIdentity(test) {
  const project = test.titlePath().find(item => ['desktop-chrome', 'mobile-chrome'].includes(item)) ?? 'test-project';
  const at = source(test.location);
  return `${project} / ${at ? `${at.file}:${at.line}` : 'unlisted-test'}`;
}
module.exports = { diagnosis, source, testIdentity, numeric, httpStatus, routeFor };
module.exports.browserDiagnosis = value => ({
  kind: ['pageerror', 'console-error'].includes(value?.kind) ? value.kind : 'browser-error',
  category: ['Error', 'TypeError', 'ReferenceError', 'SyntaxError', 'RangeError'].includes(value?.category) ? value.category : 'error',
  route: ['agenda', 'bookings', 'customers', 'services', 'schedules', 'settings', 'billing', 'auth', 'public', 'other'].includes(value?.route) ? value.route : 'other',
});
module.exports.safeMetric = value => ({
  name: ['warm_content_ms', 'cold_ready_ms', 'merchant_reads', 'booking_reads', 'send_attempts', 'quick_add_ms', 'quick_add_taps', 'schedule_conflicts_seen', 'schedule_known_constraints', 'schedule_conflict_routes', 'schedule_http409'].includes(value?.name) ? value.name : 'other',
  value: numeric(value?.value),
});
module.exports.serverDiagnosis = value => {
  const categories = new Set(['IntegrityError', 'DBAPIError', 'StatementError', 'ProgrammingError',
    'MissingGreenlet', 'ValidationError', 'TypeError', 'ValueError', 'AttributeError', 'RuntimeError',
    'ArgumentError', 'NotNullViolationError', 'ForeignKeyViolationError', 'UniqueViolationError', 'CheckViolationError',
    'NameError', 'KeyError', 'DetachedInstanceError', 'InvalidRequestError', 'OperationalError', 'InterfaceError',
    'DeadlockDetectedError', 'AssertionError', 'ResponseValidationError', 'ExceptionGroup']);
  const states = new Set(['23502', '23503', '23505', '23514', '22003', '22P02', '42703', '42P01', '40P01']);
  const serverFiles = new Set(['onboarding.py', 'services.py', 'entities.py', 'session_service.py',
    'operations.py', 'schedule_exceptions.py', 'whatsapp_service.py']);
  const at = value?.source;
  return { route: routeNames.has(value?.route) ? value.route : 'other',
    category: categories.has(value?.category) ? value.category : 'failure',
    sqlstate: states.has(value?.sqlstate) ? value.sqlstate : null,
    source: serverFiles.has(at?.file) && numeric(at.line) > 0 ? { file: at.file, line: at.line } : null };
};
