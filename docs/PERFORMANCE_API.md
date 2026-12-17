# Performance Analytics API — Stage 09.5.2

The read-only API implements the [approved Performance methodology](PERFORMANCE_SPECIFICATION.md) through the existing loopback application and restore gate. On a cache miss it reads a consistent SQLite generation and closes the read transactions before resampling. Cache hits reuse the prepared response. Calculations require neither an engine nor an upstream service. This stage adds no schema, persistent aggregate, Phase Analytics, Time Analytics or dashboard.

## Request and selection

`GET /api/analysis/performance`

- Optional filters are `player_id` (UUID), `provider` (`chess_com`, `lichess`, `pgn`), `rated`, `color`, `time_control`, `since` and `until`. The latter two are calendar dates with an inclusive start and exclusive end. `compare=true` requires both dates and derives the immediately preceding equal-length period. Undated games enter unbounded descriptions and stay outside date-filtered comparisons. Diagnostic exclusions remain outside the selected population and are counted separately.
- A canonical game is counted once using its primary source. The response exposes cohort IDs with their player, setting, provider/pool, category, control, rating status, variant and start type. When several cohorts match, `select_cohort` requires an explicit `cohort` ID. Imported PGNs without documented setting and rating convention remain in the unknown setting; their scores and eligible move metrics are still available descriptively. Ratings require provider-backed pre-game observations. Unknown metadata stays visible.
- Under a single cohort, pass `analysis_profile` to choose an advertised profile. A sole profile is selected automatically. `select_profile` and `unavailable_profile` still return source-only metrics. The latest compatible completed run is selected per game by completion time and run ID. Incomplete runs and fingerprint mismatches cannot replace it. A selected run's gaps are kept visible. Time/node-only searches require one advertised `attained_depth` under that profile (`select_depth` or `unavailable_depth` until valid). Fixed-depth runs apply the common requested-depth gate. Profiles and depth slices are independent. The API has no cross-profile bridge.
- `empty` means the request has no eligible cohort. `ready` means one cohort is resolved and its available metrics can be read. An individual metric may have insufficient support or no denominator.

## Response and evidence

- `version`, `filters`, `period`, `cohorts`, `selected_profile` and `method` describe the calculation. `current` and optional `prior` contain population, analyzed game count, coverage, metrics, rating observations and canonical games. Historical changes use current minus prior. The `comparison` summary discloses color mix, opponent gap bands, mean rating gap and completed-run coverage in both windows.
- Each metric includes a value, numerator, denominator, contributing games and support flag. WDL loss and differences are in expectation percentage points; ACPL is in centipawns. Rates, concentration and scores are percentages. For score, the numerator itself is the observed points total. Raw expectation numerators use 2,000 units per full expected point. Game-weighted loss's denominator counts games; the move support gate still uses eligible pairs. A missing denominator produces null. Concentration includes the top-move count and the total observed loss, and is unavailable if no loss was observed.
- Preliminary and verified error rates have their own denominators. Verified major and missed-opportunity fields use a `:<tier-id>` suffix declared in `verification_tiers`; the fields describe selected, resolved evidence within that tier. They are never pooled into the preliminary rate. The response exposes known outcomes, observable bounds conditional on a known opportunity, eligibility gaps, and separate conversion and recovery results. Recovery evidence includes the earliest observed crossing, any preceding gap and the side responsible for the crossing. It supports a description of observed recovery.
- `score`, `win`, `draw`, `loss_result` and `time_forfeit` use eligible source records independently of engine coverage. Scores are also available by player color and opponent-minus-player rating groups below −100, within ±100 and above +100. `rating` reports ordered pool-local observations, endpoints and delta when the endpoints are unambiguous. Missing or unmatched ratings stay visible in coverage. A decisive time forfeit requires corroboration of the losing side against the stored result. Chess.com must identify the losing side with `timeout` and the opposite side with `win`. Lichess must report a supported timeout status and a matching winner. A validated timeout draw counts as a known nonloss. A generic time-forfeit tag with no supported losing-side evidence, or explicit evidence that disagrees with the stored result, stays out of the time-forfeit denominator and is counted as unconfirmed. Eligible source scores retain their own denominator.
- Apply 20 contributing games and 100 move units independently to each move metric and 20 games to each game metric, in each window and slice. Supported estimates use 2,000 game-cluster samples with seed 9512 and percentile intervals. Fewer than 95% defined samples suppress the interval. History also tests 60-minute session blocks. Compare game and session intervals before assigning direction. Changes in contributing-game coverage or observed color or opponent-band weights route interpretation to composition review. Thin windows, unknown metadata and unstable directions retain their measured differences with a status and no trend label. No-observed-variation and degenerate intervals are surfaced.
- Each game's manifest entry carries its canonical game, source and selected run IDs, fingerprint, coverage, contributions and episode anchors. Use `GET /api/analysis/performance/evidence/{manifest_id}/{game_id}` for the game's plies, Before/After observation IDs, line ranks, critical revisions, reuse origins, eligibility reasons and membership in the top-loss subset. The response supplies Game Viewer links with canonical UUID formatting. Source-only facts point to the source game. The API reads and validates only that game's selected run, with no report aggregation or resampling. The legacy `evidence_game=<uuid>` query adds evidence to the already cached report shape. An invalidated or evicted manifest returns HTTP 409. A game outside a cached manifest returns 404.

## Validation and local performance

The production calculation was compared with the [pre-acceptance validation refresh](PERFORMANCE_REFRESH_REPORT.md) on its private frozen SQLite snapshot, using the same membership, dates and principal search profile. Membership checks, supported bootstrap intervals, source scores and rating endpoints agreed. Verified aggregate counts reconcile when summing tier-specific numerators and denominators for audit.

| Measure | Development | Holdout | Adjacent prior |
| --- | ---: | ---: | ---: |
| Population / analyzed | 173 / 173 | 33 / 32 | 15 / 15 |
| Eligible standard pairs | 6,053 | 1,110 | 601 |
| Mean WDL loss | 5.44 pp | 6.10 pp | 4.13 pp |
| ACPL | 55.53 | 62.38 | 41.49 |
| Preliminary major | 823/4,035 | 164/724 | 53/395 |
| Top 10% loss share | 77.41% | 74.62% | 84.54% |
| Missed opportunities | 440/2,061 | 82/447 | 37/314 |
| Conversions | 82/141 | 13/23 | 8/14 |
| Recoveries | 54/104 | 11/19 | 3/5 |

The +1.97 pp holdout-minus-prior loss is reported with insufficient support because the prior period has 15 games. The production API suppresses its trend intervals under the per-window floor; the refresh report retains below-floor bootstrap intervals for research.

## Optimization before 09.5.3

### Cache and replay

`X-Performance-Cache` reports `miss`, `hit` or `uncached` on report requests. The in-process LRU holds up to eight responses and uses a 32 MiB estimated storage budget for encoded bodies and their compact game indexes. Filter changes select a different key. The methodology version and [transactional analytics revisions](DATA_MODEL.md#stage-0952-analytics-revisions) protect cached inputs. When the analytics revision advances, the cache checks the report's selected canonical games, their revisions and the exclusion counts shown in the response. A committed change outside that scope leaves the report and its evidence available. Checkpoints, ETA, queue telemetry and unpublished runs leave the analytics revision unchanged. Uncommitted writes are invisible. A file replacement or restore resets the watcher and cache. A coherent report superseded by a relevant commit before publication can still be returned as `uncached`. Its drill-down requires loading a current manifest. Oversized responses can be served uncached too.

The original profile on 173 games spent 6.97 of 9.60 instrumented seconds in position-value validation, including 5.94 s in legal UCI replay. Resampling took 1.16 s. The optimization reuses proven PV prefixes and main-line tails from the same legal board, avoids decoding identical configurations repeatedly and stores sufficient per-game statistics rather than retaining the corpus's full replay results. Concentration resamples use an integer histogram and recompute the cutoff in every draw. The draws, seed, thresholds and interval rules stay the same. The same eligible-run reader and before/after evidence can feed Phase and Time Analytics.

Large misses use up to four replay processes, with lowered process priority where supported. The roster and its revisions come from one read transaction. Each worker verifies the selected game's revision in its own snapshot. The parent checks the report scope between batches and before publication. If a relevant write overlaps replay, it stops scheduling further batches and uses a single coherent read transaction for the fallback. The evidence manifest binds its scope and database epoch, and detail requests recheck that scope after reading the selected game. Only one cold build per app runs at a time. Readers use read-only SQLite connections and never acquire the application's write lock. Cold reads can temporarily increase WAL retention until their snapshots close.

### Benchmark

The 200-game case uses 200 archived games from the frozen validation corpus. The 1,000- and 5,000-game cases repeat those stored histories and analysis records under separate IDs in disposable databases to measure scaling; they provide no independent chess evidence. Each cold run starts with an empty report cache and fresh replay processes. Warm and detail columns are medians of ten operations after that run. Timings include response serialization, with HTTP measured separately. The OS page cache was left under normal host management. The database, fixture generator and raw benchmark scripts remain local under `/tmp/chess-perf-opt.PcM5C0/`.

| Games | Cold report | Warm report | One-game detail | Cache accounting | Peak process-tree RSS |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 200 | 1.84 s | 0.017 ms | 20.8 ms | 0.48 MiB | 329 MiB |
| 1,000 | 7.38 s | 0.016 ms | 17.5 ms | 2.35 MiB | 346 MiB |
| 5,000 | 38.00 s | 0.021 ms | 18.1 ms | 11.69 MiB | 424 MiB |

Peak RSS is the sum for the app and replay subprocesses, including shared pages. At 5,000 games the parent process was about 158 MiB after the request and its encoded report was about 9.25 MiB. The per-app response cache is bounded separately from worker memory and transient calculation state.

A loopback HTTP run on 200 games returned the first report in 1.72 s, a warm report in 1.6 ms and one-game evidence in 22.4 ms. A concurrent 5,000-game benchmark raised the 200-game cold HTTP time to 2.41 s. The idle-host target was met on this machine; contention and fewer available CPUs can raise cold latency. The HTTP probe also verified a foreign Origin returns 403.

The three frozen validation windows matched the previous implementation for all 31 unaffected metric objects in each window, including all reported intervals, within floating-point tolerance. Confirmed player time losses and denominators remained 1/173, 2/33 and 0/15 on these records. The new rejection cases cover conflicts, incomplete attribution and timed draws.

### Active queue benchmark after selective invalidation

The probe used a disposable copy of the real 173-game development window. An existing game was explicitly requeued and claimed without starting an engine. A separate thread listed 20 jobs and committed simulated progress, checkpoint, ETA and telemetry changes to the running job. Each version had its own copy of the same snapshot. Warm and evidence measurements are medians after the new report was cached.

| Measure | Global invalidation at `5c915fd` | Selective analytics revisions |
| --- | ---: | ---: |
| Cold report during queue writes | 5.96 s, uncached | 1.72 s, cached |
| Warm report during queue writes | Unavailable | 0.048 ms, 12/12 hits |
| Evidence during queue writes | Unavailable | 32.8 ms, 12/12 served |
| Median queue read plus write while idle | 44.0 ms | 43.0 ms |
| Median queue read plus write during test | 167.5 ms | 54.8 ms |
| 95th percentile during test | 221.5 ms | 311.3 ms |

Queue sampling intervals differ because the cold reports finished at different times. The probe recorded 38 operations with global invalidation and 26 with selective invalidation. The short run still showed tail-latency spikes during parallel replay. It measures read and write contention on this host. Native engine throughput was outside the probe. The private fixture and benchmark script are in `/tmp/chess-perf-revisions.diE8to/`.
