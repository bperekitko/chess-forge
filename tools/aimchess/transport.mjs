import {object} from './report.mjs';

export const ORIGIN = 'https://aimchess.com';
const operations = new Map([
  ['report', {path: '/api/profile/dashboard/full_report/', method: 'POST', json: true}],
  ['statistics', {path: '/api/profile/dashboard/statistics/', method: 'POST', json: true}],
  ['home', {path: '/api/home/', method: 'POST', json: false}],
  ['plan', {path: '/api/weekly_plan/', method: 'GET', json: false}],
]);
const observed = new Set([
  '/api/profile/', '/api/profile/dashboard/settings/',
  ...Array.from(operations.values(), ({path}) => path),
]);
export const MAX_BYTES = 8 * 1024 * 1024;

export class ProviderStop extends Error {}

export function expiry(token) {
  try {
    const parts = token.split('.');
    if (parts.length !== 3 || parts.some((part) => !/^[\w-]+$/.test(part))) return null;
    const {exp} = JSON.parse(Buffer.from(parts[1], 'base64url').toString('utf8'));
    return Number.isSafeInteger(exp) && exp > 0 ? exp : null;
  } catch {
    return null;
  }
}

export function usable(token, now = Date.now()) {
  const expires = expiry(token);
  return expires !== null && expires > now / 1000;
}

export async function observeToken(response) {
  const request = response.request();
  const url = new URL(request.url());
  if (url.origin !== ORIGIN || !observed.has(url.pathname) || request.redirectedFrom()
      || response.status() < 200 || response.status() >= 300) return null;
  const authorization = await request.headerValue('authorization');
  const match = /^JWT ([\w.-]{1,8192})$/.exec(authorization ?? '');
  return match && usable(match[1]) ? match[1] : null;
}

export async function withSession(launch, profile, monitor, work, loginTimeout = 300_000) {
  const browser = await launch(profile, {headless: false, acceptDownloads: false});
  let timer;
  let token;
  let closed = false;
  try {
    let finish;
    let fail;
    const authenticated = new Promise((resolve, reject) => {
      finish = resolve;
      fail = reject;
      timer = setTimeout(() => reject(new Error('No usable Aimchess session observed.')), loginTimeout);
    });
    // The browser may close while navigation is still in progress.
    authenticated.catch(() => {});
    browser.once('close', () => fail(new Error('Aimchess browser closed.')));
    browser.on('response', async (response) => {
      try {
        const url = new URL(response.url());
        if (url.origin === ORIGIN && observed.has(url.pathname)) {
          if ([403, 429].includes(response.status())) {
            monitor.stop = new ProviderStop('Aimchess restricted browser access.');
            fail(monitor.stop);
          } else if (response.status() === 401 && (token
              || /^JWT /.test(await response.request().headerValue('authorization') ?? ''))) {
            monitor.stop = new ProviderStop('Aimchess rejected the authenticated session.');
            fail(monitor.stop);
          } else if (!token && !monitor.stop) {
            const observedToken = await observeToken(response);
            if (observedToken && !monitor.stop) {
              token = observedToken;
              finish();
            }
          }
        }
      } catch {
        // Requests can disappear when the user closes or navigates a tab.
      }
    });
    const page = browser.pages()[0] ?? await browser.newPage();
    await page.goto(ORIGIN, {waitUntil: 'commit', timeout: 30_000});
    await authenticated;
    clearTimeout(timer);
    await browser.close();
    closed = true;
    if (monitor.stop) throw monitor.stop;
    return await work(token);
  } finally {
    clearTimeout(timer);
    token = undefined;
    if (!closed) await browser.close().catch(() => {});
  }
}

async function parseResponse(response) {
  if (!response.ok || !/^application\/(?:json|[\w.+-]+\+json)(?:\s*;|$)/i.test(
    response.headers.get('content-type') ?? '',
  ) || !response.body) {
    await response.body?.cancel();
    throw new ProviderStop('Unexpected Aimchess status or content type.');
  }
  const chunks = [];
  let size = 0;
  for await (const chunk of response.body) {
    size += chunk.length;
    if (size > MAX_BYTES) throw new ProviderStop('Aimchess response exceeds size limit.');
    chunks.push(chunk);
  }
  let body;
  try {
    body = JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw new ProviderStop('Aimchess response is invalid JSON.');
  }
  if ((!object(body) && !Array.isArray(body))
      || body.error || body.errors || body.error_code || body.restriction || body.restricted === true
      || body.success === false || body.allowed === false) {
    throw new ProviderStop('Aimchess returned a restriction, error or unexpected schema.');
  }
  return body;
}

export async function requestAimchess(kind, scope, token, send = fetch) {
  if (!usable(token)) throw new ProviderStop('Aimchess session expired or has no usable expiry.');
  const operation = operations.get(kind);
  if (!operation) throw new Error('Unknown Aimchess operation.');
  const options = {
    method: operation.method,
    headers: {Authorization: `JWT ${token}`, Accept: 'application/json'},
    redirect: 'manual',
    signal: AbortSignal.timeout(30_000),
  };
  if (operation.json) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify({
      days: scope.days, service: scope.service, time_class: scope.time_class,
      username: scope.username, userId: null,
    });
  }
  let response;
  try {
    response = await send(ORIGIN + operation.path, options);
    if ([401, 403, 429].includes(response.status)) {
      await response.body?.cancel();
      throw new ProviderStop(`Aimchess stopped synchronization (HTTP ${response.status}).`);
    }
    return await parseResponse(response);
  } catch (error) {
    if (error instanceof ProviderStop) throw error;
    throw new ProviderStop('Aimchess request failed.');
  }
}
