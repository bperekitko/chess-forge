# Testing and Quality Strategy

## Status — Approved

The strategy below applies incrementally to functionality included in each approved release. Stage 08.1 establishes the initial backend, frontend and browser checks with GitHub Actions.

## Testing & Quality Assurance — Approved

Testing categories:

- Unit tests.
- Integration tests.
- Component tests.
- End-to-end tests.
- Regression tests.
- Stockfish integration tests.
- Migration tests.
- Backup and recovery tests.

Prioritize:

1. Data integrity and recoverability.
2. Correctness of chess-analysis integration and interpretation.
3. XP and streak calculations.
4. Timer behavior and training history.
5. Game and plan import.
6. Competency verification.
7. UI behavior.

Use GitHub Actions for automated quality checks and tests.

Test applicable functionality without depending on live external services. Use controlled fixtures or mocks for normal automated API-integration testing, supplemented by explicit integration verification.

Implementation workflow:

1. Approved requirements and acceptance criteria.
2. Implementation.
3. Automated tests.
4. Linting, type checking and regression checks.
5. Commit and push.
6. Review against requirements.
7. User acceptance.

Definition of Done:

- Meets approved requirements.
- Relevant automated tests pass.
- No known blocking regressions.
- Applicable linting and type checks pass.
- Documentation is updated.
- Data integrity is verified.
- User acceptance is obtained.

Do not impose an arbitrary global test-coverage percentage. Prioritize critical rules and edge cases.

## Release Applicability and Current Validation

[MVP 0.1](MVP.md) requires tests of relevant onboarding, JSON plan validation/import/approval, scheduling, timer/session recovery, history corrections, streaks, persistence, migrations, backup/restore, offline behavior, and UI. Stockfish, game synchronization, XP, mastery assessment, and automated reviews are later-release functionality; their dedicated tests become applicable when those features are implemented.

Linux, Windows, and macOS are target platforms; Ubuntu is the initial development/test environment. Official support requires validation on each platform. Foundation versions were verified on Ubuntu. Verify additional dependencies before implementing the stages that need them.

Use [Data Model](DATA_MODEL.md) and [Architecture](ARCHITECTURE.md) for integrity/recovery constraints. Exact fixtures, test cases, CI commands, cross-platform matrices, and performance budgets remain TBD. Do not select missing domain thresholds or scoring semantics merely to make tests pass.

Stage 08.1 checks cover SQLite initialization and migration, the local HTTP boundary, component rendering and connection status, and startup in Chromium with external browser requests blocked.


## Foundation Checks

After running `bash scripts/install.sh` from the repository root:

```bash
.venv/bin/python -m pip check
.venv/bin/ruff check
.venv/bin/ruff format --check
.venv/bin/mypy
.venv/bin/python -m pytest
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
npm exec --prefix frontend -- playwright install chromium
npm --prefix frontend run test:e2e
```

The Chromium download is a test prerequisite. Browser tests launch the built app with temporary data. The offline test blocks external requests and reads the real health endpoint. Other browser checks cover direct routes, refresh, history, keyboard focus, narrow desktop layout and automatic recovery after a failed health request. Backend tests verify that unknown API, asset and workspace paths retain their HTTP errors and that shell routes enforce the local request boundary. CI also installs the Chromium system dependencies. Automated checks and application acceptance are tracked separately.

## Pre-Release Lifecycle Validation

Before MVP 0.1 release, validate the Ubuntu installation flow in a temporary checkout and temporary data directory. Cover first installation, launch/health/shutdown, same-directory single-instance rejection, update with existing data, update with an existing database and missing `.venv`, verified Pre-Update contents, and restart after an abrupt process interruption. Check both loopback hostnames and foreign Host/Origin rejection. Do not use the normal user data directory for destructive or update tests. Record only platforms actually exercised; Windows and macOS support remains unverified until separately tested. See [Pre-Release Technical Stabilization](PRE_RELEASE_STABILIZATION.md) for the current audit and results.


Stage 08.3 adds tests for onboarding and Settings with the real local API, offline browser requests, recovery from save failures, and queued edits. Backend checks cover atomic rollback, duplicate create requests, configuration persistence on restart, stale writes and migration from the 08.2 schema with the pre-migration snapshot.

Stage 08.4.1 covers library seeding across restarts, persisted edits and archiving, validation, search and filters, local request checks, and transaction rollback. The migration test starts at 08.3 with saved configuration and verifies the pre-migration snapshot. Chromium tests use the real local resource API with external network requests blocked, including a controlled new-tab navigation to a resource.

Stage 08.4.2 verifies transactional plan revisions, stale writes, one active plan, mission dates and budgets, template snapshots, resource access and archive handling, local date resolution and restart persistence. The migration test starts at 08.4.1 with existing configuration and resources and verifies the pre-upgrade snapshot. A separate temporary Playwright instance exercises program creation, template reuse, mission reordering, activation, Overview and an approved date-specific adjustment with external browser requests blocked.

Stage 08.4.3 checks v1 schema generation and sample files, context accuracy and privacy, invalid inputs, stale approvals, assignment-specific checks, transaction rollback, retry receipts and both mission-move regressions. Playwright downloads the context, verifies invalid and cancelled imports, and imports into an isolated demonstration profile with external requests blocked.

Training Context Export v2 adds checks for the generated schema and demonstration fixture, latest corrected training outcomes, source and engine metric parity, aggregate weak points, supported grouped endgames, zero versus null, omission of individual evidence, cache invalidation and redaction of feedback and analytical metadata. The same browser workflow downloads v2 and previews and approves a separate plan v1 file.

The 08.4.3 audit adds direct API and browser checks for destination-specific resource confirmation, plus export regression tests for inactive campaign associations and resource URL/reference privacy.

Stage 08.5 uses a controllable monotonic clock for API timer tests and fake browser timer functions for the expiration announcement. It checks state transitions, duplicate starts, stale commands, active versus paused time, restart checkpoints, exercise records, plan revisions, completion math, and migration from the import schema. Chromium exercises the real Overview flow against an isolated demo database with external requests blocked.

## Stage 08.5 Manual Acceptance Checklist

1. Open Overview on a day with a mission. Click **Start Training** once and confirm that the first exercise and its countdown appear immediately. Open Overview in a second tab and confirm that it shows the same session.
2. Check the instructions, completion criteria, result metrics, and repetition rules for an exercise that defines them. Open its resource link and check the destination.
3. Pause the timer, wait a few seconds, then resume. Verify that paused seconds are excluded. Let an exercise reach zero and confirm that overtime continues until you choose an action.
4. Enter a result, difficulty and notes. Refresh Overview immediately and check that the entries and current timer state return. Complete the exercise early and verify that the next timer starts.
5. Under **Adjust remaining exercises**, change a duration, reorder two items and skip one. Check the updated queue and confirm in Training that the original plan has its original order and durations.
6. Stop and restart ChessForge during an active exercise. Verify that Overview restores it paused with the saved progress and no downtime added. Resume and finish.
7. For a partial run, leave at least one exercise unfinished and confirm **End session early**. Check the completed, skipped and unfinished groups, recorded fields, original planned duration and budget, active time, and completion percentage.
8. On a separate mission, complete every exercise. Verify the Completed summary and compare credited original minutes with the original budget. Refresh and verify that the finished mission cannot start again.

The 08.5 audit adds API coverage for editing a reordered execution and the presence cutoff, Chromium coverage for unsaved records across reload and navigation and for last-tab recovery, and component coverage for the background presence tick, one-shot audio, mute and unavailable audio.

Reset regressions cover completed and partial sessions, confirmation and cancellation, restarting with a clean record, deleted and replaced missions, preservation of another finished session, and rollback when session deletion fails.

### 08.5 Follow-up Checks

1. Edit a result or note, move the current exercise down, and move it back. Verify the record is still present after refreshing.
2. Open the running session in two tabs and close one. With the other open in the background, verify the timer continues. Close the last session tab, wait at least six seconds and reopen Overview. Verify the session is paused.
3. Enable timer sound, open the training resource in another tab and let the timer reach zero. Verify a single tone and continued overtime. Mute the sound and verify the next countdown expires silently. Try audio with autoplay blocked and verify the visual announcement remains available.

## Stage 08.6 Manual Acceptance Checklist

1. Open **Calendar**. Switch between **Week**, **Month**, and **Year**. Use both arrows in each view, then **Today**. Check a week crossing a month or year boundary and a leap-year February.
2. Select a day in each view. Check date and state, original mission, exercise names, durations and instructions. Check the five legend entries against days with completed, partial, missed, planned and rest activity.
3. Start today's mission in **Overview**. In **Calendar**, verify the day remains Planned and its session displays In progress. Pause it and verify that active time excludes time spent paused.
4. Finish the session. In **Calendar**, correct active time, exercise outcome, result, notes and difficulty. Confirm that daily status, completion and period statistics update. Expand **History of changes** to see previous values and timestamps.
5. On a past Missed day, use **Record past training**. Confirm that the entry is marked Manually recorded and that recording the same mission twice is unavailable.
6. Reschedule an unexecuted mission. Check that taken dates, unavailable resources and insufficient budgets are rejected. For a rest-day move, explicitly approve a date-specific budget and confirm any required resource access. Verify provenance on both dates and a single scheduled obligation.
7. Change the active program or weekly availability. Earlier published days and their completion state should stay stable. Select a period with no due missions and verify overall completion is shown as a dash.
8. Reset a finished timer session from **Overview**. Verify that its results and corrections disappear from **Calendar**, other sessions remain, and the current scheduled mission can restart.
9. Open an existing 08.5 database. Confirm that initialization completes, creates the pre-migration backup, and preserves logged exercises, records, times and original plan revisions.

## Stage 08.7 Manual Acceptance Checklist

1. Open Overview with a configured campaign, rating and scheduled mission. Compare layout, typography, spacing and hierarchy with the approved dashboard mockup. Check keyboard navigation and a narrow viewport.
2. Start today's mission from Overview. Pause, resume and finish it. Verify the summary, weekly progress, current and longest streak, active time and lifetime sessions. Reload and verify persisted results.
3. Finish a mission partially at exactly 50% and verify the streak holds without growing. Check a lower partial result, a missed day, a weekend without obligations, and today while a session is unfinished.
4. Move an unexecuted mission within the week, move it again, and finish it in the final slot. Check one weekly obligation and one credit. Repeat with an expired destination and a move to a later week. Check continuity and the original week's totals.
5. Record a previous mission manually, correct its outcomes and active time, and reset a finished timer session. Open Overview after each change and check the recalculated metrics.
6. Verify weekly completion includes future missions this week, monthly consistency includes only dates through today, and perfect weeks count only after Sunday. Check local midnight, a new month and a year boundary.
7. Verify the seven-day strip, annual heatmap and activity legend match Calendar. Check that empty denominators and missing profile values produce no percentages or fabricated ratings, and verify core behavior with outbound traffic blocked.

### Bonus Mission acceptance checklist

1. Open Overview on a rest day without an active program or campaign. Verify the default daily budget, choose a shorter duration, preview, regenerate and cancel. Check that history and metrics stay unchanged.
2. Check selection with archived, inaccessible and too-long templates. Verify an empty candidate set gives a clear explanation and changing access between preview and start rejects the stale selection.
3. Start a bonus. Pause, reload, resume and finish with result, notes and difficulty. Check recovery and the labeled Calendar record.
4. Finish a bonus on a rest date and one after a completed regular mission. Verify one streak credit per date, unchanged scheduled-mission completion and increased lifetime totals.
5. Finish a bonus early or skip an exercise. Verify it does not break the streak. Correct and reset bonus history, then verify the recalculated totals and preserved regular records.

## Stage 08.8 Manual Acceptance Checklist

1. Open Settings. Verify Configuration still autosaves and that both tabs work by keyboard and on a narrow screen. Confirm the main navigation retains the existing set of destinations.
2. Create a manual backup. Verify its timestamp, type, size, latest-success status and location. Change the backup location to an existing external folder, create another backup and verify the first archive is still present.
3. With the new drive disconnected, try a backup. Verify a useful error appears and earlier archives remain available when the drive is reconnected. Check the persisted location, policy and retention after restarting.
4. With known profile and training records, create a backup, edit the data, validate the listed backup, and cancel. Check that the edit remains. Confirm restoration on a second attempt. Verify reloaded history and a Pre-Restore archive of the edited state.
5. Repeat with an older compatible ZIP chosen from disk. Verify a modified ZIP is rejected and an unfinished timer prevents confirmation. Finish the timer and verify restoration succeeds.
6. Set low automatic retention values and verify daily, weekly and monthly archives occur once per local period as applicable. Verify only the intended types are pruned and manual archives remain.
7. Download Export All Data while offline. Inspect configuration, identifiers, session and correction records in the JSON. Verify ZIP restoration rejects the JSON file.

## Stage 09.1.1 Game Data Foundation

Backend integration tests cover the released v0.1.0 schema with representative profile, plan, session and history data, pre-migration ZIP, and older ZIP restore. Use prepared standard-chess records to verify full move and source round trips, null metadata, uniqueness during concurrent writes, atomic rollback, SQL constraints, deletion and diagnostic exclusion. Exercise the Backup & Recovery service to verify inclusion of the new tables in ZIP backup/restore and JSON export. Source contract verification is documented separately from these offline tests. See [Game Intelligence](GAME_INTELLIGENCE.md#source-contracts-and-proposed-import-policies).

The read consistency regression commits a cascading deletion on a separate connection after the game row is read and before the move and source queries. The in-flight read returns the complete original game. A fresh read observes the deletion.

## Stage 09.1.2 PGN Import

Offline fixtures cover multi-file and multi-game imports, UTF-8 and BOM, Windows-1252 and ISO-8859-1, standard/custom positions and both colors, castling, en passant, promotion and nested variations. Verify exact source PGN, nullable time/rating data, reported clock annotations, invalid token and variant reporting, user confirmation, and file and batch limits.

Test exact repeats and renamed files, matching moves from separate dates, ambiguous links, conflict preservation, repeated confirmation, expiration, cancellation, concurrent writes, rollback and explicit re-import after deletion. Exercise loopback API validation and restore invalidation with ASGI fixtures. Compare the training data before and after import, then verify archive and export behavior. See the [PGN API contract](GAME_INTELLIGENCE.md#0912--pgn-import).

Review regressions verify correct and contradictory results for checkmate, stalemate and automatic draws, plus preservation of off-board results and a non-terminal main line with a mating variation. Verify confirmed links across rating differences, exact re-import after linking and continued rejection of hard identity and playing-color conflicts.


## Stage 09.1.3 Chess.com Integration

Automated coverage uses deterministic HTTPX transports. Verify account confirmation and changes, initial filters and UTC end-time selection, month boundaries, late records, incremental results, conditional requests, timeouts, offline startup, retry, interrupted jobs and concurrent start rejection. Cover both player colors, unsupported variants, illegal or missing PGN, final FEN checks, optional metadata, duplicates, review decisions, suppression and explicit restore across account changes. Test migration from the PGN schema, pre-update ZIP contents, full export and restoration of confirmed account, archive and review records. Validate the public contract independently with bounded requests to representative real archives. See [Game Intelligence](GAME_INTELLIGENCE.md#0913--chesscom-integration).

Review regressions simulate username reassignment, cancellation during player validation, reconfirmation of the original or replacement account, and continued suppression during an account identity mismatch. Restoration tests reopen previously skipped, linked and kept reviews after an account switch and verify that an archive timeout, a write rollback or an occupied provider identifier leaves suppression in place.


The Chess.com PGN Link regression covers matching UUIDs, mismatched UUIDs, absent UUIDs, wrong game types and foreign hosts. A legacy checkpoint test verifies that synchronization fetches historical archive bodies again and retains stored notes. A bounded public API check on 2026-12-10 normalized all 219 games in the Hikaru December archive and the 23 November games in the Erik archive, including Daily and rated Rapid. The adapter excluded one cross-month mirror from the second response.


## Stage 09.1.4 Lichess Integration

Both online providers have regression fixtures for Rapid at 10+0, 10+5, 15+5 and 15+10. The Chess.com test also includes 2+12, which qualifies through increment. The Lichess test verifies that 30+0 classified as Classical stays outside its Rapid selection.

Use deterministic HTTPX streams for anonymous account confirmation, reassignment, latest-eligible selection, inclusive UTC dates, incremental overlap and ties. Interrupt streams mid-record and after a committed record to verify cursor replay. Include malformed NDJSON and PGNs, unsupported variants, rate limits, timeouts, missing clocks and Black-start alignment. Check verified links, exact-ID conflicts, ambiguous decisions, canonical preferences, explicit restoration and linked-provider deletion. Run providers simultaneously and restore a database during both background requests. Confirm the application starts offline, training stays available and migration, ZIP recovery and full export retain committed records. Run the existing Chess.com and PGN suites.

Perform bounded live checks separately. On 2026-12-08 the public German11 profile and NDJSON stream imported three completed games into a temporary database. The sample included both user colors, time forfeiture and centisecond arrays with one extra observation beyond the final move. The single-game endpoint returned the expected ID, PGN and clocks. Verify Black-start alignment independently against the official exporter source and deterministic fixtures. See [Lichess contracts](GAME_INTELLIGENCE.md#0914--lichess-integration).

Review regressions simulate late-finishing correspondence games in different historical windows, rotation and wrap, the initial selection floor, repeated imports and interrupted historical streams with tied creation timestamps. Clock coverage distinguishes missing readings from conflicts and verifies that a Black-start alignment anchor can preserve valid plies despite a later disagreement. Persist original clock evidence and per-ply warnings when a canonical reading is unavailable.

## Stage 09.1.5 Game Sources interface

Chromium verifies keyboard Settings navigation, focus return, provider confirmation, filter editing, background synchronization and retry states. Controlled provider fixtures cover source evidence, blocked candidates and all suppression restoration outcomes. The real loopback backend verifies file limits, multi-file PGN preview and confirmation, duplicate and conflict decisions and database recovery during an open preview. Backend tests verify unique counts, provider overlap, backend upload limits and recovery revision changes. Capture the desktop and narrow Settings views with `CHESSFORGE_SCREENSHOTS` and the Game Sources Playwright specification.


Review regressions simulate a background review count change while an older provider page and candidate are selected. Check that the other provider is unaffected and unchanged counts leave queue requests idle. Cover deadlines before response headers and during body reads, plus cleanup on navigation. Chromium holds a real PGN confirmation response after the database commits, advances the browser clock, and verifies that the retry uses the same decisions and adds each game once.

## Stage 09.1.6 Acceptance and Integration

**Status** — Accepted by the user after Quality #46. Stage 09.1.5 was accepted after manual verification and [Quality #45](https://github.com/bperekitko/chess-forge/actions/runs/48538751873) completed successfully for `80bfe794`.

### Coverage and findings

| Requirement | Verification |
| --- | --- |
| Source setup and selection | Chess.com and Lichess integration tests cover explicit account confirmation, stable identity changes, the initial 100 rated Rapid default, custom filters, chronology, archive and timestamp boundaries, repeated sync, and late-arriving games. A shared SQLite test imports a local PGN and concurrently links both online observations using independent URLs. |
| Local PGN and conflict resolution | PGN parser, confirmation and browser tests cover multi-file selection, encoding, explicit color, legal custom starts, malformed records, conflicting metadata, expired previews and replay of the same confirmation after an uncertain response. Online review tests cover explicit link, keep separate and skip, including stale, occupied or incompatible candidates. |
| Canonical data and provenance | Check source uniqueness, both player colors, SAN/UCI/FEN replay, ratings and time controls, provider timestamps, nullable observations and per-ply clocks. The shared-game test verifies both online PGNs and the annotated local PGN, unchanged notes and diagnostic exclusion, plus atomic suppression of both online IDs and explicit restoration. Run SQLite integrity and foreign-key checks. |
| Interruption and recovery | Controlled transports cover offline startup, timeouts, rate limits and retries, interrupted archives and NDJSON, restarting a worker at its saved checkpoint, and a database restore while both providers have pending replies. Create and export a backup while both jobs are active, then verify the restored tables and that stale observations cannot write into the restored database. |
| Migration and Training Foundation | Generate the source database and ZIP with the tagged v0.1.0 code (`0009_bonus_sessions`), including a profile, custom resource, plan and session record. Upgrade and restore it into `0012_lichess`. All 19 original export tables match, every new game table starts empty, and SQLite checks pass. The full backend and Chromium suites exercise profile, plans, daily and bonus missions, session timers and restart, calendar/history, statistics, library, and backup/recovery. |

The initial 5,000-game rehearsal reproduced `SQLITE_BUSY` when PGN and both providers raced for the database writer. The first import-only coordination pass also exposed an uncoordinated timer checkpoint. Provider writes, PGN confirmations, and regular and bonus session mutations now take the same per-engine write reservation before opening their SQLite transaction. Existing SQLite locking, checkpoints, restore gating and WAL readers retain their roles. A deterministic regression holds a PGN write beyond a deliberately short SQLite busy timeout and verifies that the waiting online write and training checkpoint complete while reads stay available.

A separate bounded smoke test used the real public endpoints and an empty disposable database. Chess.com imported one rated Rapid game from Erik's November 2026 archive. Lichess imported two completed games from German11's public export. A local PGN added a fourth game. Both online jobs completed without record errors or warnings.

The final local quality run passed 205 pytest tests, 28 Vitest tests and 11 Chromium tests. Dependency checks, Ruff lint and formatting, mypy, ESLint, Prettier, TypeScript checking and the production frontend build all passed. The run used an isolated copy of the delivery changes.

### Performance

Measured on Ubuntu 24.04.4 LTS x86-64, Intel Core i9-13900H (20 logical CPUs), 64 GB RAM, Python 3.12.3, SQLite 3.45.1 and Node 24.20.0. Use a fresh process and temporary WAL database for each corpus. Fixtures use 24 legal plies per game, split 40% Chess.com, 40% Lichess and 20% PGN. Initial provider sync and PGN preview/confirm run concurrently, with PGNs in batches of at most 100. A regular training session runs throughout initial import. The incremental run adds one recent game per provider. The benchmark excludes fixture-generation time from timed imports. It makes no public API calls.

```bash
for count in 100 1000 5000; do
  PYTHONPATH=. .venv/bin/python tests/benchmark_game_import.py "$count"
done
```

| Logical games | Initial wall time | PGN done from start | Incremental wall time | Chess.com archives checked | Lichess records scanned | SQLite | Peak process RSS |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 0.385 s | 0.121 s | 0.165 s | 1 | 41 | 1.09 MiB | 99.70 MiB |
| 1,000 | 3.765 s | 0.494 s | 1.258 s | 3 | 297 | 7.91 MiB | 128.53 MiB |
| 5,000 | 32.428 s | 3.395 s | 1.635 s | 3 | 297 | 38.07 MiB | 154.82 MiB |

Each incremental run wrote exactly two new games. Lichess opened two windows per run. Chess.com fetched one archive for the smallest corpus and three per run for the larger corpora. The final database sizes include the two new games and reflect the file after the app closes. RSS includes the fixture process and HTTP stubs.

| Logical games | Settings median / p95 | Training read median / p95 | Timer heartbeat median / max | Settings and training read samples each |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 6.91 / 8.00 ms | 8.83 / 44.37 ms | 56.38 / 56.38 ms | 4 |
| 1,000 | 5.78 / 239.72 ms | 7.11 / 39.99 ms | 90.29 / 130.64 ms | 37 |
| 5,000 | 6.49 / 13.86 ms | 5.17 / 9.84 ms | 250.84 / 474.69 ms | 346 |

Settings timing includes the summary and both provider status requests. Training timing covers the calendar dashboard on the local backend. The timer column measures the same keep-alive write used by the browser presence stream. The session continued to run and accumulate time. At idle with an empty corpus, median Settings and training reads were roughly 3–5 ms and median heartbeat was under 2 ms. The measurements are local ASGI latency and do not include browser rendering or provider networks. The 100-game load is brief, with four read samples and one heartbeat. Chromium verifies the interactive workflows separately. These single-run fixtures are representative checks rather than latency guarantees.

### Analysis readiness and manual acceptance

- Imported standard-game histories are ready for a future analysis reader. Preserve the authoritative PGN and provider evidence. Read required fields from the same database snapshot, respect diagnostic exclusion, and carry unknown ratings, times and clocks as unavailable.
- Existing limits remain relevant. Online history is bounded by the initial selection and provider reconciliation windows. Ambiguous source identity still needs review. Some incomplete or contradictory upstream records stay unavailable. PGN previews and receipts expire and are cleared on restart or restore. Large corpus measurements use multiple supported PGN batches.
- On the target desktop, verify startup and manual sync against a confirmed account for each provider, then run one training exercise with synchronization active. Import an annotated multi-game PGN twice and verify duplicate counts. On a disposable database, resolve one review, explicitly restore one intentionally deleted game, and inspect a ZIP restore and JSON export.
- Provider/schema revisions, derived analysis after deletion, and diagnostic scoring remain separate decisions. The development push is separate from public release authorization and licensing review.

## Stage 09.2.1 Stockfish Discovery and Installation

Acceptance tests use controlled GitHub HTTPX streams, temporary SQLite, fixture tarballs and a disposable UCI peer. Verify discovery order, explicit confirmation, platform and CPU features, stable release metadata, timeouts, interrupted streams, GitHub redirect restrictions, publisher digest checks and rejected archive entries. When a release omits the publisher digest, verify the release and installation APIs explicitly report `archive_verification: unavailable` while retaining the distinct local executable fingerprint. Verify UCI identity, readiness, shutdown, timeout and process cleanup. Exercise activation rollback on failure, replacement only after validation, repair and reinstallation when an existing managed release directory has a missing or corrupted executable, version rollback, fingerprint changes, concurrent mutation rejection, restoration during installation, and training while Stockfish is absent or unavailable offline. A failed repair must restore the prior directory and leave the selected database record unchanged; a successful repair must retain other working versions.

The bounded live check on Ubuntu 24.04.4 LTS x86-64 installed **Stockfish 19** (`sf_19`) through the backend API from `stockfish-linux-x86-64-universal.tar.gz`. GitHub advertised 81,388,977 bytes and archive SHA-256 `9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f`. The installation matched the archive digest, reported `Stockfish 19` over UCI, responded to readiness, and terminated cleanly. The installed ELF fingerprint was `0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19`. The API confirmed the active selection and the training dashboard responded. [Stockfish 19](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19)

A second disposable installation masked optional CPU flags and selected the **Stockfish 18** baseline `stockfish-ubuntu-x86-64.tar`. It downloaded 114,391,040 bytes, matched GitHub's archive digest, reported `Stockfish 18` over UCI and recorded executable fingerprint `7a44d64fd877ee888a5160349827563444e1935ca6c1095d0f8e0859d57101c7`. Discrete AVX2, BMI2 and SSE4.1/POPCNT selection uses deterministic CPU fixtures and was checked against official asset names and build rules. [Stockfish 18](https://github.com/official-stockfish/Stockfish/releases/tag/sf_18)

The final local run passed 222 pytest tests, 28 Vitest tests, 11 Chromium tests, dependency checks, lint, formatting, type checks and the frontend production build. The UCI probe uses the existing `chess==2.0.0` pin.

For manual acceptance on Ubuntu, inspect discovery and confirm a trusted executable or the available stable release. Verify the selected identity and digest, verify that an offline update check leaves selection available, and restore an engine metadata backup in a disposable directory. Confirm a missing executable or a reference awaiting revalidation leaves training accessible.

## Stage 09.2.2 UCI Engine Service

Use the controlled subprocess fixture to verify position and limit validation, UCI history, search reset, process reuse, White perspective for Black-to-move scores and bounds, mate scores, missing metrics, cancellation, timeout, crash recovery, executable changes, concurrent mutation rejection, restore and training during a search.

Regression tests require a structured error for empty and unscored UCI output in single and MultiPV searches. They verify process cleanup and retry, scored partial MultiPV with missing optional metrics, and terminal mate scores with no principal variation. Restore tests exercise natural completion and cancellation during the drain, reject a second restore and new analysis, and verify that cancellation and backup writes are blocked during exclusive restore. The restored engine reference requires revalidation.

For the real smoke test on Ubuntu, point `CHESSFORGE_TEST_STOCKFISH` to a trusted native Stockfish executable and run `.venv/bin/python -m pytest -q tests/test_uci_analysis.py`. The test selects the binary in a temporary database, searches with MultiPV and bounded depth, nodes and time, reuses the process, checks legal UCI variations and a terminal mate score, and verifies shutdown. For manual API verification, select a trusted executable through `POST /api/engines/selection`, submit a starting-position FEN with a depth limit of 6, inspect diagnostics, repeat offline, then try cancellation during a longer search.

The Stage 09.2.2 smoke test passed on Ubuntu 24.04.4 LTS x86-64 using the official Stockfish 19 Universal executable. The archive matched SHA-256 `9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f`. The process was reused for consecutive analyses and reaped on application shutdown.


## Stage 09.2.3 Resource Configuration

Controlled tests cover cgroup v1 and v2 ancestry, CPU affinity, quotas, memory limits, missing thermal sensors, preset rounding and UCI option bounds. Exercise explicit confirmation, restart persistence, custom setting validation, emitted UCI options, backup restoration and revalidation on a smaller host. The benchmark peer verifies fixed searches, resets, process isolation and cleanup, cancellation during a restore drain, timeout, failure recovery, history and stale results. Recommendation fixtures test time gains with lower or absent NPS, comparable depth, CPU and memory costs, variability, missing sensors and null results. Sensor fixtures cover per-channel hardware trips, fallback limits, warning-only behavior, bounded cooldown and critical cancellation during a stalled warm-up. The controlled peer verifies the 96-search counterbalanced order and reaping of all subprocesses.

### Manual verification on Ubuntu

Run against a disposable data directory. Use the same loopback URL and `Origin` header for mutations, and send JSON with `Content-Type: application/json`.

1. Read `GET /api/engines/hardware` and `GET /api/engines/resources`. Confirm that Balanced is requested on a new database and unavailable measurements are null.
2. Select a trusted native Stockfish through `POST /api/engines/selection` with an absolute `path` and `confirmed: true`. Poll the returned engine operation ID until it completes.
3. Save a safe Custom choice through `PUT /api/engines/resources`, for example `{"profile":"custom","threads":1,"hash_mib":64,"confirmed":true}`. Try an out-of-budget value and inspect the structured rejection. Run `POST /api/engines/analysis` with a legal FEN and a bounded depth and inspect its `resources` and `configuration`.
4. Start `POST /api/engines/benchmarks` with `{"confirmed":true}` and poll `GET /api/engines/benchmarks/active`. Cancel once with `DELETE /api/engines/benchmarks/active`, then let a fresh run complete. Fetch the record from `GET /api/engines/benchmarks/{id}`. Verify the four profiles, thermal and cooldown progress, exclusion reasons or recommendation, and that Custom remains selected.
5. Create a backup, change the resource selection and restore the backup. Verify that the previous requested and saved custom values and completed results return. Revalidate the Stockfish selection and repeat a search. Verify the starter dashboard works offline when the engine is unavailable.

### Native Stockfish benchmark v1 — Historical

On 2026-12-11 at 08:56:00 UTC the protected API completed all 48 searches on Ubuntu 24.04.4 LTS x86-64, Intel Core i9-13900H (14 physical cores, 20 effective threads) and 62.5 GiB RAM. It used the official Stockfish 19 Universal executable, SHA-256 `0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19`. The archive matched SHA-256 `9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f`. Workload version 1 used depth 16, MultiPV 1 and nine measured searches per profile. The API recorded hardware fingerprint `823b180bd3b5d40360cb03c7273c2fcd4e20f2b62fa54b95c16d741cf2aa5c21` and benchmark ID `f82f8327-4030-45f8-86f2-f19236539d8b`.

| Profile | Threads | Hash MiB | Median ms | Median NPS | Median nodes | Median depth | Median engine CPU | Peak RSS MiB | Median available GiB | Observed max °C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Eco | 5 | 128 | 119.4 | 6,579,000 | 945,706 | 16 | 24.3% | 516 | 56.3 | 89 |
| Balanced | 10 | 256 | 96.4 | 10,094,161 | 1,241,897 | 16 | 47.7% | 811 | 56.0 | 91 |
| Performance | 15 | 512 | 125.6 | 12,114,388 | 2,037,628 | 16 | 71.2% | 1,098 | 55.7 | 91 |
| Maximum | 20 | 1024 | 180.0 | 13,702,109 | 2,729,845 | 16 | 93.3% | 1,913 | 55.0 | 95 |

Balanced had the shortest median duration. Maximum had the highest NPS and its median search took about 87% longer than Balanced. The Proposed policy reported `thermal_limit` for all profiles and returned a null recommendation. Balanced remained selected. Multi-threaded searches can visit different numbers of nodes at the same depth. Thermal readings are sampled after searches and reflect the test machine's ambient conditions, operating load and run order. The single-machine measurement leaves threshold calibration and broader manual engine acceptance open. The memory reserve is a conservative estimate. A constrained host can return an insufficient-resource error or abort a benchmark if effective settings change between searches.

### Native Stockfish benchmark v2 — Review verification

On 2026-12-11 at 10:25:06 UTC the protected API completed 96 searches on the same Ubuntu 24.04.4 LTS x86-64 host and Stockfish 19 Universal executable. The Linux `coretemp` channels reported a 100 °C critical temperature. The benchmark used a 90 °C warning and a 98 °C application stop threshold. Methodology v2 and recommendation policy v2 recorded ID `56ff8b02-aa26-4eea-9dc1-e73cdf2fd023` with four measured repetitions per position at depth 16 and MultiPV 1.

| Profile | Threads | Hash MiB | Median ms | Median NPS | Median nodes | Timing variation | Median engine CPU | Peak RSS MiB | Median available GiB | Observed max °C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Eco | 5 | 128 | 104.1 | 6,573,665 | 899,418 | 12.3% | 24.4% | 516 | 56.3 | 95 |
| Balanced | 10 | 256 | 100.2 | 10,176,592 | 1,493,790 | 10.0% | 47.7% | 811 | 56.0 | 95 |
| Performance | 15 | 512 | 127.5 | 12,400,136 | 2,386,642 | 18.3% | 71.9% | 1,098 | 55.8 | 93 |
| Maximum | 20 | 1024 | 148.9 | 13,762,417 | 2,559,412 | 8.9% | 93.4% | 1,914 | 54.9 | 95 |

Balanced had the shortest median duration. Maximum had the highest NPS. All profiles recorded a warning and completed below the application stop threshold. The recommendation was null and Balanced stayed selected. The native run exercised warning and cooldown behavior. Controlled tests cover the critical-stop path without heating the host deliberately.

The temperature values are sampled maxima, and timing variation is a descriptive measure from four repetitions per position. Clock frequency, competing workloads, sensor timing and Stockfish thread scheduling can change repeated results. The table supports verification on this host. Calibration on a broader set of hardware remains open.

## Stage 09.2.4 Engine UI/UX

`frontend/e2e/engine.spec.ts` exercises the Engine tab in Chromium with controlled API responses and external browser requests blocked. It checks explicit trusted executable selection, managed installation and updates, rollback and revalidation, publisher verification versus local fingerprints, profile confirmation and persistence, Custom input and backend rejection, bounded diagnostics, benchmark progress and cancellation, thermal warnings and stops, stale and null recommendations, missing sensors and mobile reflow. Regressions verify that an in-flight or failed relevant history refresh suspends recommendation actions, that pagination preserves the explicitly selected result, and that a missing result remains visible as a cached measurement with a refresh error until the user chooses the latest result. Settings and game-source tests verify that tab keyboard navigation and the last section used survive normal workspace navigation.

For manual verification, start the built app with a disposable data directory. Open `/settings?tab=engine` directly and check keyboard tab selection and Back/Forward. From Manage installations, inspect a local trusted executable and cancel once before confirming. Check for an official release only when network access is expected. Confirm a profile draft, reload and verify the saved selection. Use Advanced diagnostics to search the provided standard starting position. Inspect the options and returned variation. Start a benchmark only on a suitable test host and verify the progress, cancel and retry states. Review the previous benchmark history after changing or revalidating the selected executable.

The visual audit uses actual local hardware data, a native Stockfish 19 selection, a native bounded UCI search and the existing native benchmark result. It covers 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. The acquisition, update and rollback UI interactions use controlled responses. Full live engine acceptance remains assigned to 09.2.5. See the [compared captures and accessibility results](UI_UX_AUDIT.md#stage-0924-engine-uiux).

## Stage 09.2.5 Engine Acceptance & Integration

The [acceptance report](ENGINE_FOUNDATION_ACCEPTANCE.md) distinguishes controlled fixtures, native Stockfish integration, and manual API/browser checks. It records official Stockfish 19 and 18 acquisition, archive digest verification, explicit external selection, update and rollback, damaged managed-install repair, full v2 benchmark data, constrained CPU restore, backup/export revalidation, UI evidence and the sustained workload.

The acceptance regressions simulate startup after both sides of the managed install's SQLite commit and verify that fingerprints select the restoration outcome. A third recovery regression preserves unrecognized files rather than removing them. The real UCI integration ran with `CHESSFORGE_TEST_STOCKFISH` set to the official Stockfish 19 Universal executable. The sustained API run completed 905 seconds and recorded actual temperature, CPU, RSS, throughput, process count and unrelated-operation latency; see the report for the measurements and safety threshold.

Final complete local quality run after all Stage 09.2.5 changes: **259 pytest**, **28 Vitest**, and **16 Playwright** tests passed. `pip check`, Ruff lint and formatting, mypy, ESLint, Prettier, TypeScript, and the production frontend build passed. Playwright required loopback access to start the isolated app server. Browser requests outside loopback were blocked by the offline checks. Axe-core was not run again because it is not an installed project dependency; the preceding Stage 09.2.4 audit recorded zero WCAG A/AA violations for its sampled states. See the [Stage 09.2.5 UI evidence](UI_UX_AUDIT.md#stage-0925-engine-acceptance--integration).

The Stage 09.2.5 recovery review adds startup regression coverage for two variants of the same release, legacy copies with shared fingerprints, unknown files and symlinks inside recovery directories, and interruption on either side of the SQLite commit. A startup check with a valid destination must retain an unregistered old recovery executable and must only remove a validated redundant copy for that exact variant.

## Stage 09.3.2 Analysis Data Foundation

Disposable SQLite fixtures exercise upgrade from `0014_engine_resources`, maintenance of old game/training/engine tables, older ZIP restore, nonempty downgrade refusal and backup/export round trips with historical engine identities and partial runs. Restore rejects semantically altered evidence even when its declared schema and SQLite foreign keys are intact.

Repository regressions cover repeated searches, MultiPV, shared adjacency, black-to-move setups, distinct histories at identical FENs, CP/mate/terminal outcomes, malformed WDL and missing/bounded results, move and reference ownership, rollback, restore admission under cancellation, deletion suppression and diagnostic exclusion. These tests use supplied evidence fixtures.

Final local quality run passed with 281 pytest tests (including native Stockfish), 6 standalone diagnostic tests, 28 Vitest tests and 16 Playwright tests. Dependency checks, lint, formatting, type checks and the frontend production build passed.

### Stage 09.3.2 review regressions

The review tests distinguish complete processing from usable coverage, verify legal-root caps on MultiPV, reject incomplete eligible lines and check matching settings and effective options. They also cover missing, mismatched and wrong-owner same-root references, preservation of unresolved evidence, and staged restore rejection of current-schema backups with altered MultiPV or comparison links. A genuine `0015` fixture exercises live migration and staged ZIP restore, including preservation of valid comparisons and archival of unsupported claims.

Final review verification passed locally with 303 pytest tests including native Stockfish, 6 standalone diagnostic tests, 28 Vitest and 16 Playwright. Dependency, lint, formatting, type and production build checks passed.

## Stage 09.3.3 Analysis Job Queue

Targeted SQLite and local API tests cover migration from `0016`, persisted global pause and independent job pauses, aggregate status and job detail, atomic batch admission, priority and FIFO, duplicate prevention, lifecycle transitions, checkpoint rollback, stale claims, cancellation, restore admission during resume validation, same-timestamp stale resume, owner-authorized search and competing engine exclusion, incompatible settings, thermal resumption, backup/export and game deletion. Deterministic executors exercise the worker and the analysis service with a mocked search. Separate repository fixtures exercise transaction rollback with evidence.


## Stage 09.3.4 Standard Game Analysis

Targeted regressions cover a Black-to-move custom root, both mover perspectives, shared adjacent observations, inclusive classification boundaries, native WDL and score bounds, missing or invalid lines, automatic terminal outcomes with repetition history, clock eligibility, checkpoint recovery and configuration compatibility.

A disposable local database ran the 33-ply Opera Game through the standard HTTP admission and persistent worker. Stockfish 19 Linux x86-64 Universal used the Eco profile (5 threads, 128 MiB Hash) with native WDL. The run issued 33 UCI searches and 33 resets in one process with zero restarts. End-to-end time was 124.479 s and peak observed temperature was 97 °C. All 34 positions and 33 move comparisons were recorded and eligible. The final checkmate required no search. A second disposable run, Fool's Mate, issued four searches and resets in one process with zero restarts. It took 25.661 s, peaked at 95 °C and recorded five eligible positions and four eligible adjacent comparisons. These measurements describe two games on one host.

Review regressions exercise pending same-root comparisons and the targeted migration of stored statuses. Paused engine preparation tests verify that restore waits for admission to drain, rejects fresh requests during the drain, and prevents insertion after a restore starts or the source history changes.

The empty queue poll performs a read-only check without reserving the engine. The UCI API line omits native WDL when the search yields no WDL.

## Stage 09.3.5 Critical Position Analysis

Targeted regressions cover candidate priority and deduplication, uncertainty and total limits, UCI `searchmoves` with the same legal history, preliminary and verified classification, eligible alternative coverage, interruption, cancellation and staged checkpoint validation.

Review regressions exercise measured completion and timeout charges, reservation settlement on a controlled pause, conservative accounting after crash recovery, and retry of the same uncommitted search while retaining the committed search at that root. They also cover the 180-second ceiling, preservation of a MultiPV slot across retry, restored budget validation and defensive screening on both sides of the 0.20 losing boundary.

### Native Stockfish experiment

The persistent worker ran with Stockfish 19 Linux x86-64 Universal, SHA-256 `0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19`, and the Eco profile (5 threads, 128 MiB Hash). Each job used a disposable application database, the production analysis executor, and the worker's thermal guard. The rated windows replay five plies from the designated corpus offset, using the FEN at that offset as the job root. The source games cover opening, middlegame and endgame, both player colors, and different screening strata. The [rated corpus](../tools/diagnostics/evidence/rated-corpus.json) identifies the source moves and offsets.

Eleven rated windows and one complete four-ply Fool's Mate finished in 263.949 s in total. Median job duration was 25.894 s, with a range of 2.254–46.537 s. The jobs covered 59 plies and produced 71 eligible standard positions out of 71 and 113 eligible critical searches out of 120. Searches with recorded elapsed time totaled 169.362 s. The largest per-job reservation was 100 s and the peak observed temperature was 97 °C.

There were 37 candidates. The worker verified 26, left 10 unresolved after attempted verification, and excluded one uncertainty-only candidate under the candidate cap. Of the 22 verified comparisons with a preliminary label, 17 agreed and five changed. Four verified comparisons supplied a label where screening had supplied none. The unresolved outcomes were four depth disagreements, three incomplete alternative searches, two incomplete same-root pairs and one alternative disagreement. The sampled jobs did not reach the 180-second cap.

| Game | Source ply offset | Job s | Eligible standard | Eligible critical | Label agreement | Changed + added | Unresolved | Budget exclusions | Peak °C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [muQwwwa1](https://lichess.org/muQwwwa1) | 12 | 8.151 | 6/6 | 4/4 | 0/0 | 0 + 0 | 1 | 0 | 96 |
| [NBDMU1a9](https://lichess.org/NBDMU1a9) | 11 | 4.155 | 6/6 | 2/2 | 1/1 | 0 + 0 | 0 | 0 | 96 |
| [7xY8Z9gg](https://lichess.org/7xY8Z9gg) | 16 | 25.727 | 6/6 | 5/6 | 1/1 | 0 + 0 | 1 | 0 | 96 |
| [CWw4VYUY](https://lichess.org/CWw4VYUY) | 13 | 28.754 | 6/6 | 14/14 | 3/4 | 1 + 0 | 0 | 0 | 96 |
| [70S7Qghx](https://lichess.org/70S7Qghx) | 16 | 26.061 | 6/6 | 14/14 | 3/4 | 1 + 0 | 0 | 0 | 96 |
| [PyrstHVP](https://lichess.org/PyrstHVP) | 29 | 46.537 | 6/6 | 13/14 | 1/1 | 0 + 1 | 2 | 0 | 97 |
| [fFtQuNNs](https://lichess.org/fFtQuNNs) | 34 | 17.327 | 6/6 | 9/9 | 2/2 | 0 + 0 | 1 | 0 | 96 |
| [SHMT1tEw](https://lichess.org/SHMT1tEw) | 75 | 28.271 | 6/6 | 9/12 | 0/0 | 0 + 2 | 2 | 1 | 96 |
| [DG0kLeD4](https://lichess.org/DG0kLeD4) | 64 | 27.134 | 6/6 | 15/16 | 2/4 | 2 + 0 | 1 | 0 | 96 |
| [WRr7FfhO](https://lichess.org/WRr7FfhO) | 13 | 38.518 | 6/6 | 19/20 | 2/3 | 1 + 0 | 2 | 0 | 96 |
| [Izd5yBQC](https://lichess.org/Izd5yBQC) | 11 | 2.254 | 6/6 | 0/0 | 0/0 | 0 + 0 | 0 | 0 | 96 |
| Fool's Mate | 0 | 11.060 | 5/5 | 9/9 | 2/2 | 0 + 1 | 0 | 0 | 96 |

Duration covers both phases. Agreement uses only moves with both a preliminary and a verified classification. Denominators of zero indicate that the window supplied no such pair. The ten initial rated windows were measured immediately before the final mate-direction and alternative-exclusion reporting refinements. The draw window and Fool's Mate used the final checks. These experimental results describe selected positions on one host. The five-ply windows reset the pre-window repetition history and cannot estimate full-game prevalence, throughput, or definitive policy accuracy.

### Full-game review experiment

The review measured the final search implementation in `ae25fbc` with the same Stockfish 19 binary, Eco profile and thermal guard. The ten complete games were the seven shortest rated games in the corpus, the corpus draw, Opera Game and Fool's Mate. User color alternated between jobs. The sample covers a range of openings, both winning colors, a draw, and games ending in checkmate. A disposable database ran the production queue and executor. The measurement checked the starting FEN and full legal prefix at every search, both phases' completion, recorded coverage and checkpoint integrity.

All 10 jobs completed across 416 plies. Total elapsed time was 717.085 s and median job duration was 71.375 s (range 11.673–117.883 s). The worker charged 420.964 s of active critical search time in total. The largest single-game charge was 80.311 s under the 180-second ceiling. All 426 standard positions and 313 of 324 critical searches qualified as eligible. The peak observed temperature was 97 °C. No thermal pauses occurred.

The worker screened 160 candidates. It confirmed 58, rejected five, and left 27 unresolved after attempted verification. The remaining 70 were budget exclusions. The candidate cap excluded 48, and the alternative-check cap excluded 22 from a decision. Among 57 same-root comparisons with both labels, 51 agreed and six changed. Six additional comparisons supplied a first classification. The 27 other unresolved outcomes comprised 18 depth disagreements, seven incomplete same-root pairs and two incomplete alternative searches.

| Game | Plies | User color | Job s | Critical active s | Eligible standard | Eligible critical | Label agreement | Changed + added | Unresolved | Budget exclusions | Peak °C |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Opera Game | 33 | White | 71.970 | 49.009 | 34/34 | 31/32 | 4/6 | 2 + 1 | 2 | 4 | 97 |
| Fool's Mate | 4 | Black | 11.673 | 8.388 | 5/5 | 9/9 | 2/2 | 0 + 1 | 0 | 0 | 96 |
| [f6onZXFC](https://lichess.org/f6onZXFC) | 31 | White | 117.883 | 80.311 | 32/32 | 34/38 | 4/4 | 0 + 1 | 6 | 6 | 97 |
| [kx4qqGRA](https://lichess.org/kx4qqGRA) | 38 | Black | 70.779 | 39.209 | 39/39 | 33/34 | 5/7 | 2 + 0 | 1 | 10 | 96 |
| [0t47yGWi](https://lichess.org/0t47yGWi) | 39 | White | 77.380 | 45.763 | 40/40 | 28/30 | 6/6 | 0 + 0 | 2 | 10 | 96 |
| [I0X5ffg2](https://lichess.org/I0X5ffg2) | 39 | Black | 64.418 | 34.922 | 40/40 | 22/22 | 4/4 | 0 + 1 | 1 | 6 | 96 |
| [34vFSwFD](https://lichess.org/34vFSwFD) | 41 | White | 65.243 | 33.324 | 42/42 | 28/29 | 5/6 | 1 + 1 | 3 | 2 | 96 |
| [9p4WGqXd](https://lichess.org/9p4WGqXd) | 42 | Black | 69.745 | 40.813 | 43/43 | 34/34 | 5/5 | 0 + 0 | 4 | 3 | 96 |
| [83C3NBAR](https://lichess.org/83C3NBAR) | 43 | White | 72.708 | 45.403 | 44/44 | 31/32 | 6/7 | 1 + 1 | 2 | 4 | 96 |
| [Izd5yBQC](https://lichess.org/Izd5yBQC) | 106 | Black | 95.286 | 43.822 | 107/107 | 63/64 | 10/10 | 0 + 0 | 6 | 25 | 97 |

Label agreement counts eligible same-root decisions with both a preliminary and a verified classification, including decisions that rejected the critical flag. Job time covers both phases. Critical active time is the settled queue charge. Unresolved and budget exclusions are shown separately. The sample is experimental and favors shorter rated games. It describes one engine profile on one host. The full-game run did not exhaust the 180-second ceiling or trigger interruption. Controlled regressions cover both cases.

## Stage 09.3.6.1 Resource Optimization

Controlled diagnostics tests cover missing CPU temperature readings, the production thermal stop, the diagnostic safety margin, mirrored throttle counters, and package energy counter wraparound and loss. The [resource experiment report](ANALYSIS_RESOURCE_REPORT.md) records the full-game protocol, native measurements, and evidence.

## Stage 09.3.6.2 Analysis Policy Optimization

The policy diagnostic tests cover game and player separation, candidate caps, selective alternative scheduling, and the distinction between an unresolved detection and an ineligible reference. The [policy experiment report](ANALYSIS_POLICY_REPORT.md) records the paired native measurements and reproduction commands.

## Stage 09.3.6.3 Evidence Reuse

`tests/test_analysis_reuse.py` covers exact matches, policy and engine configuration differences, limits and root constraints, equal FEN with distinct repetition histories, incomplete outcomes, both analysis phases, fresh reanalysis, source game/run deletion, and backup and restore with surviving reused evidence. The [reuse report](ANALYSIS_REUSE_REPORT.md) records the matched full-game protocol and native results.

## Stage 09.3.6.4 Analysis Performance

Use controlled executor and sensor fixtures to cover ETA availability, priority order, configuration isolation, candidate progress, reuse, cancellation during cooling, and persisted measurements after recovery. Keep the existing atomic publication, backup, thermal stop and explicit resume regressions. Use the [matched full-game diagnostic](ANALYSIS_PERFORMANCE_REPORT.md) for empirical error, interval coverage and processing overhead with a real engine.

## Stage 09.3.7 Analysis Pipeline Integration

The [integration report](ANALYSIS_INTEGRATION_ACCEPTANCE.md) maps the targeted fixtures to the audit, records a native PGN-to-evidence and restore smoke, and describes the controlled 100, 1,000 and 5,000 job benchmark. Queue and performance regressions cover partial reads, priority-dependent ETA availability, cursor bounds and staged restore of a populated pre-telemetry archive.

## Stage 09.4.2 Analysis Overview

The targeted corpus fixtures check distinct game counts across overlapping sources and multiple runs, historical eligibility after a newer failure, partial evidence and jobs that committed no evidence. Queue fixtures cover player identity and the active-only cursor. The browser suite uses controlled API fixtures for imported-only and empty states, mutations, phase progress, unknown estimates, restore and backend errors, the missing engine, pagination, keyboard operation, narrow layout and polling cleanup on navigation. CI runs the complete quality suite.

## Stage 09.4.3 Game Library

`tests/test_game_library.py` exercises combined filters, deterministic ordering, page bounds and totals, nullable metadata, linked providers, atomic standard admission, active-job conflicts, fresh reanalysis, diagnostic exclusion and restore unavailability. `tests/test_analysis_overview.py` checks the same historical coverage through both views. The Analysis Playwright suite covers direct navigation, refresh, browser history, keyboard selection, page-local selection, filter submission, missing engine, reanalysis confirmation, conflict feedback, diagnostic updates, restore recovery and narrow layout. CI runs the complete quality suite.

Run `PYTHONPATH=.:tests .venv/bin/python tests/benchmark_game_library.py` for the controlled query benchmark at 100, 1,000 and 5,000 games.

The benchmark uses a disposable SQLite 3.45.1 database with games of up to 60 plies and completed comparable evidence for roughly a third of the games. Each value is the median of seven warm repository reads in milliseconds on an Intel Core i9-13900H. The combined query applies source, time control, color, rating, diagnostic inclusion and eligible coverage filters, then sorts by rating. The coverage-only query selects eligible games across the full corpus. Both return at most 25 rows by default. The fixture runs without engine searches or concurrent queue writes.

| Games | Fully analyzed | Default library page | Combined filters | Coverage only | Overview |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 34 | 7.27 | 9.75 | 25.87 | 25.48 |
| 1,000 | 328 | 6.24 | 164.48 | 249.09 | 251.83 |
| 5,000 | 1,638 | 9.15 | 1,604.87 | 1,308.81 | 1,320.90 |

The initial 1,000-game measurement was 584.61 ms for Overview. SQLite's query plan evaluated compatible positions separately for position counts and both sides of adjacent pairs. Materializing those observations and the per-game result shares the work within each read. Broad coverage filters and Overview still evaluate historical evidence across the matching corpus.

## Stage 09.4.4 Game Viewer

`tests/test_game_viewer.py` checks local replay with the engine disabled, including custom FEN numbering, en passant, promotion, castling, checkmate and missing game references. The Analysis Playwright suite checks deep links, refresh, history, both entry points, run selection, graph gaps, exact and terminal evaluations, clock display, keyboard, replay and polling cleanup, local Chessnut assets and narrow layout.


## Stage 09.4.5 Evidence Inspector and Viewer Refinement

The Analysis Playwright suite checks board sizing, request retries, initial clocks, classifications, preliminary fallback, partial and unavailable analysis, arrow orientation, preview restoration and historical runs. The backend Viewer tests check persisted same-root compatibility, legal SAN and rejection of an invalid PV using the local read path. Fixtures keep engine execution disabled.

## Stage 09.4.6 Game Explorer Simplification and Final Integration

The Analysis Playwright suite exercises Overview → Games → Viewer, queue actions, library filters and diagnostic inclusion, and historical and direct Viewer routes. It checks severity filtering, player-only error groups and counts, opponent moves in the keyboard-accessible secondary tab, preliminary labels, coverage gaps, board preview, lifecycle cards, real queue API request contracts with controlled responses, and the absence of technical evidence details. Desktop checks measure actual board, clock, control, graph and review bounds at 1366×768, 1920×1080, 2560×1440 and 3840×2160 CSS pixels. Screenshots cover those sizes and a vertically scrolling, overflow-free 390×844 layout with external requests blocked. Backend Viewer checks use the local replay and evidence APIs with the engine disabled.

## Stage 09.5.2 Performance Analytics

Run the Performance API, empirical validation, revalidation and clock-diagnostic regressions with the pinned Python environment.

```bash
.venv/bin/python -m pytest -q tests/test_performance_api.py \
  tests/test_performance_validation.py tests/test_performance_revalidation.py \
  tests/test_chess_com_clock_validation.py tests/test_performance_cache.py
```

Disposable fixtures cover canonical deduplication, newest completed analysis selection, failed reanalysis, exact metric contributions and evidence, date validation, attained-depth isolation, sample floors and session dependence. The [API validation record](PERFORMANCE_API.md#validation-and-local-performance) documents the read-only run against the frozen real corpus and the loopback smoke test. These checks use stored results and controlled fixtures without launching engine searches.

Cache tests verify identical response bytes and reusable evidence across job progress, ETA and telemetry changes. An analysis completion or committed import, exclusion or deletion refreshes the matching scope. Other cached scopes stay available. Tests also cover uncommitted writes, changes during a cold calculation, separate filter keys, methodology changes and restore. Forfeit fixtures cover conflicting losing sides and timeout draws. [Optimization benchmarks](PERFORMANCE_API.md#benchmark) document cold, warm and evidence latency, memory, queue impact and prior-release metric/interval parity.

## Stage 09.5.3 Phase Analytics

Run the Phase Analytics fixtures together with the Performance API, cache and empirical regressions from Stage 09.5.2. The phase fixtures cover the initial contiguous Opening segment, player-move prefixes for both colors, verification resolution, exact checkpoint indexes, missing checkpoints, inclusive position-state boundaries, exact and grouped material and per-metric floors.

```bash
.venv/bin/python -m pytest -q tests/test_phase_analytics.py tests/test_analysis_data.py
```

The [phase validation and benchmark](PERFORMANCE_API.md#phase-validation-and-benchmark) compared the production API with frozen empirical results and verified the report's game-to-position links using stored evidence.

## Stage 09.5.4 Time Analytics

Run the time fixtures with the Phase Analytics, Performance API, cache and empirical regressions from the preceding stages.

```bash
.venv/bin/python -m pytest -q tests/test_time_analytics.py
```

Fixtures exercise both player colors, consecutive raw and canonical clock endpoints, first and final moves, timeouts, abandonment, missing readings, conflicting controls, unsupported increment and lexical classification boundaries. They verify source-only evidence, invalidation of the associated manifest after a clock or PGN edit, and metric floors after common-support filtering. The [empirical check and benchmark](PERFORMANCE_API.md#time-validation-and-benchmark) use existing stored analysis on a disposable snapshot.

## Stage 09.5.6 Performance Dashboard

Run `npm run test:e2e -- --workers=1 e2e/performance.spec.ts e2e/analysis.spec.ts` from `frontend/` after building the frontend. The dashboard scenario covers default mixed-cohort results, four views at mobile width, optional filters and reset, zero versus unavailable, eligible costly decisions, expired evidence, and the Game Viewer link and return path. Browser requests use controlled fixtures. Run the Performance API, cache, Phase Analytics and Time Analytics tests to check the underlying report and evidence contracts.

The v3 browser check used a disposable SQLite backup of the existing local database with provider synchronization and analysis execution disabled. The unfiltered view used 215 source results across the selected population and 209 analyzed games out of 211 games in the automatically selected engine group, covering 7,329 eligible moves. The check opened all four tabs at 1440 px and 390 px, verified the closed filter state and lack of horizontal overflow, filtered to 109 White games, reset to the full population and followed a highest-loss move to its Game Viewer position.

The Performance browser scenario also checks metric-specific guidance, hypothesis wording, initially collapsed methodology and evidence, and direct links to both seeded exercise templates and their saved Training Library resources. It expands supporting evidence before checking the existing manifest and Game Viewer flow.

## Stage 09.6.2 Weakness Detection empirical validation

Run the offline weakness experiment fixtures with the inherited Performance validation, clock, phase and time fixtures.

```bash
.venv/bin/python -m pytest -q tests/test_weakness_validation.py \
  tests/test_performance_validation.py tests/test_performance_revalidation.py \
  tests/test_chess_com_clock_validation.py tests/test_phase_analytics.py tests/test_time_analytics.py
```

The [report](WEAKNESS_VALIDATION_REPORT.md) records the frozen private inputs, reproduction commands, evidence limits and observed holdout behavior. The fixtures cover eligibility before tactical outcomes, denominator and severity arithmetic, shared errors, support gates and ties.


## Stage 09.6.3b Evidence & Observation Engine

Run `pytest tests/test_weakness_engine.py` with the 09.6.2 tests and Performance API/cache regressions. The fixtures cover a committed read-only report, replay determinism, one canonical game across multiple imports, profile incompatibility and diagnostic exclusion, position links, the inclusive 10 pp boundary, move deduplication, exact board evidence, invalid history, gaps in recovery, and known-outcome arithmetic. The [archive comparison](WEAKNESS_VALIDATION_REPORT.md#0963b-comparison) records the empirical check separately from fixtures.


## Stage 09.6.3d Diagnostic Validation and Intervention Review

Run `pytest tests/test_diagnostic_review.py tests/test_hypotheses.py` with the
database and backup regressions. The fixtures cover all confidence states and
outcomes, independent and comparable cohorts, unknown measurements, practice
and formation leakage, source freshness, qualitative verification, legacy
confirmation, immutable protocol history, a failed transactional write, migration
from 0024, and restoring snapshots with and without review records. Fixture
criterion values are for exercising the state transitions.


## Stage 09.6.3e Continuous Evidence Refresh and Priority Proposals

Run `pytest tests/test_weakness_refresh.py tests/test_weakness_engine.py
tests/test_diagnostic_review.py tests/test_hypotheses.py` with the database and
backup regressions. Fixtures exercise the app refresh loop, committed analysis
and reanalysis, eligibility changes, source deletion, scope deduplication,
contradictory observations, validation history, concurrent evidence writes,
priority races, rejection, transaction rollback, the three-slot limit and
migration and restore. Local fixtures require no production integration.

## Guided Training Stage 1 checks

Backend integration tests in `tests/test_session.py` cover isolated execution
progress, stale writes and identical retries, lifecycle transitions, restart,
history and upgrading a database with legacy exercise records. The TrainingSession
component test covers step focus, draft restoration and explicit completion.
A four-step test scenario verifies version-specific step IDs, notes and
completion without changing the shipped scenario.
The Planner and session Playwright scenarios exercise assignment, step notes,
keyboard navigation, refresh, the full-width guided mission and the completed
session summary using local
test data.

1. Edit a template, choose **Guided practice**, and add it to a mission alongside
   an ordinary exercise. Verify the copied assignment in the mission editor.
2. Start the mission and open **Step notes (optional)**. Write a note, advance
   with the keyboard, return to the previous step, and refresh. Verify the step
   and note return. Pause and resume the timer, adjust the duration, and check
   that the suggested allocation follows the current exercise minutes.
3. On Reflect, verify the recorded observations. Complete explicitly and
   check the summary and Calendar details. In another run, skip or end early
   with a note and verify that the note appears under the actual outcome.
