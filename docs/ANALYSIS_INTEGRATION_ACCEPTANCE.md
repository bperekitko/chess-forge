# Stage 09.3.7 Analysis Pipeline Integration

Stage 09.3.6.4 is **Approved** at `b25a55e` with CI #78 passed. This completes Analysis Optimization. Stage 09.3.7 and the full Stage 09.3 are **Approved** by the user.

## Integration checks

| Area | Verification |
| --- | --- |
| Import and admission | Native PGN preview and confirmation, standard HTTP admission and persistent worker. Controlled tests cover equivalent-job conflicts, atomic batch rollback, missing or changed source history and restore admission. |
| Evidence integrity | Standard and critical fixtures cover legal prefixes, mover perspective, eligible exact WDL and PV, terminal results, missing evidence and same-root verification. Evidence keeps the engine digest, effective options, methodology, evaluation and classification versions and reuse origin. |
| Lifecycle | Fixtures cover individual and global pause, cancellation, stale leases, restart from a committed checkpoint, interrupted critical budget settlement and fresh reanalysis with a new run ID. |
| Reuse and deletion | Controlled searches cover both phases, matching inputs, incompatible settings, disabled reuse and survival of copied evidence after deletion of the origin run or game. |
| Migration and restore | A populated revision `0020` archive restores through `0021`. Recovered work keeps its checkpoint, and archived jobs without timings gain progress metadata. Current archives preserve the queue, controls, evidence and telemetry. A native completed run round-tripped through the HTTP backup and restore flow. |
| Thermal and progress | Controlled sensors exercise critical stop and explicit resume after a normal reading, bounded cooldown, hysteresis and cancellation during cooling. Fixtures cover phase totals, paused and unknown forecasts, priority, pagination and incompatible profiles. |
| HTTP | Local tests check read contracts, missing and malformed references, mutation origin checks, restore admission and invalid cursor bounds. |

The targeted backend run passed 150 tests. Local Python 3.12.3 stalled while waiting for executor notifications, including at the baseline revision. The local test runner used a periodic event-loop wakeup so the executor and application could finish normally. CI runs the standard complete suite. Ruff and mypy passed on the changed Python files.

## Controlled queue measurements

A disposable SQLite database held distinct legal three-ply games with compatible settings and two completed timing fixtures. All queue work used synthetic timing and zero native searches. Admission measures the final atomic batch of 100 jobs. Status, a 25-row page from the middle, first and last runnable job detail, and ETA alone are medians of seven repository calls. The benchmark excludes HTTP serialization and uses a warm local process. Values are milliseconds before → after.

| Queued jobs | Admit 100 | Status | Middle page | First job | Last job | ETA alone |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 208.87 → 218.47 | 12.30 → 1.02 | 26.27 → 15.23 | 12.79 → 1.13 | 12.71 → 1.71 | 12.08 → 0.90 |
| 1,000 | 217.86 → 221.39 | 121.80 → 6.52 | 135.74 → 18.44 | 121.30 → 1.18 | 120.92 → 7.33 | 120.65 → 6.34 |
| 5,000 | 276.41 → 267.77 | 618.57 → 30.69 | 633.12 → 30.61 | 625.24 → 1.19 | 621.23 → 31.36 | 622.08 → 29.92 |

Detail and page requests read only the scheduling prefix relevant to their runnable targets. ETA uses a narrow joined projection and reuses equivalent unstarted estimates within the read transaction. A prefix with unknown elapsed time needs only the target's active estimate. Aggregate status and known forecasts near the tail still scale with the relevant job count. The admission history check uses indexed per-game run IDs. Admission showed little change in this sample, which measures one batch per size. The benchmark uses the [controlled fixture](../tests/benchmark_analysis_queue.py).

```bash
PYTHONPATH=.:tests .venv/bin/python tests/benchmark_analysis_queue.py
```

## Native smoke and processing overhead

The Stage 09.3.6.4 measurement defined overhead as wall time minus live search and cooling. Of the 153.13 s reported, 61.34 s was time spent queued, 4.39 s was database processing, 0.301 s was reuse lookup and 87.37 s remained in other processing and observation. The production loop intentionally waits 100 ms between bounded steps, so waiting recurs even on an otherwise idle queue. This definition also includes the diagnostic's reads between steps. See the [original experiment](ANALYSIS_PERFORMANCE_REPORT.md#matched-full-game-experiment).

The local smoke imported Fool's Mate from PGN and ran the two-phase executor against Stockfish 19 Universal with one thread, 128 MiB Hash and native WDL in a disposable configuration. It recorded five eligible standard positions, four eligible move comparisons and three processed critical candidates. At least one move was verified. HTTP backup and restore preserved the run evidence and job telemetry. Instrumentation isolated repeated executable SHA-256 validation during compatibility checks. The worker now passes its already-validated selection to the configuration check and a live UCI search still revalidates the frozen identity and options before execution.

| Fool's Mate measurement | Before | After |
| --- | ---: | ---: |
| Executable fingerprint calls, including admission | 51 | 34 |
| Total time in fingerprint calls, s | 2.43 | 1.63 |
| Other worker processing, s | 17.84 | 15.45 |
| Cooling, s | 2.01 | 0.00 |
| Wall time after admission, s | 43.54 | 39.21 |

Each column represents one run. Cooling differed, and targeted check startup shared the host during part of the second run. The call count isolates 17 removed validations across 17 committed steps. The wall-time difference includes host and thermal variation and does not establish a general speedup or a revised full-game overhead percentage.

## Game Explorer backend contract

| HTTP route | Contract |
| --- | --- |
| `GET /api/analysis/overview` | Corpus totals, distinct provider counts, mutually exclusive coverage counts, diagnostic exclusion count and a preview of up to five recent games. Preview order is descending game date and start time with UUID as a stable tiebreaker. Preview entries give the primary provider and whether the game has any queue history. |
| `GET /api/games/summary` | Imported total, per-provider counts and an opaque revision. A multi-source game may contribute to several provider counts. Re-read after import or restore. |
| `GET /api/games` | Returns `{games, total}` with metadata, primary and distinct linked providers, coverage, active job status, historical completion and diagnostic inclusion. The default page size is 25 with a range of 1–100. Pages start at 1. |
| `PATCH /api/games/{game_id}/diagnostics` | Accepts `{included: boolean}`. Returns 204, 404 for a missing game or 503 during restore. Updates the existing backed-up inclusion flag. |
| `GET /api/games/{game_id}` | Full local `Game` record with initial FEN, source/provenance and ordered played moves. Returns 404 for a missing game. |
| `GET /api/games/{game_id}/replay` | Board placements derived from the validated main line, including ply zero. Each entry gives the side to move, fullmove number, checked king square and checkmate state. Returns 404 for a missing game and 422 for an unavailable or inconsistent recorded position. |
| `GET /api/games/{game_id}/analysis` | `RunSummary[]` with nullable active `job_status`, in descending creation time and UUID order, including incomplete and independent runs. An empty list means no run is available under that game ID. Use game detail to distinguish imported-only from missing. |
| `GET /api/analysis/runs/{run_id}` | One snapshot containing the stored summary, positions with ranked lines, moves and critical flag history, plus derived `principal_variations` (rank-one SAN by position UUID) and `comparable_plies` (compatible same-root verification pairs). Returns 404 for a missing run. A saved run can be read independently of its job or the current engine. |
| `GET /api/analysis/jobs` | `Job[]` in ascending sequence. Use the last returned `sequence` as the exclusive `after` cursor. Defaults are 0 and 25, with `limit` from 1 to 100 and `after` within SQLite's nonnegative signed 64-bit range. Optional `active_only=true` filters to queued, running and paused jobs. Each row adds `game` with nullable player names and played date. Refresh after restore. |
| `GET /api/analysis/jobs/status` | Global pause flag, all six job counts and aggregate ETA. Counts include finalized jobs and are distinct from game counts. |
| `GET /api/analysis/jobs/{run_id}` | One job by run UUID or 404. Exposes lifecycle, reason, committed progress, coverage, reuse, performance and ETA. Treat the checkpoint as internal data. |
| `POST /api/analysis/jobs/standard` | Accepts `game_id`, optional `priority` (−100 to 100, default 0) and optional `fresh` (default false). Returns 201 with the new job. Existing active jobs conflict and historical completion requires `fresh: true`. |
| `POST /api/analysis/jobs/standard/batch` | Accepts 1–100 distinct standard request items and returns 201 with the jobs in request order. The server validates the selected engine and resolves the standard policy once. Invalid input returns 422. A missing game, conflicting job, unconfirmed completed game or unavailable engine returns 409 and the whole transaction rolls back. Restore middleware returns 503 during restore. |
| `PATCH /api/analysis/jobs/{run_id}` and `PATCH /api/analysis/jobs/status` | Job actions and queue-wide pause controls use the existing request shapes. Retry of a failed job creates a new run and preserves its fresh setting. Reanalysis of a final job creates a fresh run. Use the GET routes for queue-relative elapsed ETA after a mutation. |

Games filters are combined with AND. Use `q` for a literal substring in either player name (SQLite ASCII case folding), `time_control` for the stored source value, `min_rating` and `max_rating` for the player's rating, `color`, inclusive ISO dates `since` and `until`, `result` (including `unknown`), `source` (matches any linked provider), `coverage`, and `included`. Use `sort=newest|oldest|rating` and `page` and `limit` to navigate. Unknown dates and ratings sort last, with the game UUID breaking ties. If there are multiple active jobs for a game, its displayed status prioritizes running, then queued, then paused, and the earliest sequence within a status.

Use game UUID, run UUID and position UUID as evidence references. Move ply starts at 1 and position index starts at 0. A move joins its before and after positions through `before_id` and `after_id`. Verification references distinguish the unrestricted reference from the played-move constrained search. Multiple searches or candidate revisions can exist at the same index, with `purpose`, `root_move` and `supersedes_id` identifying their roles. Game deletion cascades to its runs and jobs. Historical `reuse_origin` IDs can survive deletion of their referents.

Corpus counts are based on distinct local game IDs. `eligible` requires at least one completed run with fully comparable standard coverage. This requires every distinct standard position and every adjacent played-move comparison, with compatible settings and eligible evidence. Exact terminal board results qualify as eligible evidence. `partial` includes games with a recorded position or move observation and no run meeting the full criterion. `without_analysis` covers games without recorded position or move evidence, including queued or failed jobs that committed none. Evidence is evaluated per run and the strongest category wins across runs. A newer failed or partial run preserves the value of previously eligible evidence. Diagnostic exclusion leaves games in the corpus. Provider counts overlap for linked sources.

Present lifecycle and `coverage` independently. Read `verified_classification` with `verification_status` and retain the preliminary value and available reasons. Treat signed CP, signed mate, native WDL and terminal outcomes as separate representations. Scores are White-centric, WDL uses permille and stored deltas and losses are mover-relative. Preserve nulls for unavailable evidence. See [eligibility and analytical interpretation](ANALYSIS_SPECIFICATION.md#evaluation-contract).

Progress counts committed standard positions and resolved critical candidates. Critical totals can be null before selection. ETA is relative and expressed as `{low_ms, high_ms}` or null. Active work excludes queue and cooling time. Elapsed includes the runnable prefix and has no bound for an indefinite pause or unknown estimate. Successful reads use `Cache-Control: no-store`. Invalid inputs return 422, disallowed mutation origins return 403, unavailable mutations return 409 and restore temporarily blocks API requests with 503. Expected HTTP errors carry `detail`, which is structured for request validation and otherwise generally a human-readable string.

## Remaining decisions and limitations

- **Approved** — Policy v1 remains experimental. Precise ETA depends on compatible timing samples, evidence reuse, dispatch and thermal conditions. The native smoke validates wiring on one host. The full-game overhead percentage remains specific to the earlier experiment.
- **TBD** — Broader policy calibration, ETA precision across hosts and workloads, and any change to dispatch cadence or hardware settings.


## Game Viewer routing and evaluation

The Game Viewer is served at `/analysis/games/{game_id}?run={run_id}&ply={ply}`. Both IDs are UUIDs. The optional ply defaults to zero and counts recorded half-moves from the initial FEN through the end of the game. A selected run must belong to the game. Missing games, invalid run references and out-of-range plies are reported explicitly. Replay changes replace the current URL and explicit run choices create history entries. The return link uses the originating Analysis workspace when available and otherwise opens the Game Library.

Automatic selection uses the newest comparable and fully eligible completed run, then the newest run containing observations, then the newest run. Lifecycle and coverage appear independently. History and selected evidence refresh at four-second intervals while the associated jobs are active and the viewer is visible. Finalized evidence is cached for the viewer visit.

The graph and selected-position indicator use eligible unrestricted standard observations in a single run. Exact rank-one CP values are White-centric and displayed in pawns. The graph clamps only the drawn coordinates at ±10 pawns. Missing observations split the line. Mate and terminal outcomes have distinct markers and labels. Move assessments use short stored classification labels. Unverified errors display as Suspected Inaccuracy, Suspected Mistake or Suspected Blunder. The default Review tab groups the player’s classified errors from highest to lowest severity. Click an error or use Previous/Next error to seek through those plies. Confirmed counts use stored verified error classifications. Suspected counts use pending or unresolved preliminary error classifications. Review reports saved classification coverage for the player’s moves, marks partial evidence, and reports unavailable analysis explicitly. The Moves tab contains both players’ complete replay. Best, Equivalent and Good use green, Inaccuracy uses yellow, Mistake uses orange, and Blunder uses red. Suspected errors use muted styling and an explicit label. Ply coordinates are independent of board orientation and of the FEN fullmove number.


For a selected move, join `before_id` and `after_id` for the stored evaluations. The best move and PV use the eligible unrestricted `verification_reference_id` when its rank-one PV is legal. Fall back to the eligible unrestricted standard `before_id` with a preliminary label. SAN is derived from each stored FEN using python-chess. A preview shows the arrow on the position before the played move and returns to the played position while retaining the selected ply and run.

A best-versus-played score comparison requires the referenced compatible unrestricted and constrained searches at the same root. In other cases the Viewer presents available observations individually. It retains exact terminal and mate outcomes and omits unavailable scores and inferred losses. Expand Evidence details to inspect the PV, same-root comparisons or separate played-move searches, depth, White-centric WDL, evidence IDs, engine identity, verification history and stored reasons. The default inspector shows the played move and classification, best available engine move with preview, and saved evaluations before and after the played move. Failed reads can be retried on the same route. Show the recorded initial clock until that player has moved and then show only available readings from the recorded moves.
