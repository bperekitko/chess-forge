import {createRequire} from 'node:module';
import {join} from 'node:path';
import {parseArgs} from 'node:util';
import {
  compare, object, periodEvidence, snapshot, statisticsInventory, trainingInventory,
} from './report.mjs';
import {archive, privateDirectory, readJson, withLiveLock, writeJson} from './storage.mjs';
import {ProviderStop, requestAimchess, withSession} from './transport.mjs';

const usage = `Usage:
  node tools/aimchess/cli.mjs sync --data-dir DIR --username NAME --permitted
  node tools/aimchess/cli.mjs discover --data-dir DIR --permitted
  node tools/aimchess/cli.mjs statistics --data-dir DIR --username NAME --permitted
  node tools/aimchess/cli.mjs periods --data-dir DIR --username NAME --days 14,30 --permitted
  node tools/aimchess/cli.mjs import --data-dir DIR --username NAME --days 14 INPUT.json
  node tools/aimchess/cli.mjs compare SNAPSHOT.json CHESSFORGE.json

--permitted confirms that provider terms and the operator's subscription allow every requested call.
The periods command accepts an ordered subset of 14,30,90,180,365 starting with 14.
Imports and reports are private local files. The compare command writes JSON to stdout.`;

const PERIODS = [14, 30, 90, 180, 365];
const print = (payload) => process.stdout.write(JSON.stringify(payload, null, 2) + '\n');

function requestedDays(command, input) {
  const values = (input ?? '14').split(',').map(Number);
  if (!values.every((value, i) => PERIODS.includes(value) && (!i || value > values[i - 1]))
      || (command === 'periods' && (values.length < 2 || values[0] !== 14))
      || (command !== 'periods' && values.length !== 1)
      || (['sync', 'statistics'].includes(command) && values[0] !== 14)) {
    throw new Error('Invalid reporting period selection.');
  }
  return values;
}

function requestScope(days, username) {
  return {days, service: 'SERVICE_CHESSCOM', time_class: 'rapid', username};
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
          if (command === 'discover') {
            const home = await requestAimchess('home', null, token);
            const inventory = trainingInventory(home, null);
            if (!inventory.home || Object.values(inventory.home).every((field) => field === null)) {
              throw new ProviderStop('Unexpected Aimchess home shape.');
            }
            const plan = await requestAimchess('plan', null, token);
            print(trainingInventory(home, plan));
            return;
          }
          if (command === 'statistics') {
            const scope = requestScope(days[0], username);
            const body = await requestAimchess('statistics', scope, token);
            const inventory = statisticsInventory(body, scope);
            if (Object.values(inventory.statistics).every((widget) => widget === null)) {
              throw new ProviderStop('Unexpected Aimchess statistics shape.');
            }
            print(inventory);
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
            if (command === 'periods' && report.reporting.days !== null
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

async function main() {
  const {values, positionals: [command, ...files]} = parseArgs({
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
    print(compare(...await Promise.all(files.map(readJson))));
    return;
  }
  if (!['sync', 'discover', 'statistics', 'periods', 'import'].includes(command)
      || files.length !== (command === 'import' ? 1 : 0) || !values['data-dir']) {
    throw new Error('Invalid arguments. See --help.');
  }
  if (command !== 'discover' && !/^[a-z0-9_-]{1,32}$/i.test(values.username ?? '')) {
    throw new Error('Supply a Chess.com username.');
  }
  const days = requestedDays(command, values.days);
  const directory = await privateDirectory(values['data-dir']);
  if (command === 'import') {
    const report = snapshot(await readJson(files[0]), requestScope(days[0], values.username), 'manual');
    print({snapshot: await archive(directory, report), coverage: report.coverage});
  } else {
    await live(command, directory, values.username, days, values.permitted);
  }
}

// Never print unexpected exception objects. They may include browser or HTTP diagnostics.
main().catch((error) => {
  const message = error.constructor === Error && !error.code && !error.stack?.includes('playwright')
    ? error.message
    : error instanceof ProviderStop ? error.message : 'Aimchess PoC failed. Check arguments and local files.';
  console.error(message);
  process.exitCode = 1;
});
