# Performance Analytics API — Stage 09.5.2

The read-only API implements the [approved Performance methodology](PERFORMANCE_SPECIFICATION.md) through the existing loopback application and restore gate. It reads a consistent SQLite snapshot per request and releases the read transaction before resampling. Calculations require neither an engine nor an upstream service. This stage adds no schema, persistent aggregate, Phase Analytics, Time Analytics or dashboard.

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
- `score`, `win`, `draw`, `loss_result` and `time_forfeit` use eligible source records independently of engine coverage. Scores are also available by player color and opponent-minus-player rating groups below −100, within ±100 and above +100. `rating` reports ordered pool-local observations, endpoints and delta when the endpoints are unambiguous. Missing or unmatched ratings stay visible in coverage.
- Apply 20 contributing games and 100 move units independently to each move metric and 20 games to each game metric, in each window and slice. Supported estimates use 2,000 game-cluster samples with seed 9512 and percentile intervals. Fewer than 95% defined samples suppress the interval. History also tests 60-minute session blocks. Compare game and session intervals before assigning direction. Changes in contributing-game coverage or observed color or opponent-band weights route interpretation to composition review. Thin windows, unknown metadata and unstable directions retain their measured differences with a status and no trend label. No-observed-variation and degenerate intervals are surfaced.
- Each game's manifest entry carries its canonical game, source and selected run IDs, fingerprint, coverage, contributions and episode anchors. Repeat the same query with `evidence_game=<uuid>` for that game's plies, Before/After observation IDs, line ranks, critical revisions, reuse origins, eligibility reasons and membership in the top-loss subset. The response supplies Game Viewer links with canonical UUID formatting. Source-only facts point to the source game. Compare `manifest_id` with the original response before displaying drill-down for a saved aggregate. Requests regenerate evidence from current records and do not retain deleted or superseded inputs.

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

On the same local machine, three serial measurements per scenario included an uncached read-only connection, evidence validation, resampling, and JSON serialization. Median development latency was 4.13 s (173 games), holdout plus prior was 1.12 s (48 games), and one report over the complete frozen cohort was 4.88 s (206 games, about 383 kB). One drill-down over that full filter took about 4.89 s. These measurements describe this corpus and host. Evaluation and evidence requests perform the calculation on demand, so latency grows with selected evidence and resampling work. A separate real HTTP check with Uvicorn bound to loopback and startup services disabled exercised cohort/profile discovery, the prior report's 601 eligible pairs, and HTTP 403 for a foreign Origin. The private snapshot and corpus identifiers remain local.
