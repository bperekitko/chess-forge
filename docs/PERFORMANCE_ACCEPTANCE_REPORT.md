# Performance & Time Analytics Final Acceptance — 09.5.7

## Result

Acceptance verification passed for the approved 09.5 scope. The implementation reviewed is `216c52e`, including the v3 dashboard and **Understand & Improve** dialogs. [Quality #104](https://github.com/bperekitko/chess-forge/actions/runs/50106614113) passed on that exact revision. It ran the full backend and frontend suites, Playwright, build and static checks. [Quality #103](https://github.com/bperekitko/chess-forge/actions/runs/50067802965) covers the underlying v3 dashboard revision. The user explicitly accepted Stage 09.5.7 and closed Stage 09.5. The user separately authorized the Stage 09.6.1 methodology specification.

| Acceptance area | Result and verification |
| --- | --- |
| Metric correctness and eligibility | The approved [validation refresh](PERFORMANCE_REFRESH_REPORT.md), [Phase Analytics validation](PERFORMANCE_API.md#phase-validation-and-benchmark) and [Time Analytics validation](PERFORMANCE_API.md#time-validation-and-benchmark) establish reference counts and estimates. Quality #104 covers these calculation paths and fixtures for canonical games, exact evaluation pairs, latest completed run, attained depth, phase and material strata, archive clocks, source outcome attribution and adjacent windows. On the 206-game archived benchmark, dashboard and explicit cohort selection returned identical metric, rating, coverage, phase and time objects for the same compatible scope. |
| Default scope and filters | The [v3 local-corpus browser check](TESTING.md#stage-0956-performance-dashboard) verified 215 included games with valid results, 209 analyzed games in a compatible group of 211, and 7,329 eligible moves. It exercised the four tabs at desktop and mobile widths, closed filters, White filtering and reset. CI covers mixed-cohort source results and automatic engine selection. Rating and historical inference stay within compatible scopes. |
| Missing data, sample floors and uncertainty | Passing fixtures distinguish missing values from measured zero, suppress unsupported phase and clock estimates, and exercise game and move floors, game-cluster intervals, session sensitivity and the composition gate. The dashboard identifies insufficient evidence and keeps statistical qualifications in the metric dialog. |
| Guidance, exercises and evidence | The Performance browser scenario checks hypothesis wording, practical guidance, collapsed methodology and evidence, and links to the seeded Tactical warm-up and Endgame practice templates and their existing resources. It opens an eligible move at the selected run and ply and verifies recovery after manifest expiry. |
| Cache and restore | The passing suite covers committed revisions, uncommitted writes, queue telemetry, concurrent calculation and read checks, and restore validation. Targeted acceptance checks additionally verify that a mixed dashboard report refreshes on a diagnostic exclusion while the unrelated filtered scope stays warm. The dashboard restore round trip checks that an old manifest expires, the compatible engine scope and all-source scope match the snapshot, the rebuilt evidence opens, the next request hits cache and the analytics revision ledger matches the backup. |

## Latency probe

The probe used a disposable copy of the same 206-game archived Chess.com Rapid 10+0 cohort used for the published Time Analytics benchmark. Both request modes used the principal fixed-depth profile and the same date cutoff. Each mode used three cold builds with fresh replay processes and 30 warm report and evidence reads. Medians include cache service and response encoding. The existing benchmarks cover loopback HTTP, larger synthetic histories and queue contention.

| Request mode | Cold | Warm | One-game evidence | Encoded report |
| --- | ---: | ---: | ---: | ---: |
| Explicit cohort | 3.590 s | 0.007 ms | 26.648 ms | 1,294,091 bytes |
| Dashboard | 3.781 s | 0.006 ms | 26.739 ms | 1,465,367 bytes |

On this host the dashboard added 0.191 s to the cold median and about 171 kB to the response, which includes the separate source population and supporting-game index. Warm and one-game evidence medians were effectively unchanged. The earlier smaller cold timings predate parts of Phase and Time Analytics. The current cold latency depends on corpus size, compatible replay workload and system contention.

## Remaining limitations

- The validated clock analysis remains limited to archived, rated, standard-start Chess.com Rapid 10+0. Archive quantization, lag and corrections affect recorded debit. Generalized clocks, full-game phase shares, pressure and prolonged-debit quality contrasts remain **TBD** under the [approved scope](PERFORMANCE_SPECIFICATION.md#archived-chesscom-rapid-100--approved).
- Cross-profile bridges remain **TBD**. Mixed-cohort outcome summaries are descriptive. Thin samples, missing metadata and composition or coverage changes can prevent a trend interpretation. Observed clock and quality contrasts support association only.
- Secondary slices, including verified tiers, position-state and material strata, and selected MultiPV summaries, remain available through the API. The approved v3 dashboard foregrounds a compact set of summaries. Reports outside the cache budget or from an invalidated manifest may require a reload to inspect evidence.
- Metric guidance supplies practice methods and hypotheses to check. Competency assessments, personalized diagnoses and automatic training recommendations are outside this acceptance.

No blocking defect was found. Acceptance adds a report and targeted regression coverage.
