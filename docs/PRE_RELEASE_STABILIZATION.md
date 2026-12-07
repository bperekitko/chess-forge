# Pre-Release Technical Stabilization

## Status

Stage 08.8 Backup & Recovery was accepted after code review, CI Quality #19 and manual acceptance. The sections below preserve the original stabilization evidence. The [stage 08.9 verification record](#v010-release-verification--stage-089) updates release readiness for v0.1.0.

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

No additional confirmed functional defects were found in the audited MVP paths. This conclusion is bounded by the listed automated and isolated manual scenarios. Final product acceptance is recorded separately in the [UI/UX closeout](UI_UX_AUDIT.md#d5--final-uiux-acceptance--approved).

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

The installed Python package metadata reports MIT, BSD, Apache-2.0, MPL-2.0, Mozilla Public License 2.0, PSF-2.0 and combined Apache/BSD licenses. The frontend lockfile includes MIT, Apache-2.0, BSD, ISC, BlueOak-1.0.0, MPL-2.0, 0BSD and CC-BY-4.0 metadata (the latter is used for browser compatibility data). `python-chess` and Stockfish are not installed; both remain outside MVP 0.1. This was a metadata inventory for the original stabilization work. The user later approved the tagged source distribution under the existing repository terms. The v0.1.0 release keeps the Inter and Lucide notices and obtains pinned dependencies separately through the installer.

## Performance and Resource Observations

- The clean local production build completed in approximately 0.13 seconds. Its generated JavaScript was 328.46 kB (97.45 kB gzip) and CSS was 44.45 kB (9.82 kB gzip).
- Unchanged backup archives are no longer decompressed and integrity-scanned on every Settings refresh. Restore performs a fresh full verification regardless of the cache.
- No production-sized database, large archive collection, long-running memory soak, or cross-platform performance benchmark was run. Backup archives and restore input remain capped at 1 GiB plus 1 MiB for the ZIP.
- The current repository installer retains Python test/type/lint packages and frontend build/test tooling in its local environment. A smaller packaged runtime is not part of this stabilization pass and should be considered with the future distribution design.

## Remaining Technical Risks and Readiness

- Ubuntu is the only validated operating system. `FileLock`, loopback binding, SQLite/WAL, installer behavior and path handling still need Windows and macOS validation before claiming support there.
- A project-wide license and licensing review for any future bundled distribution are outside the approved v0.1.0 source delivery.
- The installer requires registry access. Core application use is offline after dependencies and assets have been installed.
- Session time is checkpointed during normal operation. A hard process kill can lose up to the latest checkpoint interval; unexpected downtime is not credited.
- Settings archive listing performs full verification when an archive is first encountered or its file fingerprint changes. Large archives can make that first listing take time; the result is cached for unchanged files. Restore always verifies again.
- Signed installers, automatic updates and packaged rollback remain outside the approved MVP scope.

The original stabilization pass established technical readiness for Ubuntu-based acceptance. The updated verification below covers the tagged v0.1.0 source delivery.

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


## v0.1.0 Release Verification — Stage 08.9

The user accepted the MVP application and closed D5 by explicit manual acceptance. The additional comprehensive automated D5 audit was waived. The checks below cover release operations and standard regression testing. See the [UI/UX closeout](UI_UX_AUDIT.md#d5--final-uiux-acceptance--approved) for the separate acceptance record.

| Check | Result |
| --- | --- |
| Clean source installation | Passed on Ubuntu 24.04.4 LTS with Python 3.12.3, Node.js 24.20.0 and npm 11.19.0. The installer used hash-checked Python dependencies, the npm lockfile and the production Vite build. |
| Startup and local request boundary | The built app and health endpoint started on loopback. Both supported Host forms were accepted, foreign Host and Origin were rejected, the data-directory lock refused a second instance, and SIGINT shut down cleanly. |
| Abrupt process interruption | After SIGKILL, startup recovered the training session paused. The session resumed and its completed record remained in the isolated database. |
| Update and reinstall | The existing-environment path and a reinstall with the existing database and missing `.venv` both produced verified Pre-Update ZIPs. Profile, plan, completed session and exercise notes survived. |
| Backup and recovery | The manual, Pre-Update and Pre-Restore archives passed manifest, SHA-256, SQLite integrity and foreign-key checks. A disposable restore recovered the profile and completed history. JSON export retained the existing data and version. |
| Version and migrations | Frontend package and lockfile, FastAPI metadata, backup manifests and JSON export report 0.1.0. Installer and launcher use the same backend. The Alembic head remains `0009_bonus_sessions` and the archive format remains version 1. Standard regression tests cover migrations from earlier schemas. |
| Offline and quality | Playwright blocked outbound requests in the offline workflows. Ruff, mypy, dependency consistency, ESLint, Prettier, TypeScript, the production build, 95 pytest tests, 24 Vitest tests and 9 Playwright tests passed. |
| Source distribution | The release contains tracked source and documentation. Both upstream asset notices were verified in the Vite build. Dependencies are fetched separately from their registries. |

All installation, update and destructive restore checks used a temporary checkout and temporary data directories. Windows and macOS remain unverified. The [release page](https://github.com/bperekitko/chess-forge/releases/tag/v0.1.0) records the release commit and its CI result.
