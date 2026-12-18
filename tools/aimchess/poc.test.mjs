import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import {mkdtemp, readFile, rm, stat, symlink} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {compare, periodEvidence, snapshot, trainingInventory} from './report.mjs';
import {archive, privateDirectory, readJson, withLiveLock, writeJson} from './storage.mjs';
import {expiry, observeToken, ORIGIN, requestAimchess, withSession} from './transport.mjs';

const path = '/api/profile/dashboard/full_report/';
const tokenWith = (exp) => 'head.' + Buffer.from(JSON.stringify({exp})).toString('base64url') + '.fake';
const token = tokenWith(Math.floor(Date.now() / 1000) + 60);
const scope = {days: 14, service: 'SERVICE_CHESSCOM', time_class: 'rapid', username: 'synthetic'};
const fixture = JSON.parse(await readFile(new URL('./fixtures/report.json', import.meta.url)));

function observed({url = ORIGIN + path, code = 200, jwt = token, redirected = false} = {}) {
  return {
    url: () => url,
    status: () => code,
    request: () => ({
      url: () => url,
      redirectedFrom: () => redirected ? {} : null,
      headerValue: async () => 'JWT ' + jwt,
    }),
  };
}

function browserWith(response, externalProfile) {
  return async (profile, options) => {
    assert.equal(profile, externalProfile);
    assert.deepEqual(options, {headless: false, acceptDownloads: false});
    const browser = new EventEmitter();
    browser.pages = () => [];
    browser.newPage = async () => ({
      goto: async (url) => {
        assert.equal(url, ORIGIN);
        browser.emit('response', response);
      },
    });
    browser.close = async () => browser.emit('close');
    return browser;
  };
}

async function temporary(t, work) {
  const directory = await mkdtemp(join(tmpdir(), 'aimchess-test-'));
  t.after(() => rm(directory, {force: true, recursive: true}));
  return work(directory);
}

test('reads unverified JWT expiry and observes only successful direct official requests', async () => {
  assert.equal(expiry(tokenWith(123)), 123);
  assert.equal(expiry(tokenWith('123')), null);
  assert.equal(expiry('invalid'), null);
  assert.equal(await observeToken(observed()), token);
  for (const options of [
    {url: 'https://aimchess.com.attacker.test' + path},
    {url: 'http://aimchess.com' + path},
    {url: 'https://aimchess.com:8443' + path},
    {url: ORIGIN + '/unknown/'},
    {redirected: true},
    {code: 401},
    {jwt: tokenWith(1)},
  ]) assert.equal(await observeToken(observed(options)), null);
});

test('browser reuses external profile, hands off session in memory and stops rejected sessions', async () => {
  const profile = '/private/test-profile';
  let calls = 0;
  const work = (value) => {
    assert.equal(value, token);
    return ++calls;
  };
  assert.equal(await withSession(browserWith(observed(), profile), profile, {}, work), 1);
  for (const code of [401, 403, 429]) {
    await assert.rejects(withSession(browserWith(observed({code}), profile), profile, {}, work),
      /restricted|rejected/);
  }
  await assert.rejects(withSession(browserWith(observed({jwt: tokenWith(1)}), profile),
    profile, {}, work, 5), /No usable/);
  assert.equal(calls, 1);
});

test('adapter sends only fixed targets with correct auth and blocks redirects', async () => {
  const json = (body) => Response.json(body);
  await requestAimchess('report', scope, token, async (url, options) => {
    assert.equal(url, ORIGIN + path);
    assert.equal(options.redirect, 'manual');
    assert.equal(options.method, 'POST');
    assert.equal(options.headers.Authorization, 'JWT ' + token);
    assert.deepEqual(JSON.parse(options.body), {...scope, userId: null});
    return json(fixture);
  });
  await requestAimchess('plan', null, token, async (url, options) => {
    assert.equal(url, ORIGIN + '/api/weekly_plan/');
    assert.equal(options.method, 'GET');
    assert.equal(options.body, undefined);
    return json([]);
  });
  let calls = 0;
  await assert.rejects(requestAimchess('report', scope, token, async () => {
    calls++;
    return Response.redirect('https://unrelated.test');
  }), /Unexpected Aimchess status/);
  assert.equal(calls, 1);
});

test('stops locally expired sessions and rejects provider restrictions and non-JSON', async () => {
  await assert.rejects(requestAimchess('report', scope, tokenWith(1), () => assert.fail()), /expired/);
  for (const status of [401, 403, 429]) {
    await assert.rejects(requestAimchess('report', scope, token,
      async () => new Response(token, {status})), new RegExp(`HTTP ${status}`));
  }
  for (const response of [
    Response.json({restricted: true, token}),
    Response.json({allowed: false}),
    Response.json('invalid shape'),
    new Response('<script>run()</script>', {headers: {'Content-Type': 'text/html'}}),
    new Response('{incorrect', {headers: {'Content-Type': 'application/json'}}),
  ]) await assert.rejects(requestAimchess('report', scope, token, async () => response));
});

test('manual import and archival use an allowlist and preserve only reviewed methodology', async (t) => {
  await temporary(t, async (directory) => {
    const input = structuredClone(fixture);
    input.authorization = 'JWT ' + token;
    input.metrics.opening.definition = 'Share of reviewed opening games.';
    input.metrics.tactics.definition = 'JWT ' + token;
    input.metrics.endgame.definition = '<script>alert(1)</script>';
    input.metrics.time_management.value = token;
    const manualFile = await writeJson(directory, 'input.json', input);
    const manual = snapshot(await readJson(manualFile), scope, 'manual');
    const target = await archive(directory, manual);
    assert.equal((await stat(target)).mode & 0o777, 0o600);
    const stored = await readFile(target, 'utf8');
    assert.doesNotMatch(stored, /fake|script|authorization/);
    assert.equal(manual.metrics.opening.definition, input.metrics.opening.definition);
    assert.equal(manual.metrics.opening.peer_benchmark, 50);
    assert.equal(manual.metrics.opening.denominator, 24);
    assert.equal(manual.metrics.time_management.value, null);
    assert.equal(snapshot(input, scope, 'live').metrics.opening.definition, null);
    assert.throws(() => snapshot({...input, schema_version: 2}, scope, 'manual'));
    assert.equal(snapshot({unknown: 'new format'}, scope, 'live').coverage,
      'unrecognized_or_missing_metrics');
    assert.equal(snapshot(fixture, scope, 'live').reporting.since, '2026-01-01');
  });
});

test('compares periods by evidence and keeps analytics descriptive', () => {
  const a = snapshot(fixture, scope, 'live');
  const b = snapshot(fixture, {...scope, days: 30}, 'live');
  const c = snapshot({...fixture, reporting: {...fixture.reporting, days: 90}},
    {...scope, days: 90}, 'live');
  assert.deepEqual(periodEvidence([a, b, c]).map((row) => row.assessment),
    ['metadata_observed', 'returned_days_differ', 'same_returned_window_as_baseline']);
  const output = compare(a, {version: '09.5.4-v1', status: 'ready', current: {
    population: 20,
    metrics: {converted: {value: 32, denominator: 17, supported: false}},
  }});
  assert.equal(output.categories.advantage_capitalization.chessforge.denominator, 17);
  assert.equal(output.categories.advantage_capitalization.aimchess.value, 75);
  assert.equal(output.categories.tactics.chessforge.value, null);
  const discovery = trainingInventory({tasks: [{authorization: token}], html: '<img>'});
  assert.deepEqual(discovery.candidate_fields.tasks, {shape: 'array', entries: 1});
  assert.doesNotMatch(JSON.stringify(discovery), /fake|img|authorization/);
});

test('enforces a private external directory and weekly/concurrent/provider stop gates', async (t) => {
  await temporary(t, async (directory) => {
    const alias = join(directory, 'alias');
    await symlink(process.cwd(), alias, 'dir');
    await assert.rejects(privateDirectory(join(alias, 'profile')), /outside/);
    await assert.rejects(privateDirectory(join(process.cwd(), 'profile')), /outside/);
    assert.equal(await privateDirectory(directory), directory);
    await withLiveLock(directory, false, async (mark) => {
      await mark();
      await assert.rejects(withLiveLock(directory, true, () => assert.fail()), /locked/);
    });
    await assert.rejects(withLiveLock(directory, false, () => assert.fail()), /seven days/);
    await withLiveLock(directory, true, () => {});
    await writeJson(directory, 'provider-stop.json', {recorded_at: 'synthetic'});
    await assert.rejects(withLiveLock(directory, true, () => assert.fail()), /Provider stop/);
  });
});
