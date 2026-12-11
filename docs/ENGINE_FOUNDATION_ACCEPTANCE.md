# Engine Foundation Acceptance & Integration — Stage 09.2.5

## Status

Implementation and the recorded acceptance checks are complete. **Awaiting code review and user acceptance.** Engine Foundation is not finally accepted. Stage 09.3 has not started.

Stage 09.2.4 was accepted after review of `bdee09ddcc21917806c95f8f74ec60044775e0a5` and successful CI Quality #55. Stages 09.2.1–09.2.3 were previously accepted. This report records the Stage 09.2.5 integration pass and the remaining limitations; it does not replace user acceptance.

## Environment and engine identity

- Ubuntu 24.04.4 LTS, Linux 6.8.0-155-generic, x86-64.
- Intel Core i9-13900H: 14 physical cores, 20 logical threads, all 20 available in the main test process.
- Host RAM: 62.5 GiB. Main test host had no restrictive CPU or memory cgroup limit.
- Python 3.12.3, SQLite 3.45.1, Node 24.20.0, npm 11.19.0, Chromium from the pinned Playwright toolchain.
- Engine: official Stockfish 19 Linux x86-64 Universal, release `sf_19`.
- Publisher archive SHA-256: `9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f`.
- Executable SHA-256: `0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19`.
- Stockfish 18 was also acquired through the official release path to verify an available update and explicit rollback to Stockfish 19.

All install, restore, analysis and sustained-workload checks used disposable directories under `/tmp/chess-forge-acceptance-0925`. No production data or configuration was read or modified. No overheating was deliberately induced.

## Methodology and requirement traceability

| Stage | Acceptance area | Method and result |
| --- | --- | --- |
| 09.2.1 | Discovery, trusted external selection, official acquisition, archive digest versus executable fingerprint, update detection, rollback and repair | **Passed.** Controlled installer and failure fixtures plus real Stockfish 19 and 18 release operations. A copied external Stockfish 19 was explicitly selected and then rolled back to the managed installation. A deliberately damaged disposable managed executable stayed selected but unavailable until the official installer repaired it. |
| 09.2.1 | Missing, modified, incompatible, unvalidated, failed download, interrupted transfer, offline lookup and failure atomicity | **Passed in controlled tests.** Fixtures cover unavailable states, publisher digest mismatch/unavailability, unsafe archives, interrupted streams, offline release lookup and transactional rollback. No real network interruption was injected during the successful official downloads. |
| 09.2.1 | Interrupted managed-install publication | **Passed after remediation.** Startup tests simulate a process interruption before SQLite commit and after commit. Recognized old files are restored and redundant variant-specific copies can be removed after validation. Unknown files, symlinks and ambiguous recovery state are preserved and logged. |
| 09.2.2 | Legal positions and history, White-perspective centipawn and mate scores, legal PV, MultiPV, depth/node/time bounds, process reuse/reset, cancellation, timeout, crash recovery, concurrency and shutdown | **Passed.** Controlled UCI peers cover negative and partial cases; the full run enabled its native Stockfish integration test. Live API searches used legal supplied history and MultiPV, and the Chromium diagnostics panel returned a bounded legal variation. |
| 09.2.3 | Eco, Balanced, Performance, Maximum and Custom requested/effective Threads and Hash; unsafe custom rejection; persistence and UCI limits | **Passed.** Live Stockfish 19 returned the expected allocations on a 20-thread host. Balanced and Custom preferences persisted in backup/restore. Custom 1,024 threads was rejected with `unsafe_custom`. |
| 09.2.3 | Constrained resources and restore on a host with different effective CPU availability | **Passed for CPU affinity; memory-limit case covered by controlled fixtures.** A second instance ran under `taskset -c 0-3`, restored the same SQLite archive, required explicit engine revalidation and applied Balanced as 2 threads/256 MiB after a search. Maximum resolved to 4 threads. Custom 20 threads was rejected. No writable child memory cgroup was available for a live memory-limit run. |
| 09.2.3 | Benchmark confirmation, counterbalanced workload, progress, warm-up monitoring, warning/critical thresholds, cooldown, cancellation, timeout/failure recovery, history, staleness and recommendation freshness | **Passed.** One complete native benchmark and a second real run cancelled after 12 searches. Controlled tests cover critical termination during warm-up, missing/interrupted sensors, stale results, cancellation and cleanup. |
| 09.2.4 | Actual Engine workspace, browser integration, responsive layout, direct route, diagnostics and keyboard/focus | **Passed.** Actual local backend and Stockfish were used. Four viewports had no document-width overflow or page errors; keyboard tab movement, Escape focus restoration and bounded diagnostics were checked. Controlled E2E fixtures cover unavailable, loading, busy, error, confirmation, thermal warning, cancellation and history states. |
| 09.2.5 | Application integration, offline behavior, backup/restore and regressions | **Passed for executed local paths.** Overview health, Planner, Calendar, session history, Library, Game Sources summary, Settings and backup reads returned HTTP 200 during analysis and benchmark. A training session and backups remained available during analysis. A profile change conflicted with the active benchmark as required. Browser requests outside loopback were blocked during the visual check. |

Test evidence distinguishes controlled fixtures from native integration and manual API/browser checks. Controlled tests do not represent external-provider accounts or hardware sensors; native values below are from this host only.

## Native Stockfish benchmark

The protected API completed benchmark `547bd979-d07c-4750-a893-11fd38e8e0cf` on 2026-12-11 at 11:45:34 UTC. Methodology v2 ran four counterbalanced repetitions at depth 16 and MultiPV 1 over the fixed opening, middlegame and endgame positions. Each profile included warm-up searches. Threads and Hash matched the resolved requests on this host.

| Profile | Threads / Hash MiB | Median duration | Median NPS | Achieved depth | Median CPU | Peak engine RSS | Median available RAM | Peak observed temp | Timing variation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Eco | 5 / 128 | 118.35 ms | 6,632,894 | 16 | 24.5% | 516 MiB | 55.9 GiB | 96 °C | 14.5% |
| Balanced | 10 / 256 | 100.93 ms | 10,417,997 | 16 | 47.7% | 811 MiB | 55.7 GiB | 95 °C | 6.3% |
| Performance | 15 / 512 | 98.75 ms | 12,288,703 | 16 | 71.1% | 1,098 MiB | 55.4 GiB | 93 °C | 12.3% |
| Maximum | 20 / 1,024 | 190.44 ms | 13,598,434 | 16 | 93.2% | 1,914 MiB | 54.5 GiB | 95 °C | 11.7% |

The Intel `coretemp` driver exposed a 100 °C critical trip. The application warning threshold was 90 °C and stop threshold 98 °C. All four profiles recorded a thermal warning; the run completed below the application stop threshold. Accordingly, the result records an explicit **null recommendation** with `thermal_warning` exclusions. Balanced stayed selected. The thresholds are versioned conservative workload controls, not a universal CPU safety limit. Measurements are specific to this machine and ambient/competing load; NPS and nodes are supporting diagnostics and can vary with thread scheduling.

A second real benchmark was cancelled at 12/96 searches. The cancellation returned HTTP 204, left the completed benchmark record intact and left no active UCI engine process. This partial run was not recorded as a completed result.

## Sustained workload

The existing bounded single-position API ran a controlled Balanced workload for **905 seconds** against representative opening, middlegame and endgame positions, rotating the positions with `time_ms: 5000` and MultiPV 1. This completed the requested 15 minutes; the workload was not terminated early.

- 178 completed analyses; median search duration 5.015 s, maximum 5.018 s; no search errors or timeouts.
- Median sampled host CPU utilization: 50.8%.
- Peak sensor reading: 96 °C on `coretemp/hwmon5/Core 16`; the matching 100 °C hardware critical trip produced a 98 °C application stop threshold. The stop threshold was not reached. The monitor recorded 960 warning-level samples at or above the 90 °C warning threshold.
- The Stockfish child process remained present with a stable PID through the run. Process count stayed at two matching processes (backend plus one Stockfish child); no restarts or orphaned child processes were observed.
- Stockfish RSS rose from about 831,280 KiB to 831,964 KiB (about 812 MiB); backend RSS was about 3.5 MiB. No progressive memory growth or resource exhaustion was observed.
- During 22 rounds of concurrent endpoint checks, every operation returned HTTP 200. Median/max latency in milliseconds: health 2.5/3.6; Planner context 3.1/4.7; today's mission 5.1/7.0; Calendar dashboard 10.7/75.6; session history 3.5/3.9; Library 3.4/5.0; Game Sources summary 2.8/3.4; Settings configuration 2.7/3.5; backup status 2.6/6.6; engine status 76.1/85.0. A concurrent backup completed with HTTP 201. These are local observations, not product latency targets.

## Backup and recovery

The disposable primary database created and restored a ZIP backup containing exactly `manifest.json` and `chessforge.sqlite3`. The engine installation references, Balanced profile, saved Custom values and completed benchmark history were present after restore; the engine executable and release archive were not included. JSON export contained the engine tables and benchmark result and no ELF binary bytes.

Restoration marked the managed engine reference unvalidated. Explicit rollback/revalidation succeeded. On the four-CPU-affinity instance, restoring the same archive again resolved Balanced to 2 threads after UCI verification and Maximum to 4 threads. The earlier-schema migration and data-integrity paths are covered by the full backup test suite, including SQLite integrity and foreign-key validation. Restore was not attempted against any user data directory.

### Managed installation recovery

An abrupt termination can occur after the old managed directory is renamed to `.recovery-*` but before the new directory and SQLite selection are both durable. That could leave the selected executable missing or mismatched after restart, so the accepted orphan-directory debt required remediation before Engine Foundation could be closed.

New recovery directories use `.recovery-<variant>--<nonce>`. Startup scopes them to the exact release and variant and checks the executable fingerprint against SQLite. It checks both directories for unexpected entries and symlinks before cleanup. A recognized recovery can restore an interrupted publication. Cleanup of a redundant recovery requires a valid destination for that exact variant.

Legacy nonce-only directories are eligible for restoration only when the release has one registered destination and the recovered fingerprint matches it. Startup preserves legacy copies beside valid destinations, multiple matching copies, and recovery binaries whose fingerprints are no longer registered after a commit. These cases are logged for manual review. Regression tests cover both transaction boundaries, sibling variants, shared fingerprints, unknown files, and symlinks. No migration or backup schema change was needed.

## UI and accessibility evidence

The approved visual reference remains `../chess-forge-mockups/EnginePrototype.html`; the shared production sidebar is preserved. Real-backend Chromium captures and checks are stored in `../chess-forge-audit/09.2.5/`:

| Viewport | Prototype | Production | Document width |
| --- | --- | --- | ---: |
| 1440 × 900 | [Prototype](../../chess-forge-audit/09.2.5/prototype-1440x900-viewport.png) | [Production](../../chess-forge-audit/09.2.5/production-1440x900-viewport.png) | 1440 px |
| 1280 × 720 | [Prototype](../../chess-forge-audit/09.2.5/prototype-1280x720-viewport.png) | [Production](../../chess-forge-audit/09.2.5/production-1280x720-viewport.png) | 1280 px |
| 390 × 844 | [Prototype](../../chess-forge-audit/09.2.5/prototype-390x844-viewport.png) | [Production](../../chess-forge-audit/09.2.5/production-390x844-viewport.png) | 390 px |
| 320 × 800 | [Prototype](../../chess-forge-audit/09.2.5/prototype-320x800-viewport.png) | [Production](../../chess-forge-audit/09.2.5/production-320x800-viewport.png) | 320 px |

The production document width matched each viewport, the Engine tab was selected and no browser page errors were recorded. The 1440 × 900 diagnostics capture shows a real bounded UCI result. Playwright verified direct navigation, tab-arrow navigation and focus restoration after Escape. The complete browser suite passed all 16 tests, including accessible names and announcements covered by existing checks. A standalone axe-core scan was not repeated because axe-core is not a project dependency; the Stage 09.2.4 scan reported zero WCAG A/AA violations for its sampled states. Full screen-reader and real-device review remains unverified.

## Complete quality suite

Final local verification after the recovery fix:

- Backend: 259 pytest tests passed, including the native Stockfish test; `pip check`, Ruff lint, Ruff formatting and mypy passed.
- Frontend: 28 Vitest tests passed; ESLint, Prettier, TypeScript and production build passed.
- Browser: 16 Playwright tests passed with loopback access; external requests are blocked by the offline browser checks.

GitHub Actions [Quality #56](https://github.com/bperekitko/chess-forge/actions/runs/48783886881) completed successfully for implementation commit `b9af02223789e322e41439d53266093512ffcff7`.

The recovery review follow-up passed 264 backend tests, including native Stockfish, and 28 frontend unit tests. Dependency, lint, formatting, type and production build checks also passed.

## Unverified items and limitations

- Live memory-cgroup restriction was not available on the test host. Cgroup v1/v2, quota and memory-budget constraints are exercised by controlled hardware fixtures; a live four-CPU affinity restriction was verified.
- No real Chess.com or Lichess account was configured, so external provider synchronization was not initiated. Local Game Sources and training operations were exercised; the providers' controlled offline and lifecycle cases are covered by automated fixtures.
- Sensor absence, interrupted readings, fallback thresholds, and critical termination were verified with controlled sensor fixtures. This host had readable Intel `coretemp` critical trips.
- A separate automated axe-core scan and assistive-technology screen-reader pass remain unverified for this acceptance stage.
- The single-machine benchmark cannot calibrate **Proposed** recommendation thresholds. Thermal warning excluded every profile, so this run intentionally produced no actionable profile recommendation.
- Supported real-engine acceptance here applies to Ubuntu Linux x86-64 only. Windows and macOS remain unverified.

## Readiness assessment for Stage 09.3

The Engine Foundation interfaces, local lifecycle, bounded UCI service, resource validation, benchmark storage, cancellation, restore coordination and Settings workspace are implemented and passed the recorded verification. The remediated managed-install interruption is covered at both transaction boundaries. The technical foundation is **ready for code review as the dependency for Stage 09.3**, subject to user review and acceptance of this report. Stage 09.3 remains unstarted and requires separate authorization.

Outstanding acceptance is code review and explicit user acceptance of Stage 09.2.5. Engine Foundation must not be marked finally accepted before that decision.
