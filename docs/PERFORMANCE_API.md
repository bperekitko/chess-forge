# Performance Analytics API — Stages 09.5.2–09.5.3

The read-only API implements the [approved Performance methodology](PERFORMANCE_SPECIFICATION.md) through the existing loopback application and restore gate. On a cache miss it reads a consistent SQLite generation and closes the read transactions before resampling. Cache hits reuse the prepared response. Calculations require neither an engine nor an upstream service. The API includes Performance and Phase Analytics and derives both from the existing schema.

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

## Dashboard scope

With `dashboard=true`, report discovery automatically resolves one engine-compatible cohort, profile and attained depth using the [dashboard selection rules](PERFORMANCE_SPECIFICATION.md#dashboard-implementation--0956). The original explicit selection behavior remains available without this flag. `current` and `prior` contain the compatible analysis group. `source_results` contains separate descriptive windows over the entire filtered population, with valid outcome metrics and rating observations partitioned by comparable group. A single comparable cohort shares the established historical comparison results. Mixed-cohort source metrics carry no historical direction.

The report and its evidence index share the same database revision scope. Dashboard entries include player names, exact eligible opening and endgame contributions, top-loss membership and common-support clock participation. Decision evidence includes source SAN and the full move number. Under a zero denominator, values remain null.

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


## Phase Analytics

Each selected window exposes `phase_analytics` for the same cohort, canonical games, latest compatible runs and attained-depth slice as the main metrics. Use the existing `color` filter for White and Black views.

- `opening_snapshots` covers standard starts after full moves 10 and 15 at positions 20 and 30. Each checkpoint reports eligible, ended-early, reached-with-missing-evidence and excluded-start counts. Phase labels describe the material at the checkpoint. `paired_snapshot_change` uses move 15 minus move 10 on games with both observations.
- `first_opening_error` reports the number of significant first events among classifiable games and the median full-move number among those events. A position outside Opening ends the initial segment even if a later position returns to Opening. Classification requires a complete eligible player-move prefix through the event or complete eligible coverage through the segment for a negative. The per-game evidence records the event or the first blocking gap and available verification. The confirmation counts describe selected first events with corroborating evidence.
- `phases` reports pooled expected loss, equal-game sensitivity, preliminary majors and targeted verified majors by compatible verification tier. The phase and position-state bands use the player's Before position. Coverage reports missing or incompatible pairs, absent labels and stored verification outcomes, including documented skips and surviving search links. A game with no replay in the selected evidence slice contributes its known decision count to the unknown phase. An unknown source decision count is recorded in the window coverage.
- `endgame_material` includes exact and grouped Before tuples with the player first and the opponent second. The exact order is queen, rook, bishop, knight and pawn counts. The grouped order is queen count, rook count, combined minor count and pawn presence. Each material and position-state slice applies its own support floor. Material summaries are descriptive.
- Phase estimates with insufficient support expose counts and a null displayed value. The median has an event denominator and no additive numerator. Expectation numerators use the same integer units as the existing Performance metrics. Supported estimates use the existing game bootstrap. The primary opening and phase-quality metrics include historical comparisons when requested, with the established coverage, composition and session-sensitivity gates. Material, position-state and targeted verification slices are descriptive within each window.
- Read `games[].phase_opening` for checkpoint observations and first-event status under the report manifest. Game detail adds `phase_strata`, `phase`, `position_state` and `endgame_material` to each decision, alongside the linked observations, labels, verification and exclusions. Material stratum IDs contain the exact JSON tuple shown in the corresponding summary row. `standard_position_indexes` maps stored standard position IDs to replay indexes, including ineligible positions that explain checkpoint gaps. The same manifest and evidence route apply throughout.

### Phase validation and benchmark

Production API results were compared against the [pre-acceptance refresh](PERFORMANCE_REFRESH_REPORT.md), which reconstructs the earlier [validation](PERFORMANCE_VALIDATION_REPORT.md) and [revalidation](PERFORMANCE_REVALIDATION_REPORT.md) frames. The check used disposable copies of the refreshed SQLite snapshot and the published principal profile. Counts and point estimates agreed for checkpoints, paired differences, first events, phase loss and preliminary major counts, and all exact and grouped material rows in the development, holdout and adjacent prior windows.

| Phase measure | Development | Holdout |
| --- | ---: | ---: |
| Eligible move-10 / move-15 observations | 168 / 161 | 32 / 32 |
| Paired games and expectation change | 161, −1.48 pp | 32, +11.21 pp |
| First significant events / classifiable games | 20 / 173 | 3 / 32 |
| Endgame loss evidence | 1,556 pairs / 89 games | 217 pairs / 13 games |
| Supported exact / grouped endgame loss rows | 0 / 3 | 0 / 0 |

The development first-error median is 4.5 on 20 events. The holdout median is suppressed by the game floor. The holdout Endgame estimate is also suppressed. Both paired checkpoint intervals include zero.

The benchmark used the existing 206-game Chess.com Rapid 10+0 cohort from the refresh on the same host and migrated disposable database. Each cold measurement started with an empty report cache and fresh replay processes. Cold results are medians of three builds. Warm and evidence results are medians of 30 operations. Timings cover the cache service and response encoding, excluding HTTP transport.

| Revision | Cold | Warm | One game of evidence | Report response |
| --- | ---: | ---: | ---: | ---: |
| `d725d19` | 1.83 s | 0.023 ms | 16.73 ms | 410,634 bytes |
| Phase Analytics | 2.31 s | 0.028 ms | 17.56 ms | 1,108,736 bytes |

## Time Analytics

Each selected cohort window returns `time_analytics` under the existing report and evidence manifest. The supported archive scope is rated, standard-start Chess.com Rapid 10+0 with the Chess.com archive as the primary source. Overall, phase and band statistics use source replay independently of engine coverage. Critical-decision means count each active flagged player ply once in the selected completed run. Confirmed time forfeits remain in the competitive results metrics and use source outcomes.

- `coverage` reports recorded player decisions, eligible debits, source phase and selected-run joins, critical coverage, ambiguous bands and the independent loss, classification and MultiPV joins. `first_exclusions` counts excluded decisions once. `exclusion_flags` retains overlapping reasons.
- `means` reports nominal recorded clock debit in seconds. `frequencies` reports percent among eligible decisions with an identifiable status in the respective pressure or debit band family. Both expose their numerator, decision count, distinct game count and uncertainty. Historical comparisons use the existing adjacent-window coverage and session checks.
- `rapid_vs_intermediate` reports standard expected loss and preliminary major errors separately, overall and by phase. Each row gives both denominators before and after common phase × Before-state support, game counts, the excluded strata and adjusted and unadjusted differences in percentage points. Values require 100 decisions and 20 games per side on common support. Supported results use 2,000 game-cluster draws with seed 9512. Association rows describe the corresponding window.
- `selected_multipv_tiers` identifies separately reported search tiers, including search limits, line counts and full-root status. Adjustment within a tier further stratifies by one versus multiple near-best searched lines. The result describes selected critical positions with validated stored alternatives.
- Game evidence gives the canonical and primary source references, linked same-color plies, raw clock tags and precision, canonical readings, lexical screening envelopes, exclusions, Before phase and position state, and available evaluation, critical flags and MultiPV references. Phase and band gaps are explicit. Source-only detail links to the game record.

The lexical envelope screens classifications. Archive quantization, lag and correction uncertainty remain. Full-game phase shares, pressure and prolonged debit quality contrasts, increment, staged controls and other providers remain deferred under the [approved clock scope](PERFORMANCE_SPECIFICATION.md#archived-chesscom-rapid-100--approved).

### Time validation and benchmark

Production results were checked on a migrated disposable copy of the archived corpus against the [clock audit](CLOCK_VALIDATION_REPORT.md) and [refresh](PERFORMANCE_REFRESH_REPORT.md), using their published cohort split and principal profile.

| Measure | Development | Holdout |
| --- | ---: | ---: |
| Eligible recorded debits / player decisions | 5,610 / 6,055 | 1,089 / 1,150 |
| Eligible debits joined to standard loss | 5,608 | 1,051 |
| Mean nominal debit | 10.56 s | 11.61 s |
| Adjusted rapid minus intermediate loss | −3.61 pp | −5.03 pp |
| Common-support rapid / intermediate loss units | 2,840 / 2,533 | 483 / 498 |
| Main partial-root MultiPV tier, common loss units | 185 / 188 | 17 / 23 |

The archive had 506 exclusions across 7,205 player decisions and zero games with full clock and phase coverage. Band counts, joint denominators and supported loss and preliminary-major estimates matched the reference, including the supported phase contrasts. The main partial-root MultiPV contrast clears the floor in development. Its holdout estimate is suppressed. Source replay classified phases for all 1,089 holdout debits, including the 38 without selected-run evidence. The 15-game adjacent prior window falls below the game floor.

The benchmark covers the same 206 archived games on this host. Cold timings are medians of three builds with empty caches and fresh replay processes. Warm and one-game evidence timings are medians of 30 operations. Timings cover the cache service and encoding.

| Revision | Cold | Warm | One game of evidence | Report response |
| --- | ---: | ---: | ---: | ---: |
| `666dcd3` | 2.51 s | 0.006 ms | 23.35 ms | 1,108,736 bytes |
| Time Analytics | 3.50 s | 0.006 ms | 26.35 ms | 1,294,073 bytes |
