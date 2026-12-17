# Performance & Time Analytics — Pre-acceptance validation refresh

## Status and reproduction

**Approved** — The user accepted 09.5.1.2c and commit `657152b`. This follow-up uses completed stored analysis as of 2026-12-17 09:46 CET. The [frozen protocol](../tools/diagnostics/performance_protocol.json), evidence gates, formulas, sensitivity thresholds, support floors and bootstrap settings were used as published. The user subsequently approved these results and all eight methodology decisions in [09.5.1.3](PERFORMANCE_SPECIFICATION.md#methodology-acceptance).

The original private manifest and previous snapshots were unavailable at their documented temporary paths. Membership was reconstructed from current canonical games whose earliest retained source was recorded before 2026-12-15 21:32 CET, the end of the minute recorded for the 09.5.1.2c snapshot. Applying the original whole-day split to these records recovered the published 210 canonical games, 173 development games and 33 holdout games, cutoff 2026-09-10 and player decision counts 6,055 and 1,150. The adjacent prior window still contains 15 games and 601 player decisions. Selecting the first 43 principal-profile completions and, separately, completions through the recorded 09.5.1.2c minute reproduced the published analytic counts, loss, ACPL and concentration in each window. These are aggregate corroborations. Exact equality of historical manifest IDs could not be independently checked. The two later imports, played on December 16 and imported December 17, stay outside both cohorts. Historical windows remain [2026-06-05, 2026-09-10) and [2026-09-10, 2026-12-16).

The snapshot was made through the existing read-only SQLite backup command. Both manifests came from that copy. The principal identity is Stockfish 19, 3 threads, 128 MiB, depth 18 capped at 5 s, MultiPV 1 and the original standard search and policy versions. The 20-thread profile remains separate. No engine work or production implementation was started.

| Local input | SHA-256 |
| --- | --- |
| Snapshot | `96b32ddb292d0722d49c05672a420ec048812723f863ef2268817ef2179ad36b` |
| Reconstructed split | `8248628df398167364d644d33066c918462983d062a07ee0bb5475bb2a9e3ac6` |
| Performance manifest | `eb31585f992bb6a06bc6c90d516f084b50a720bf42bc0743ca3d600aef4cc0fd` |
| Clock manifest | `1b90572fb9601354c3410973cab46bdf9f6e391fff558e12163e5d790d3f6eb4` |

The private snapshot, manifests, replay script and result files are in `/tmp/chess-forge-refresh.b0FqlQ/`. Use the [prior reproduction commands](PERFORMANCE_REVALIDATION_REPORT.md#reproduction) with `reconstructed-split.json` as the original input. For extended sample checks, call the existing `window` and `timing_window` evaluators on the same last-N development game lists. The replay script also computes current results restricted to games with historical compatible evidence. The three diagnostics test files passed 17 tests.

## Comparison with previous validations

| Measure | 09.5.1.2 development / holdout | 09.5.1.2c development / holdout | Refresh development / holdout |
| --- | ---: | ---: | ---: |
| Selected compatible completed games | 7 / 32 | 24 / 32 | 173 / 32 |
| Eligible standard pairs | 248 / 1,105 | 922 / 1,105 | 6,053 / 1,110 |
| Move-weighted loss (pp) | 4.47 / 6.06 | 5.33 / 6.06 | 5.44 / 6.10 |
| Game-weighted loss (pp) | 4.70 / 6.12 | 5.39 / 6.12 | 5.49 / 6.13 |
| Preliminary major | 21/167 and 160/716 | 123/619 and 160/716 | 823/4,035 and 164/724 |
| ACPL | 44.43 / 61.79 | 48.22 / 61.79 | 55.53 / 62.38 |
| Top 10% loss share | 84.51% / 75.26% | 77.87% / 75.26% | 77.41% / 74.62% |
| Missed opportunities | 10/91 and 78/442 | 83/452 and 78/442 | 440/2,061 and 82/447 |
| Paired opening snapshot change (pp) | +10.26 / +10.90 | +11.30 / +10.90 | −1.48 / +11.21 |
| Valid recorded debits | Unavailable | 5,610 / 1,089 | 5,610 / 1,089 |
| Debit joined with standard loss | 0 / 0 | 861 / 1,046 | 5,608 / 1,051 |
| Adjusted rapid minus intermediate loss (pp) | Unavailable | −2.71 / −4.85 | −3.61 / −5.03 |

The [original validation](PERFORMANCE_VALIDATION_REPORT.md) had 44 completed runs and 67 incomplete across profiles, and [09.5.1.2c](PERFORMANCE_REVALIDATION_REPORT.md) had 61 and 50. The refresh has 222 completed and zero incomplete, with 221 completions in the principal profile across all settings and controls. The [09.5.1.2b archive audit](CLOCK_VALIDATION_REPORT.md) assessed import and clock eligibility independently of engine evidence. It found exact raw/canonical alignment across 14,461 plies in 207 Chess.com games, 6,699 eligible local-player debits out of 7,205 at 10+0 and 26 increment candidates. The two refreshed frozen cohorts still supply those same 6,699 debits. Analytical joins grew while clock eligibility stayed fixed. Archive quantization and corrections remain unverified.

### Coverage, reanalysis and observed history

From 09.5.1.2c to the refresh, development grew by 149 already-played games with newly available evidence. On the same 24 previously covered games, latest-run loss moved from 5.33 to 5.26 pp (922 to 929 pairs). The full development estimate is 5.44 pp, a further +0.18 pp from adding the newly covered games. Four of those 24 games changed selected run. The same 32 covered holdout games include four replaced runs. Their net change of five pairs and +0.04 pp comes from reanalysis of past moves. Ten games in the frozen frame have multiple compatible completions. Coverage-prioritized selection differs from latest-run selection for one game and adds one pair. Source-only facts are fixed across snapshots, including 92.5/173 and 14.5/33 points and 1/173 and 2/33 confirmed player losses on time.

The equal-length historical comparison is a separate measurement of different games. Holdout-minus-prior loss is now +1.97 pp (6.10 versus 4.13), with game interval [+0.21, +3.73] and session interval [+0.45, +3.88] pp. Earlier game intervals included zero. Prior coverage increased from 7 to 15 games and has reached the size of that window. Its 15 games still fall below the 20-game floor and differ in color and opponent mix from holdout. The corresponding source rating deltas are +19 and −36 within the same pool. The observed historical difference is descriptive. These data do not establish a change in underlying skill.

## Nested development samples

The samples take the last N canonical development games before applying eligibility and share games by construction. The original 25/50/100 windows all furnished 7 games and 248 pairs, with identical loss of 4.47 pp. In 09.5.1.2c all three furnished 24 games and 922 pairs, with loss of 5.33 pp. Their unchanged point estimates reflected saturation of the eligible sample. The refresh covers every requested game in the available windows.

| N | Games / pairs | Pooled / game-weighted loss (pp) | Pooled 95% interval (pp) | Major | Top 10% | ACPL | Misses | Paired opening change (pp) | Adjusted rapid contrast (pp) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 25 | 25 / 943 | 5.19 / 5.12 | [3.79, 6.65] | 19.34% | 78.19% | 48.06 | 17.71% | +10.86 | −2.68 |
| 50 | 50 / 1,812 | 5.42 / 5.41 | [4.59, 6.31] | 19.41% | 79.21% | 51.53 | 20.09% | +2.37 | −2.51 |
| 100 | 100 / 3,316 | 5.36 / 5.39 | [4.70, 6.04] | 19.70% | 78.17% | 54.90 | 19.66% | +0.46 | −2.78 |
| 200 | 173 available | — | — | — | — | — | — | — | — |
| Full development | 173 / 6,053 | 5.44 / 5.49 | [4.98, 5.91] | 20.40% | 77.41% | 55.53 | 21.35% | −1.48 | −3.61 |

Loss, preliminary major and concentration vary modestly across the three available sizes. The loss interval narrows as coverage increases. ACPL and missed-opportunity rate move more with sample composition, and the opening checkpoint contrast changes materially. Development endgame loss spans 5.01, 4.37 and 3.97 pp across 25, 50 and 100 games, with 10, 24 and 48 endgame games. The endgame floor first clears at 50. Known recovery outcomes span 9, 27 and 55 games, with 7, 18 and 32 recoveries. These nested chronological samples mix size and period effects.

## Reassessment of previously sparse metrics

| Candidate | Refreshed support and recommended scope |
| --- | --- |
| Endgame phase loss | Development now passes at 89 games and 1,556 pairs (3.99 pp). Holdout has 13 games and 217 pairs. Recommend descriptive loss in slices that pass the existing floor. Opening and Middlegame pass in both. Phase-specific major rates require their own labelled denominators. Holdout Opening has 77 labels. |
| Material configurations | Three grouped development strata pass (21 games/159 pairs, 25/187 and 26/124). Each has symmetric player and opponent material with pawns present and, respectively, one rook and one minor, two rooks and one minor, or two rooks and two minors. Zero exact strata and zero holdout grouped strata pass. Recommend descriptive grouped drill-down with exact tuples retained. Defer material trends. |
| First significant opening error | Classifiable in 173 and 32 games, with 20 and 3 events. Frequency clears the game floor in both. Median full move is 4.5 and 4, with bootstrap intervals [4, 5] and [4, 6]. Recommend descriptive frequency and event-linked timing with event counts visible. Holdout's timing estimate rests on three events. Paired checkpoints clear the game floor (161 and 32), but both change intervals include zero. |
| Conversion and recovery | Conversion clears in both (82/141 and 13/23). Excluding documented time and administrative endings gives 74/132 and 13/22. Observed recovery clears in development (54/104) and misses the floor in holdout (11/19). Of 54 development recoveries, 51 cross after opponent moves and 32 of those show a swing of at least 10 pp. Recommend gated descriptive rates and linked episodes, with no defensive skill inference. |
| Targeted verification and MultiPV | In development, 2,184/6,053 moves selected and 866 resolved, including 823/823 preliminary majors selected versus 963/3,212 other labels. Major boundary changed in 34/794 comparable label pairs (33 downgrades); neither opportunity boundary changed among 159 eligible deeper pairs. The depth-22 partial-root 3-line tier clears in development (407 positions/128 games) and misses the move floor in holdout (52/22). Recommend selected-position descriptions within a declared tier. Maintain the full-root condition for claims about all legal moves. |
| Rapid debit versus intermediate | Adjusted loss replicates across development and holdout (95% intervals [−4.35, −2.86] and [−6.95, −3.07] pp). Development rapid thresholds of 1% and 4% give −3.75 and −3.61 pp. Middlegame clears common support in both. Endgame clears for development only. Partial-root MultiPV adjustment now clears in development (185/188 loss moves, 94/89 games), with only 17/23 moves in holdout. Recommend overall and supported phase descriptions. Keep the MultiPV result scoped to selected evidence. |
| Pressure, prolonged debit and full-game phase shares | Pressure has 65/28 jointly eligible common-support moves on its rare side and prolonged has 69/20. Both remain below 100 units. Adjusted pressure loss changed from −5.25 to +1.86 pp in development, and its direction changes at the 15 s sensitivity. The positive prolonged development interval still rests on insufficient support. Zero games pass the full-sequence clock gate. Defer these quality contrasts and full-game phase shares. |
| Historical and opponent-band trends | Prior window has 15 games; every development game is within ±100 rating points and holdout has one game outside. Retain descriptive source records and matched denominators. Defer direction labels and thin-band inference. |

## Decisions proposed for 09.5.1.3

All eight recommendations below are **Approved** in 09.5.1.3. This table preserves the original proposals and the validation limits they specify.

| Decision | Recommendation |
| --- | --- |
| Population and runs | Use one canonical game, explicit inclusion and declared player, setting, pool, time control, rated status, variant and start filters. Use latest compatible completed run for all metrics, with completion time and run ID as tie-breakers. Use source records independently for source metrics. Freeze comparable evaluation manifests and retain exclusions, coverage and provenance. Require an overlapping validated bridge or display a series break. |
| Loss, errors and phase | Ratify pooled native-WDL loss and equal-game sensitivity, preliminary and verified label denominators separately, top 10% concentration and secondary finite ACPL on its own denominator. Use Before phase and the published position-state bands. Apply the per-metric floors, including gated Endgame and grouped material summaries, with exact material retained for drill-down. Use paired move-10/15 snapshots and the .10 first-significant opening rule with prefix eligibility and event counts. |
| Opportunities and episodes | Ratify .65/.10 for per-move misses, known-outcome denominator and observable bounds. Keep same-root and mate corroboration separate. Use the first .80 conversion event and first .20 recovery event with recovery at .50 and published gap/censoring rules. Offer descriptive rates where supported, final nonloss and documented ending sensitivity separately, with linked opponent and player contributions. |
| Choice complexity | Ratify the specification's near-best proxy and declared search tiers with counts and evidence links. Limit aggregate descriptions to the selected, eligible tier under the same floors. Preserve partial-root/full-root distinction and separate lone legal moves. Keep targeted verification and the MultiPV-adjusted clock result out of population-wide interpretations. |
| Clocks | Approve the archived Chess.com Rapid 10+0 recorded-debit gate and lexical uncertainty envelope. Keep thresholds of 30 s, 2% and 20%. Allow descriptive source bands, valid per-phase and targeted means, and rapid/intermediate associations using common phase × Before-state support where floors pass. Record provenance and ambiguous boundaries. Defer full-game phase shares and unsupported quality contrasts. Live quantization, corrections, increment, staged controls and other providers remain **TBD**. |
| Scores, rating and endings | Use valid completed outcomes including documented forfeits, count player losses on time over identifiable termination/results and retain unknowns. Keep ordered rating endpoints and observations pool-local, with separate missing metadata and the published opponent gaps below −100, within ±100 and above +100. Report administrative/time sensitivity for episodes. |
| Sample floors, uncertainty and history | Keep 20 games and 100 eligible units for moves, 20 games for game metrics and the separate endpoint ordering rule. Apply floors per displayed metric, slice, window and contrast side after common-support filtering. Use 2,000 game-cluster draws, seed 9512, percentile intervals and suppression below 95% defined. Flag degenerate estimates. Retain the 60-minute block sensitivity for historical validation. Use adjacent equal-length windows, disclose composition and coverage changes and withhold a direction label when support or direction is unstable. |
| Validation and interpretation | Require exact fixture eligibility/counts and agreement within stated display rounding. Keep evidence drill-down and exclusion reasons for every metric. Additional provider and profile tolerances remain **TBD** pending matched evidence. Use descriptive deterministic explanations and distinguish engine measurements, observed outcomes and hypotheses. |
