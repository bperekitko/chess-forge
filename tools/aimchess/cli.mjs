import {createRequire} from 'node:module';
import {join} from 'node:path';
import {parseArgs} from 'node:util';
import {
  compare, object, periodEvidence, REPORT_PERIODS, snapshot, statisticsInventory, trainingInventory,
} from './report.mjs';
import {archive, privateDirectory, readJson, withLiveLock, writeJson} from './storage.mjs';
import {ProviderStop, requestAimchess, withSession} from './transport.mjs';

const usage = `Usage:
  node tools/aimchess/cli.mjs sync --data-dir DIR --username NAME [--days DAYS] --permitted
  node tools/aimchess/cli.mjs home --data-dir DIR --permitted
  node tools/aimchess/cli.mjs discover --data-dir DIR --permitted
  node tools/aimchess/cli.mjs statistics --data-dir DIR --username NAME [--days DAYS] --permitted
  node tools/aimchess/cli.mjs periods --data-dir DIR --username NAME --days 14,30 --permitted
  node tools/aimchess/cli.mjs import --data-dir DIR --username NAME --days 14 INPUT.json
  node tools/aimchess/cli.mjs import-statistics --data-dir DIR --username NAME --days DAYS INPUT.json
  node tools/aimchess/cli.mjs import-home --data-dir DIR INPUT.json
  node tools/aimchess/cli.mjs compare SNAPSHOT.json CHESSFORGE.json

--permitted confirms that provider terms and the operator's subscription allow every requested call.
Periods are 7,14,30,90,180,365,0 (All Available Games).
The periods command accepts two or more periods in that order.
Imports and reports are private local files. The compare command writes JSON to stdout.`;

const print = (payload) => process.stdout.write(JSON.stringify(payload, null, 2) + '\n');

function requestedDays(command, input) {
  const tokens = (input ?? '14').split(',');
  const values = tokens.map((token) => REPORT_PERIODS.find((period) => String(period) === token));
  const indices = values.map((value) => REPORT_PERIODS.indexOf(value));
  if (indices.some((index, i) => index < 0 || (i > 0 && index <= indices[i - 1]))
      || (command === 'periods' ? values.length < 2 : values.length !== 1)) {
    throw new Error('Invalid reporting period selection.');
  }
  return values;
}

function requestScope(days, username) {
  return {days, service: 'SERVICE_CHESSCOM', time_class: 'rapid', username};
}

function homeSnapshot(body, source) {
  const {home} = trainingInventory(body, null);
  if (!home || Object.values(home).every((field) => field === null)) {
    throw new ProviderStop('Unexpected Aimchess home shape.');
  }
  return {schema_version: 1, dataset: 'home', captured_at: new Date().toISOString(), source, home};
}

function statisticsSnapshot(body, scope, source) {
  const inventory = statisticsInventory(body, scope, source);
  if (Object.values(inventory.statistics).every((widget) => widget === null)) {
    throw new ProviderStop('Unexpected Aimchess statistics shape.');
  }
  if (inventory.reporting.days !== null && inventory.reporting.days !== scope.days) {
    throw new ProviderStop('Aimchess returned a different reporting period.');
  }
  return inventory;
}

async function live(command, directory, username, days, permitted) {
  if (!permitted) throw new Error('Provider and subscription permission must be confirmed.');
  await withLiveLock(directory, command === 'periods', async (markAttempt) => {
    let chromium;
    try {
      // Use the Playwright version already pinned by the frontend development lockfile.
      delete process.env.DEBUG;
      delete process.env.DEBUG_FILE;
      delete process.env.PWDEBUG;
      delete process.env.NODE_DEBUG;
      const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
      ({chromium} = require('playwright'));
    } catch {
      throw new Error('Playwright unavailable. Install the pinned frontend development tools.');
    }
    const profile = await privateDirectory(join(directory, 'browser-profile'));
    const reports = [];
    const monitor = {stop: null};
    const providerBlock = async (error) => {
      await writeJson(directory, 'provider-stop.json', {recorded_at: new Date().toISOString()});
      throw error;
    };

    console.error('Use the official Aimchess browser window to sign in or open an authenticated report.');
    try {
      await withSession(chromium.launchPersistentContext.bind(chromium), profile, monitor,
        async (token) => {
          await markAttempt();
          if (command === 'discover' || command === 'home') {
            const body = await requestAimchess('home', null, token);
            const inventory = homeSnapshot(body, 'live');
            const path = await archive(directory, inventory);
            if (command === 'discover') {
              const plan = await requestAimchess('plan', null, token);
              print({snapshot: path, ...trainingInventory(body, plan)});
            } else {
              print({snapshot: path, home: inventory.home});
            }
            return;
          }
          if (command === 'statistics') {
            const scope = requestScope(days[0], username);
            const body = await requestAimchess('statistics', scope, token);
            const inventory = statisticsSnapshot(body, scope, 'live');
            print({snapshot: await archive(directory, inventory), ...inventory});
            return;
          }
          for (const period of days) {
            const scope = requestScope(period, username);
            const body = await requestAimchess('report', scope, token);
            if (!object(body) || (body.status != null && body.status !== 'completed')) {
              throw new ProviderStop('Aimchess did not return a completed report.');
            }
            const report = snapshot(body, scope, 'live');
            const path = await archive(directory, report);
            reports.push(report);
            print({snapshot: path, coverage: report.coverage});
            if (report.coverage === 'unrecognized_or_missing_metrics') {
              throw new ProviderStop('Report schema unrecognized. Review before another live operation.');
            }
            if (command === 'periods' && periodEvidence(reports).at(-1).assessment
                === 'insufficient_metadata') {
              throw new ProviderStop('Period validation requires returned counts or reporting metadata.');
            }
            if (report.reporting.days !== null
                && report.reporting.days !== period) {
              throw new ProviderStop('Aimchess returned a different reporting period.');
            }
          }
        });
    } catch (error) {
      if (monitor.stop || error instanceof ProviderStop) await providerBlock(monitor.stop ?? error);
      throw new Error('Aimchess session or local synchronization failed. Check the browser and setup.');
    } finally {
      if (command === 'periods' && reports.length) print({periods: periodEvidence(reports)});
    }
  });
}

export async function main(args = process.argv.slice(2), output = print) {
  const {values, positionals: [command, ...files]} = parseArgs({
    args,
    allowPositionals: true,
    options: {
      'data-dir': {type: 'string'},
      username: {type: 'string'},
      days: {type: 'string'},
      permitted: {type: 'boolean'},
      help: {type: 'boolean', short: 'h'},
    },
  });
  if (values.help || !command) {
    console.log(usage);
    return;
  }
  if (command === 'compare' && files.length === 2) {
    output(compare(...await Promise.all(files.map(readJson))));
    return;
  }
  const imports = ['import', 'import-statistics', 'import-home'];
  const importing = imports.includes(command);
  const accountScoped = !['discover', 'home', 'import-home'].includes(command);
  if ((!importing && !['sync', 'discover', 'home', 'statistics', 'periods'].includes(command))
      || files.length !== (importing ? 1 : 0) || !values['data-dir']
      || (!accountScoped && values.days !== undefined)) {
    throw new Error('Invalid arguments. See --help.');
  }
  if (accountScoped && !/^[a-z0-9_-]{1,32}$/i.test(values.username ?? '')) {
    throw new Error('Supply a Chess.com username.');
  }
  const days = requestedDays(command, values.days);
  const directory = await privateDirectory(values['data-dir']);
  if (importing) {
    const body = await readJson(files[0]);
    const scope = requestScope(days[0], values.username);
    const record = command === 'import-home' ? homeSnapshot(body, 'manual')
      : command === 'import-statistics' ? statisticsSnapshot(body, scope, 'manual')
        : snapshot(body, scope, 'manual');
    output({snapshot: await archive(directory, record), coverage: record.coverage});
  } else {
    await live(command, directory, values.username, days, values.permitted);
  }
}

// Never print unexpected exception objects. They may include browser or HTTP diagnostics.
if (import.meta.main) main().catch((error) => {
  const message = error.constructor === Error && !error.code && !error.stack?.includes('playwright')
    ? error.message
    : error instanceof ProviderStop ? error.message : 'Aimchess PoC failed. Check arguments and local files.';
  console.error(message);
  process.exitCode = 1;
});
