import {randomUUID} from 'node:crypto';
import {constants} from 'node:fs';
import {mkdir, open, realpath, rename, rm, rmdir, stat} from 'node:fs/promises';
import {isAbsolute, join, relative, resolve, sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {MAX_BYTES} from './transport.mjs';

export const WEEK_MS = 7 * 24 * 60 * 60 * 1000;

function within(path, root) {
  const subpath = relative(root, path);
  return !isAbsolute(subpath) && subpath !== '..' && !subpath.startsWith('..' + sep);
}

export async function privateDirectory(path, repo = fileURLToPath(new URL('../..', import.meta.url))) {
  if (within(resolve(path), repo)) throw new Error('Data must be stored outside the repository.');
  // Resolve the existing parent before creating anything through an alias.
  const real = resolve(await realpath(resolve(path, '..')), resolve(path).split(sep).at(-1));
  if (within(real, repo)) throw new Error('Data must be stored outside the repository.');
  await mkdir(real, {mode: 0o700}).catch((error) => {
    if (error.code !== 'EEXIST') throw error;
  });
  const info = await stat(real);
  if (await realpath(real) !== real || !info.isDirectory()
      || (info.mode & 0o077) !== 0 || info.uid !== process.getuid()) {
    throw new Error('Data directory must be owned by the operator with private permissions.');
  }
  return real;
}

export async function readJson(path) {
  const file = await open(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const info = await file.stat();
    if (!info.isFile() || info.size > MAX_BYTES) throw new Error('Invalid JSON input size or type.');
    const buffer = Buffer.alloc(info.size + 1);
    const {bytesRead} = await file.read(buffer, 0, buffer.length, 0);
    if (bytesRead !== info.size) throw new Error('JSON input changed during reading.');
    try {
      return JSON.parse(buffer.subarray(0, bytesRead).toString('utf8'));
    } catch {
      throw new Error('Invalid JSON input.');
    }
  } finally {
    await file.close();
  }
}

export async function writeJson(directory, name, data) {
  const target = join(directory, name);
  const temporary = join(directory, randomUUID() + '.tmp');
  const file = await open(temporary, 'wx', 0o600);
  try {
    try {
      await file.writeFile(JSON.stringify(data, null, 2) + '\n');
      await file.sync();
    } finally {
      await file.close();
    }
    await rename(temporary, target);
  } finally {
    await rm(temporary, {force: true});
  }
  return target;
}

export function archive(directory, snapshot) {
  const prefix = snapshot.dataset === 'full_report' ? 'report' : snapshot.dataset;
  return writeJson(directory, `${prefix}-${randomUUID()}.json`, snapshot);
}

async function optionalJson(path) {
  try {
    return await readJson(path);
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
    return null;
  }
}

export async function withLiveLock(directory, test, work, now = Date.now()) {
  const lock = join(directory, 'live.lock');
  try {
    await mkdir(lock, {mode: 0o700});
  } catch (error) {
    if (error.code !== 'EEXIST') throw error;
    throw new Error('Aimchess live operation already locked.');
  }
  try {
    const stopped = await optionalJson(join(directory, 'provider-stop.json'));
    if (stopped) throw new Error('Provider stop recorded. Review it before another live operation.');
    const previous = await optionalJson(join(directory, 'last-attempt.json'));
    if (previous && !Number.isSafeInteger(previous.timestamp)) {
      throw new Error('Invalid synchronization state.');
    }
    if (!test && previous && now - previous.timestamp < WEEK_MS) {
      throw new Error('Normal synchronization is available at most once every seven days.');
    }
    return await work(() => writeJson(directory, 'last-attempt.json', {timestamp: Date.now()}));
  } finally {
    await rmdir(lock);
  }
}
