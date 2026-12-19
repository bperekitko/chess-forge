import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import {mkdtemp, readFile, rm, stat, symlink} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {main} from './cli.mjs';
import {compare, periodEvidence, snapshot, statisticsInventory, trainingInventory} from './report.mjs';
import {archive, privateDirectory, readJson, withLiveLock, writeJson} from './storage.mjs';
import {expiry, observeToken, ORIGIN, requestAimchess, withSession} from './transport.mjs';

const path = '/api/profile/dashboard/full_report/';
const tokenWith = (exp) => 'head.' + Buffer.from(JSON.stringify({exp})).toString('base64url') + '.fake';
const token = tokenWith(Math.floor(Date.now() / 1000) + 60);
const scope = {days: 14, service: 'SERVICE_CHESSCOM', time_class: 'rapid', username: 'synthetic'};
const fixture = JSON.parse(await readFile(new URL('./fixtures/report.json', import.meta.url)));

const [observedReport, home, plan, statistics] = await Promise.all(
  ['full_report', 'home', 'weekly_plan', 'statistics'].map(async (name) => JSON.parse(
    await readFile(new URL(`./fixtures/observed/${name}.json`, import.meta.url)),
  )),
);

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
  await requestAimchess('home', null, token, async (url, options) => {
    assert.equal(url, ORIGIN + '/api/home/');
    assert.equal(options.method, 'POST');
    assert.equal(options.body, undefined);
    assert.equal(options.headers['Content-Type'], undefined);
    return json(home);
  });
  await requestAimchess('statistics', {...scope, ignored: token}, token, async (url, options) => {
    assert.equal(url, ORIGIN + '/api/profile/dashboard/statistics/');
    assert.equal(options.method, 'POST');
    assert.equal(options.redirect, 'manual');
    assert.equal(options.headers.Authorization, 'JWT ' + token);
    assert.deepEqual(JSON.parse(options.body), {...scope, userId: null});
    return json(statistics);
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
    assert.equal(snapshot(fixture, scope, 'manual').reporting.since, '2026-01-01');
  });
});

test('compares periods by evidence and keeps analytics descriptive', () => {
  const a = snapshot(fixture, scope, 'manual');
  const b = snapshot(fixture, {...scope, days: 30}, 'manual');
  const c = snapshot({...fixture, reporting: {...fixture.reporting, days: 90}},
    {...scope, days: 90}, 'manual');
  assert.deepEqual(periodEvidence([a, b, c]).map((row) => row.assessment),
    ['metadata_observed', 'returned_days_differ', 'same_returned_window_as_baseline']);
  const output = compare(a, {version: '09.5.4-v1', status: 'ready', current: {
    population: 20,
    metrics: {converted: {value: 32, denominator: 17, supported: false}},
  }});
  assert.equal(output.categories.advantage_capitalization.chessforge.denominator, 17);
  assert.equal(output.categories.advantage_capitalization.aimchess.value, 75);
  assert.equal(output.categories.tactics.chessforge.value, null);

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


test('observed report maps scores and details without deriving denominators or a window', () => {
  const input = structuredClone(observedReport);
  input.data.blocks[0].interpretation = '<script>alert(1)</script>';
  input.created_at = '2026-01-15T12:00:00.123456';
  const opening = input.data.blocks[2].data;
  opening.wdl_per_eco_code[0].id = 'White';
  opening.wdl_per_eco_code[0].data[0].eco = 'B12';
  opening.wdl_per_eco_code[1].id = token;
  opening.opening_score_per_color[0].data[0].color = 'Black';
  opening.opening_score_per_eco_name[0].id = "Queen's Gambit: Declined";
  input.data.blocks[3].data.lose_games[0].id = 'Peers 1200–1399';
  input.data.blocks[5].data.against_same_rating[0].id = 'Peers 1200–1399';
  input.data.blocks[7].data.outcomes[0].id = 'Time trouble';
  input.data.blocks[7].data.spent_per_move[0].label = '< 10 seconds';
  input.data.blocks[8].data.wdl_per_day[0].id = 'Monday';
  input.data.blocks.push({block: '__proto__', data: {authorization: token}});
  const report = snapshot(input, scope, 'live');
  const manual = snapshot(input, scope, 'manual');
  assert.deepEqual(manual.metrics, report.metrics);
  assert.deepEqual(manual.diagnostic_blocks, report.diagnostic_blocks);
  assert.deepEqual(report.reporting, {game_count: 20, days: null, since: null, until: null});
  assert.equal(report.provider_report.created_at, input.created_at);
  assert.equal(snapshot({...input, created_at: '2026-01-15T12:00:00+05:30'},
    scope, 'live').provider_report.created_at, '2026-01-15T12:00:00+05:30');
  assert.equal(report.provider_report.version, 7);
  assert.deepEqual(Object.values(report.metrics).map(({value, peer_benchmark}) => [
    value, peer_benchmark,
  ]), [[60, 70], [61, 71], [62, 72], [63, 73], [64, 74], [65, 75]]);
  assert.ok(Object.values(report.metrics).every(({denominator, methodology}) =>
    denominator === null && methodology === 'unknown'));
  assert.equal(report.diagnostic_blocks.opening.wdl_per_eco_code[0].data[0].win, 1);
  assert.equal(report.diagnostic_blocks.opening.wdl_per_eco_code[0].data[0].eco, 'B12');
  assert.equal(report.diagnostic_blocks.opening.wdl_per_eco_code[0].id, 'White');
  assert.equal(report.diagnostic_blocks.opening.opening_score_per_color[0].data[0].color, 'Black');
  assert.equal(report.diagnostic_blocks.opening.opening_score_per_eco_name[0].id, "Queen's Gambit: Declined");
  assert.equal(report.diagnostic_blocks.advantage_capitalization.lose_games[0].id, 'Peers 1200–1399');
  assert.equal(report.diagnostic_blocks.advantage_capitalization.lose_games[0]['has 1.5+'], 1);
  assert.equal(report.diagnostic_blocks.tactics.against_same_rating[0].id, 'Peers 1200–1399');
  assert.equal(report.diagnostic_blocks.time_management.outcomes[0].id, 'Time trouble');
  assert.equal(report.diagnostic_blocks.time_management.spent_per_move[0].label, '< 10 seconds');
  assert.equal(report.diagnostic_blocks.winrate_per_weekday.wdl_per_day[0].id, 'Monday');
  assert.equal(report.diagnostic_blocks.endgame.overall[0].percentage, 1);
  assert.equal(report.diagnostic_blocks.ending, undefined);
  assert.equal(Object.keys(report.diagnostic_blocks).length, 8);
  assert.doesNotMatch(JSON.stringify(report), /fake|script|authorization/);
  const larger = snapshot({...input, total_games: 40}, {...scope, days: 30}, 'live');
  assert.deepEqual(periodEvidence([report, larger]).map((row) => row.assessment),
    ['game_count_observed', 'game_count_observed']);
  const changed = snapshot({data: {blocks: [{block: 'overview', data: [
    {id: 'ending', you: '62'}, null,
  ]}, {block: 'ending', data: {overall: 'changed'}}]}}, scope, 'live');
  assert.equal(changed.metrics.endgame.value, null);
  assert.equal(changed.diagnostic_blocks.endgame.overall, null);
});

test('observed home, plan and statistics extract typed fields without unknown content', () => {
  const discovery = trainingInventory({...home, widgets: [{authorization: token}]}, plan);
  assert.equal(discovery.home.daily_plan.lessons[0].attempted, 2);
  assert.deepEqual(discovery.home.daily_plan_history[1], {date: '2026-01-10', completed: true});
  assert.equal(discovery.home.weekly_goals.goals[0].data.current_count, 3);
  assert.equal(discovery.weekly_plan.status, 'synthetic');
  assert.equal(discovery.weekly_plan.lastUpdatedAt, '2026-01-15T12:00:00Z');
  assert.equal(trainingInventory({}, {...plan, status: token}).weekly_plan.status, null);
  const inventory = statisticsInventory(statistics, scope);
  assert.equal(inventory.reporting.since, '2026-01-01');
  assert.equal(inventory.reporting.until, '2026-01-15');
  assert.equal(inventory.statistics.games.lose, 8);
  assert.deepEqual(inventory.statistics.endgame.values, [50, 51]);
  assert.equal(inventory.statistics.endgame.change.value, 1);
  assert.equal(inventory.statistics.endgame.change.unit, 'synthetic');
  assert.deepEqual(inventory.statistics.endgame.guides, [{label: 'synthetic', value: 50}]);
  assert.equal(inventory.statistics.endgame.dates, null);
  assert.equal(statisticsInventory({}, scope).statistics.rating, null);
  assert.doesNotMatch(JSON.stringify(discovery), /fake|authorization/);
});

test('statistics validates dates independently for rating and each metric', () => {
  const input = structuredClone(statistics);
  input.days = 0;
  input.total_games = 70;
  input.period_from = '2024-02-28';
  input.period_to = '2024-03-01';
  input.widgets.rating.values = [1300, null, 1301];
  input.widgets.opening.dates = ['2024-02-29', '2024-03-01'];
  input.widgets.tactics.dates = ['2024-02-29', '2024-02-29'];
  input.widgets.ending.dates = ['2024-02-29', '2024-03-02'];
  input.widgets.resourcefulness.dates = ['2024-02-30', '2024-03-01'];
  input.widgets.time_management.dates = ['2024-03-01', '2024-02-29'];
  const archive = statisticsInventory(input, {...scope, days: 0});
  assert.equal(archive.dataset, 'statistics');
  assert.deepEqual(archive.reporting, {
    days: 0, game_count: 70, since: '2024-02-28', until: '2024-03-01',
  });
  assert.deepEqual(archive.statistics.rating.dates, ['2024-02-28', '2024-02-29', '2024-03-01']);
  assert.deepEqual(archive.statistics.rating.values, [1300, null, 1301]);
  assert.deepEqual(archive.statistics.opening.dates, input.widgets.opening.dates);
  for (const key of ['tactics', 'endgame', 'resourcefulness', 'time_management', 'advantage_capitalization']) {
    assert.equal(archive.statistics[key].dates, null);
    assert.deepEqual(archive.statistics[key].values, [50, 51]);
  }
});

test('offline CLI archives historical and incremental conflicts with independent provenance', async (t) => {
  await temporary(t, async (directory) => {
    const run = async (...args) => {
      let output;
      await main([...args, '--data-dir', directory], (value) => { output = value; });
      return output;
    };
    const input = structuredClone(statistics);
    input.period_to = '2026-01-02';
    const original = await writeJson(directory, 'historical.json', input);
    input.period_from = '2026-01-02';
    input.period_to = '2026-01-03';
    input.widgets.opening.values = [99, null];
    const update = await writeJson(directory, 'update.json', input);
    const history = await run('import-statistics', '--username', 'synthetic', '--days', '0', original);
    const recent = await run('import-statistics', '--username', 'synthetic', '--days', '7', update);
    const historyRecord = await readJson(history.snapshot);
    const recentRecord = await readJson(recent.snapshot);
    assert.equal(historyRecord.source, 'manual');
    assert.equal(historyRecord.scope.days, 0);
    assert.equal(recentRecord.scope.days, 7);
    assert.equal(historyRecord.statistics.opening.dates[1], recentRecord.statistics.opening.dates[0]);
    assert.deepEqual(historyRecord.statistics.opening.values, [50, 51]);
    assert.deepEqual(recentRecord.statistics.opening.values, [99, null]);

    const reportFile = 'tools/aimchess/fixtures/observed/full_report.json';
    for (const days of [7, 14, 30, 90, 180, 365, 0]) {
      const report = await readJson((await run('import', '--username', 'synthetic', '--days',
        String(days), reportFile)).snapshot);
      assert.equal(report.dataset, 'full_report');
      assert.equal(report.scope.days, days);
      assert.equal(report.requested_period_mapping, days === 0 ? 'all_available_games' : 'provisional');
    }
    await assert.rejects(run('import', '--username', 'synthetic', '--days', '', reportFile),
      /Invalid reporting period/);
    const homeInput = await writeJson(directory, 'home-input.json', {
      ...home, daily_plan: {...home.daily_plan, completed: false, accuracy: 80, seconds: 400},
    });
    const homeRecord = await readJson((await run('import-home', homeInput)).snapshot);
    assert.equal(homeRecord.dataset, 'home');
    assert.equal(homeRecord.home.daily_plan.completed, false);
    assert.equal(homeRecord.home.daily_plan.lessons[0].count, 5);
    assert.equal(homeRecord.home.daily_plan.accuracy, undefined);
    assert.equal(homeRecord.home.daily_plan.seconds, undefined);
  });
});

test('Full Report keeps counted ECO labels and adjacent diagnostic labels', () => {
  const input = {
    data: {blocks: [
      {block: 'winrate', data: {wdl: [{played_as: 'Both', total: 5}]}},
      {block: 'opening', data: {
        wdl_per_eco_code: [{id: 'Both', data: [
          {eco: 'C53 (5)', win: 3, draw: 0, lose: 2},
          {eco: 'B12', win: 1},
          {eco: 'D02 (0)', win: 0},
          {eco: '<script>C53 (5)</script>'},
        ]}],
        opening_score_per_eco_code: [{id: 'both', data: [{eco: 'C53 (5)', gain: 0.4, loss: null}]}],
        opening_score_per_color: [{data: [{color: 'both'}, {color: 'Both'}, {color: 'white'}]}],
        opening_score_per_eco_name: [{id: 'Black', data: [
          {name: "Italian Game: Giuoco Piano (5)", gain: 0.4},
          {name: token, gain: 0.2},
        ]}],
      }},
      {block: 'tactics', data: {against_same_rating: [{id: 'Peers (1200–1399)', mistakes: 2}]}},
      {block: 'time_management', data: {spent_per_move: [
        {label: '< 10 seconds', data: [{id: 'Peers (1200–1399)', values: [null, 1]}]},
      ]}},
    ]},
  };
  const {opening, winrate, tactics, time_management: timeManagement} =
    snapshot(input, scope, 'manual').diagnostic_blocks;
  assert.equal(winrate.wdl[0].played_as, 'Both');
  assert.equal(opening.wdl_per_eco_code[0].id, 'Both');
  assert.deepEqual(opening.wdl_per_eco_code[0].data[0], {
    eco: 'C53 (5)', eco_code: 'C53', sample_count: 5, win: 3, draw: 0, lose: 2,
  });
  assert.equal(opening.wdl_per_eco_code[0].data[1].eco_code, 'B12');
  assert.equal(opening.wdl_per_eco_code[0].data[1].sample_count, null);
  assert.equal(opening.wdl_per_eco_code[0].data[2].sample_count, 0);
  assert.equal(opening.wdl_per_eco_code[0].data[3].eco, null);
  assert.equal(opening.opening_score_per_eco_code[0].id, 'both');
  assert.equal(opening.opening_score_per_eco_code[0].data[0].sample_count, 5);
  assert.deepEqual(opening.opening_score_per_color[0].data.map((row) => row.color), ['both', 'Both', 'white']);
  assert.equal(opening.opening_score_per_eco_name[0].id, 'Black');
  assert.deepEqual(opening.opening_score_per_eco_name[0].data.map((row) => row.name),
    ['Italian Game: Giuoco Piano (5)', null]);
  assert.equal(tactics.against_same_rating[0].id, 'Peers (1200–1399)');
  assert.deepEqual(timeManagement.spent_per_move[0], {
    label: '< 10 seconds', data: [{id: 'Peers (1200–1399)', values: [null, 1]}],
  });
});

test('Statistics aligns 1,606 provider-formatted calendar dates and retains null values', () => {
  const format = new Intl.DateTimeFormat('en-GB', {
    day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC',
  });
  const start = Date.UTC(2022, 6, 28);
  const dates = Array.from({length: 1606}, (_, i) => format.format(start + i * 86_400_000));
  const values = dates.map((_, i) => i % 2 ? null : i % 100);
  const input = {
    period_from: '28 Jul 2022', period_to: '19 Dec 2026', days: 0, dates,
    widgets: Object.fromEntries([
      'rating', 'opening', 'tactics', 'ending', 'advantage_capitalization', 'resourcefulness', 'time_management',
    ].map((id) => [id, {
      values,
      guides: [{label: 'Peers (1200–1399)', value: 60}, {label: 'You', value: null}],
      change: {value: null, unit: 'percentage points'},
    }])),
  };
  const inventory = statisticsInventory(input, {...scope, days: 0});
  assert.equal(inventory.reporting.since, '2022-07-28');
  assert.equal(inventory.reporting.until, '2026-12-19');
  assert.equal(inventory.provider_statistics.period_from, '28 Jul 2022');
  assert.equal(inventory.provider_statistics.period_to, '19 Dec 2026');
  const index = dates.indexOf('05 Dec 2026');
  assert.ok(index >= 0);
  for (const [id, series] of Object.entries(inventory.statistics)) {
    if (id === 'games') continue;
    assert.equal(series.date_alignment, 'provided_dates');
    assert.equal(series.dates.length, 1606);
    assert.equal(series.dates[index], '2026-12-05');
    assert.equal(series.reported_dates[index], '05 Dec 2026');
    assert.deepEqual(series.values, values);
    assert.deepEqual(series.guides, input.widgets.rating.guides);
    assert.deepEqual(series.change, input.widgets.rating.change);
  }

  const {dates: axis, ...periodOnly} = input;
  const inferred = statisticsInventory(periodOnly, scope).statistics.rating;
  assert.equal(inferred.date_alignment, 'inclusive_daily_period');
  assert.deepEqual(inferred.dates, inventory.statistics.rating.dates);

  const corruptAxis = axis.with(0, '31 Feb 2024');
  const invalidDate = statisticsInventory({...input, dates: corruptAxis}, scope).statistics.rating;
  assert.equal(invalidDate.reported_dates[0], null);
  assert.equal(invalidDate.dates, null);
  assert.deepEqual(invalidDate.values, values);

  const invalidBound = statisticsInventory({...input, period_from: '32 Jul 2022'}, scope);
  assert.equal(invalidBound.reporting.since, null);
  assert.equal(invalidBound.statistics.rating.dates, null);
});

test('Home keeps original zoned and unzoned timestamps in observed date fields', () => {
  const input = {
    daily_plan: {date: '2026-12-18T23:00:00Z', completed: true},
    daily_plan_history: [
      {date: '2026-12-18T23:00:00Z', completed: true},
      {date: '2026-12-19T23:00:00', completed: false},
      {date: '2026-12-20T23:00:00+01:00', completed: false},
      {date: '2026-11-31T23:00:00Z', completed: false},
    ],
    weekly_goals: {
      period_from: '2026-12-13T23:00:00Z',
      period_to: '2026-12-20T23:00:00Z',
      goals: [{type: 'synthetic', data: {count: 5, current_count: 2}}],
    },
  };
  const {home: record} = trainingInventory(input, null);
  assert.equal(record.daily_plan.date, input.daily_plan.date);
  assert.deepEqual(record.daily_plan_history, [
    ...input.daily_plan_history.slice(0, 3), {date: null, completed: false},
  ]);
  assert.equal(record.weekly_goals.period_from, input.weekly_goals.period_from);
  assert.equal(record.weekly_goals.period_to, input.weekly_goals.period_to);
});
