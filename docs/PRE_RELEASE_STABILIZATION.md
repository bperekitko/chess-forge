# Pre-Release Technical Stabilization

## Status

Stage 08.8 Backup & Recovery passed code review, CI Quality #19 and manual acceptance and is accepted. This stabilization pass is preparing the approved MVP 0.1 scope for review. MVP 0.1 remains open, stage 08.9 has not started, and this work does not authorize or create a release.

## Functional Audit

The audit reviewed the implemented 0.1 path against [MVP](MVP.md), [Architecture](ARCHITECTURE.md), [Data Model](DATA_MODEL.md), [Training Planner](TRAINING_PLANNER.md), [Gamification](GAMIFICATION.md), [Backup & Recovery](BACKUP_RECOVERY.md), and [Testing](TESTING.md).

| Approved area | Audit evidence |
| --- | --- |
| Local data, migrations and rollback | SQLite WAL/foreign-key tests, migration preservation tests, backup-before-migration tests, and isolated upgrade runs. |
| Session state and interruption recovery | Timer/checkpoint/restart tests plus an isolated process-kill run that recovered the active session paused without adding downtime. |
| Calendar, streaks and consistency | Boundary, correction, rescheduling, duplicate-credit, empty-period and manual-history regression tests. |
| Bonus Mission | Template/resource access, rest-day credit, no duplicate daily credit, reset and historical correction regression tests. |
| Plan import and validation | Versioned schema fixtures, invalid input, stale preview, reference revalidation and transactional rollback tests. |
| Localhost security and instance locking | Host/origin/Fetch Metadata tests; live local requests accepted for `127.0.0.1` and `localhost`, rejected for foreign Host/origin; second process with the same data directory refused. |
| Backup, restore and export | ZIP and SQLite integrity checks, checksum/unsafe-entry rejection, migration compatibility, retention, rollback, restore gate, consistent export snapshot and automatic backup status tests. |
| Offline behavior | Playwright workflow blocks outbound browser requests; local API, planner, training and settings flows use the local app. |

No additional confirmed functional defects were found in the audited MVP paths. This conclusion is bounded by the automated and isolated manual scenarios listed here; it does not replace the remaining MVP product acceptance.

## Defects Fixed

1. **Clean server shutdown:** Ctrl+C completed application shutdown but surfaced a `KeyboardInterrupt` traceback and exit status 130. The launcher now treats SIGINT as a clean stop. A regression test covers the behavior, and the isolated launch exited with status 0 and no traceback.
2. **Pre-Update backup if `.venv` is absent:** an existing user database was not backed up when the virtual environment had been removed before reinstall. Installation now prepares the pinned Python environment first when needed, then creates the Pre-Update archive before frontend changes or startup migrations. The path was exercised against an existing isolated profile and session; the archive passed verification and contained both records.
3. **Repeated archive integrity work:** Settings refreshes backup status periodically. Previously each refresh recomputed checksums and SQLite integrity for every archive. Successful and failed validation results are now cached against file identity, mode, size and timestamps; changed files are revalidated. Retention and restore still force fresh verification, and restore always revalidates the selected archive.

## Ubuntu Installation and Lifecycle Validation

Validated on **Ubuntu 24.04.4 LTS**, Python **3.12.3**, Node.js **24.20.0**, npm **11.19.0**, and SQLite **3.45.1**. Test data was isolated under `/tmp/chessforge-stabilization-*`; the user's normal data directory was not read or modified.

- Clean installation from a temporary repository copy succeeded with `pip --require-hashes --only-binary=:all:`, `npm ci --engine-strict`, and the production Vite build.
- The application launched from its built frontend and served local health and workspace routes.
- `127.0.0.1` and `localhost` requests returned success. A foreign Host returned 400 and a foreign Origin returned 403.
- A second process using the same data directory was refused before startup.
- An isolated profile, schedule, plan and active session were created. After a forced process termination, restart preserved them and recovered the session paused; elapsed time did not include downtime.
- Ctrl+C after the shutdown fix exited cleanly.
- Updating an existing isolated installation created a verified Pre-Update backup and preserved profile and session data.
- Reinstalling with the existing isolated database but no `.venv` also created a verified Pre-Update archive and preserved the data.
- Offline browser scenarios are included in Playwright. No Windows or macOS validation was performed.

These are local Ubuntu validations, not a signed package, installer release, Windows/macOS compatibility claim, or full application-updater validation.

## Dependencies and Licensing

Python dependencies are pinned in `requirements.lock` with hashes and platform markers. Frontend dependencies are exact versions in `frontend/package.json` with integrity-locked resolutions in `frontend/package-lock.json`. The clean install used the repository lockfiles successfully. `pip check`, frontend build and the complete quality workflow are part of the validation below.

The installed Python package metadata reports MIT, BSD, Apache-2.0, MPL-2.0, Mozilla Public License 2.0, PSF-2.0 and combined Apache/BSD licenses. The frontend lockfile includes MIT, Apache-2.0, BSD, ISC, BlueOak-1.0.0, MPL-2.0, 0BSD and CC-BY-4.0 metadata (the latter is used for browser compatibility data). `python-chess` and Stockfish are not installed; both remain outside MVP 0.1. This was a metadata inventory, not legal advice or a complete notice audit. The repository has no project-level `LICENSE` or consolidated third-party notices, so distribution licensing and attribution remain open before public release.

## Performance and Resource Observations

- The clean local production build completed in approximately 0.13 seconds. Its generated JavaScript was 328.46 kB (97.45 kB gzip) and CSS was 44.45 kB (9.82 kB gzip).
- Unchanged backup archives are no longer decompressed and integrity-scanned on every Settings refresh. Restore performs a fresh full verification regardless of the cache.
- No production-sized database, large archive collection, long-running memory soak, or cross-platform performance benchmark was run. Backup archives and restore input remain capped at 1 GiB plus 1 MiB for the ZIP.
- The current repository installer retains Python test/type/lint packages and frontend build/test tooling in its local environment. A smaller packaged runtime is not part of this stabilization pass and should be considered with the future distribution design.

## Remaining Technical Risks and Readiness

- Ubuntu is the only validated operating system. `FileLock`, loopback binding, SQLite/WAL, installer behavior and path handling still need Windows and macOS validation before claiming support there.
- There is no project-level license or consolidated third-party notice file. Resolve licensing and attribution before distribution.
- The installer requires registry access. Core application use is offline after dependencies and assets have been installed.
- Session time is checkpointed during normal operation. A hard process kill can lose up to the latest checkpoint interval; unexpected downtime is not credited.
- Settings archive listing performs full verification when an archive is first encountered or its file fingerprint changes. Large archives can make that first listing take time; the result is cached for unchanged files. Restore always verifies again.
- This pass does not produce a signed installer, automatic updater, release tag or GitHub Release. Full update/rollback packaging remains outside MVP scope.
- Stage 08.2 still awaits visual acceptance. MVP 0.1 and stage 08.9 remain open.

**Technical readiness verdict:** the implemented MVP 0.1 foundation is technically stable for continued Ubuntu-based acceptance and release preparation. It is not a cross-platform or public-release sign-off. Resolve the project licensing/notice decision and complete remaining product acceptance before release.

## Quality Gates

Executed on Ubuntu 24.04.4 LTS:

| Check | Result |
| --- | --- |
| `pip check` | Passed; no broken requirements. |
| Ruff lint and format | Passed. |
| mypy strict checking | Passed. |
| pytest backend suite | 95 passed. |
| ESLint, Prettier, TypeScript | Passed. |
| Vitest | 22 passed across 7 files. |
| Production Vite build | Passed; 50 modules transformed. |
| Playwright | 9 passed, including offline behavior and Settings restore. |
| Clean install and repeat install | Passed in a temporary checkout. |
| Existing data with absent `.venv` | Passed; verified Pre-Update ZIP contained the existing profile and session. |

No Windows or macOS checks were run. Ubuntu-only validation and the remaining limitations above apply.
