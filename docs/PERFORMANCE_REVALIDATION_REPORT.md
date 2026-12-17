# Performance & Time Analytics — Revalidation 09.5.1.2c

## Status and scope

Revalidation repeated the [original empirical validation](PERFORMANCE_VALIDATION_REPORT.md) on the current completed compatible evidence, with the original canonical game membership and profiles frozen. It applied the authorized [Chess.com Rapid 10+0 clock rules](CLOCK_VALIDATION_REPORT.md) to historical imports for this experiment. This report records the recommendations at the time of revalidation. See [09.5.1.3](PERFORMANCE_SPECIFICATION.md#methodology-acceptance) for the approved methodology and remaining validation limits.

The corpus contains 210 canonical games from one local player. The main frame contains the same 173 development and 33 holdout games as before, with no additions, removals or crossover. The cutoff remains 2026-09-10. Historical windows remain [2026-06-05, 2026-09-10) and [2026-09-10, 2026-12-16). The matched profile retains Stockfish 19, 3 threads, 128 MiB, depth 18 with the 5-second cap, MultiPV 1 and the original standard search and policy identities. Diagnostic eligibility stays independent of analysis availability. The other resource profile and the other controls remain separate.

## Reproduction

The live SQLite source was opened read-only for a disposable backup on 2026-12-15 at 21:31 CET while the queue remained active. No engine searches were launched. Both the analytical and the clock manifests came from the same frozen copy, with snapshot SHA-256 `6646c9a3dc96eaba2b146c97e87a22e5c2f46927aa520231d6ff8e8956550a06`. The stage requires the original frozen manifest for the membership lists. Private inputs from this execution are at `/tmp/chess-forge-performance-9512/final-manifest.json` and `/tmp/chess-forge-performance-9512c/`.

| Input | SHA-256 |
| --- | --- |
| Original manifest | `a340c91e2b30d02c5d70dc7d268cbe19ab98ef0bec991e01c1055e57e7ad09b3` |
| Current performance manifest | `0e906a03b9cef87acede9e4e603c00905cb7dca1faba293ad6b0a3e00eb401e8` |
| Current clock manifest | `2f9e306302f84080168e24df426a020ac4b142172743cea038f9ee3d3295bdf0` |

```bash
umask 077
work=$(mktemp -d)
clock=tools.diagnostics.chess_com_clock_validation
perf=tools.diagnostics.performance_validation
.venv/bin/python -m "$clock" snapshot "$LIVE_DB" "$work/snapshot.sqlite3"
.venv/bin/python -m "$perf" freeze "$work/snapshot.sqlite3" "$work/current.json"
.venv/bin/python -m "$clock" freeze "$work/snapshot.sqlite3" "$work/clocks.json"
.venv/bin/python -m tools.diagnostics.performance_revalidation \
  "$ORIGINAL_MANIFEST" "$work/current.json" "$work/clocks.json" "$work/results.json"
.venv/bin/python -m pytest -q tests/test_performance_revalidation.py \
  tests/test_performance_validation.py tests/test_chess_com_clock_validation.py
```

The evaluator reuses the original formulas, support floors, sensitivity grid and game-cluster bootstrap. The clock analysis matches canonical game and ply to the selected run, uses the verified raw/canonical post-move endpoint match, and retains the 10+0 exclusions. The nominal recorded clock debit is the difference of consecutive same-side clocks. A debit's lexical screening envelope and a conservative starting-clock envelope of ± one lexical step must place the entire observation in a band. The base bands are pressure at up to 30 seconds remaining, rapid debit at up to 2% of the starting clock and prolonged debit at 20% or more. Middle bands use the original strict boundary rules. The starting clock for each contributing decision comes from the previous clock for that colour. Sensitivity runs change one threshold at a time in development.

For quality contrasts, the standardized estimate uses only common phase × Before-position-state strata, weighting each by its pooled eligible observations across the two compared bands. The same calculation is repeated within phase and within each eligible MultiPV tier subdivided by one versus multiple near-best roots. The bootstrap uses 2,000 game-cluster resamples, seed 9512, with common-support weights recalculated per replicate. The original session-block sensitivity is repeated for broad and historical metrics. Clock contrasts use game clusters. Sampling intervals exclude uncertainty from missing analysis and from the provider clock model. The JSON result retains denominators, distinct game counts, stratified estimates, exclusions and interval eligibility.

## Coverage and repeated results

| Measure | Development original → current | Holdout original → current | Adjacent prior original → current |
| --- | ---: | ---: | ---: |
| Games in cohort | 173 → 173 | 33 → 33 | 15 → 15 |
| Games with compatible completed run | 7 → 24 | 32 → 32 | 7 → 15 |
| Eligible standard pairs | 248 → 922 | 1,105 → 1,105 | 248 → 597 |
| Eligible preliminary labels | 167 → 619 | 716 → 716 | 167 → 390 |
| Move-weighted loss | 4.47 → 5.33 pp | 6.06 → 6.06 pp | 4.47 → 4.25 pp |
| Game-weighted loss | 4.70 → 5.39 pp | 6.12 → 6.12 pp | 4.70 → 4.52 pp |
| Preliminary major | 21/167 → 123/619 | 160/716 → 160/716 | 21/167 → 54/390 |
| ACPL | 44.43 → 48.22 | 61.79 → 61.79 | 44.43 → 42.58 |
| Top 10% loss share | 84.51% → 77.87% | 75.26% → 75.26% | 84.51% → 84.27% |
| Opportunities missed | 10/91 → 83/452 | 78/442 → 78/442 | 10/91 → 39/311 |
| Opening snapshots paired | 7 → 24 | 32 → 32 | 7 → 15 |

The snapshot has 61 completed and 50 incomplete runs across profiles, versus 44 and 67 previously. The principal profile has 60 completed runs, 56 in the main frame. Latest versus coverage-prioritized compatible selection changed zero games because none of the 56 had multiple compatible completed runs. Development coverage grew to 11/85 Black and 13/88 White. The holdout result matches the original values and remains evaluation on the same reserved games. The 17 newly covered development games belong to the same original game dates, so changed development aggregates describe coverage changes.

Current development bootstrap intervals were 3.83–6.99 pp for mean loss, 13.69%–26.70% for preliminary major and 66.01%–87.54% for top-10% concentration. The development session-block loss interval was 3.52–6.92 pp. The loss interval narrowed from the original 2.30–7.36 pp. Top 1%, 5% and 10% of moves capture 16.89%, 51.81% and 77.87% of loss versus 25.36%, 64.15% and 84.51% previously. Current intervals were 11.56%–23.00%, 40.43%–65.84% and 66.01%–87.54%. The 25-, 50- and 100-game development samples each contain the same 24 eligible games and 922 pairs. Their loss intervals span 3.88–6.86, 3.91–6.87 and 3.84–6.91 pp respectively. The 200-game development request is still infeasible. These nested windows expose coverage saturation.

Historical holdout-minus-prior expected loss is now +1.81 pp, with game interval [−0.04, +3.64] pp and session interval [+0.14, +3.82] pp. The preliminary-major difference is +8.50 percentage points, with game interval [+1.50, +14.87]. Prior coverage reached 15/15, but the prior window still falls below the candidate 20-game floor and has a different colour and opponent mix. The observed history supports descriptive comparisons only. Source-only facts are unchanged, including development 92.5/173 and holdout 14.5/33 points, timed losses 1/173 and 2/33, and rating endpoints +19 in the adjacent prior window and −36 in holdout. The opponent-gap bands still have little dispersion outside ±100 and rating interpretation remains pool-local.

Development phase loss is 1.68 pp Opening (108 moves/24 games), 6.14 Middlegame (589/24) and 4.96 Endgame (225/10). Both weightings now rank Middlegame above Endgame in development. Holdout phase loss is 1.38, 7.27 and 4.48 pp respectively. Phase ranking in the original development sample was sensitive to the weighting choice. Exact endgame configurations increased from 7 to 63 in development, and grouped configurations from 4 to 27. The largest grouped stratum still contributes only three development and four holdout games. Neither method gives a supported material-specific trend.

Checkpoint gain from full move 10 to 15 averaged +11.30 pp on 24 development pairs, interval [−0.93, +24.08], and +10.90 pp on 32 holdout pairs, interval [−1.23, +23.44]. First-opening-error frequency is 3/24 versus 2/32 classifiable games. The median full move remains 5. The development interval is 4–6 (1,909 defined replicates), and the holdout interval remains suppressed (1,720 defined).

## Opportunity and verification sensitivity

| Development definition | Missed / known opportunities | Conditional rate | Game-weighted | Per all eligible moves |
| --- | ---: | ---: | ---: | ---: |
| Before ≥ .65, loss ≥ .10 | 83/452 | 18.36% | 25.50% | 9.00% |
| Before ≥ .55, loss ≥ .10 | 88/510 | 17.25% | 22.55% | 9.54% |
| Before ≥ .75, loss ≥ .10 | 69/428 | 16.12% | 25.53% | 7.48% |
| Before ≥ .65, loss ≥ .05 | 94/452 | 20.80% | 28.30% | 10.20% |
| Before ≥ .65, loss ≥ .15 | 74/452 | 16.37% | 23.74% | 8.03% |

The base development incidence was 19/23 games with known opportunities. Three opportunities lacked an outcome, giving bounds [18.24%, 18.90%] conditional on observed opportunities. The game interval tightened from [1.26%, 41.94%] to [9.97%, 29.59%]. Holdout remains 78/442 with four unknown outcomes and bounds [17.49%, 18.39%]. The aggregate depends on the denominator, particularly when opportunity counts vary by game.

Conversion increased from 3/6 to 15/23 in development and stayed 13/23 in holdout. Excluding documented time/administrative endings gives 14/21 and 13/22. Observed recovery increased from 3/5 to 7/9 in development and stayed 11/19 in holdout. Final nonloss is 4/9 and 6/19. Development has 149 conversion and 151 recovery first-trigger states unknown; holdout has one of each. All 18 recovery crossings followed opponent moves. Of those, three development and all eleven holdout cases had a detectable opponent swing of at least 10 pp. One development crossing is earliest observed after a gap. Two successful defensive choices in each period carry corroborated targeted evidence. That evidence remains separate from the recovery rate.

Development verification selected 319/922 eligible moves and resolved 111, versus 79/248 selected and 27 resolved previously. All 123 preliminary majors were selected, versus 139/496 other labels (28.02%) and 57/303 unlabelled (18.81%). Opening selection was 21/108 with seven resolved, Middlegame 228/589 with 73 resolved, and Endgame 70/225 with 31 resolved. Low, interior and high states were 24/67, 166/436 and 129/419 selected with 0, 52 and 59 resolved respectively. The holdout remains 398/1,105 selected and 164 resolved. Resolved major shares are 78/111 and 112/164 on these targeted samples. Five of 96 paired labels in development and seven of 142 in holdout crossed the major boundary, all downgrades. In 19 and 30 resolved matched depth-22/depth-24 pairs neither the .65 nor the .10 boundary changed. The selective depth subset leaves boundary behavior on unverified moves unknown.

Mate-inclusive verified missed opportunities are 55/67 development and 59/76 holdout, versus WDL-only 49/67 and 51/76. Development eligible partial-root MultiPV grew from 15 to 34 positions across 13 games, with 5/34 one-near-best roots, mean scarcity .206 and mean gap 5.22 pp. Holdout partial-root evidence is unchanged (14/50 one-near-best, scarcity .38, mean gap 4.25 pp), plus one full-root position with multiple near-best. These checks support evidence drill-down for selected moves and have limited scope as corpus metrics.

## Recorded clock debit, pressure and phase

| Coverage | Development | Holdout | Adjacent prior |
| --- | ---: | ---: | ---: |
| Player decisions in source games | 6,055 | 1,150 | 601 |
| Valid recorded debits | 5,610 | 1,089 | 562 |
| Joint valid debit and recorded phase | 870 | 1,052 | 562 |
| Joint valid debit and standard loss | 861 | 1,046 | 558 |
| Joint valid debit and preliminary label | 575 | 683 | 362 |
| Joint valid debit and eligible MultiPV | 33 | 50 | 21 |
| Full game coverage under first-decision exclusion | 0 | 0 | 0 |

Source-level nominal mean debit was 10.56 s development and 11.61 s holdout. Development phase means were Opening 3.72 s (75 decisions), Middlegame 13.60 s (584), Endgame 5.87 s (211), and targeted critical positions 12.19 s (309). Holdout means were 3.34 s (92), 14.09 s (756), 5.64 s (204) and 14.15 s (387). The first decision exclusion prevents full-game phase time shares under the original definition. Only the moves with eligible phase can support per-phase means.

There were 65/5,609 development and 28/1,089 holdout source moves with identifiable pressure. Of identifiable debit bands, counts for rapid/intermediate/prolonged were 2,841/2,534/69 in development and 503/523/21 in holdout. Pressure and timing-quality denominators are narrower because they also require eligible analytical evidence. Baseline joint timing had 25 development and 41 holdout ambiguous debit-band observations.

| Standard loss contrast | Joint moves development; holdout | Adjusted development, 95% interval | Adjusted holdout, 95% interval |
| --- | --- | --- | --- |
| Pressure minus normal | 25/836; 28/1,018 | −5.25 pp, suppressed (1,892/2,000 defined) | +5.59 pp [−3.32, +11.92] |
| Rapid minus intermediate | 388/436; 484/502 | −2.71 pp [−4.56, −1.02] | −4.85 pp [−6.81, −2.89] |
| Prolonged minus intermediate | 12/436; 19/502 | +22.62 pp [−7.55, +42.04] | +9.61 pp [−3.05, +23.69] |

The unadjusted loss differences were −3.46/+2.67 pp for pressure, −3.16/−5.33 for rapid and +14.63/+3.27 for prolonged. Adjusted preliminary-major differences in development/holdout were −20.77/+21.60 percentage points for pressure, −14.02/−22.00 for rapid and +48.50/+19.20 for prolonged. The rapid comparison has 24 and 32 common-support games on both sides, with 388/434 and 482/496 loss observations after dropping unsupported strata. The adjusted major intervals for rapid were [−21.94, −7.58] and [−31.15, −12.69] percentage points, drawing on 279/269 and 322/325 labelled common-support moves.

Phase-specific rapid-minus-intermediate loss was −0.22/−2.64 pp in Opening, −3.29/−5.59 in Middlegame and −1.98/−2.91 in Endgame (development/holdout). Only Middlegame met the loss contrast floor of 20 games and 100 units on both sides in both periods. The rapid result describes the mix of decisions in these samples. Easier moves, opening familiarity, choice complexity and selection into analysis can explain part of the association. Under pressure, only 3 and 4 games contribute the pressured side. No eligible opening move was under pressure in either period. The adjusted contrast reversed direction between periods. Prolonged moves came from five and eight games before common-support filtering. The MultiPV subset has 8/13 and 16/23 common-support loss moves for the rapid contrast in its partial-root tier, and only one pressured or prolonged move per corresponding nonempty tier. Consequently it cannot isolate choice complexity or account for the overall association.

In development, changing pressure from 30 s to 15/60 s changes joint pressure support from 25 moves to 8/44, and adjusted loss effects −4.95/−1.42 pp. Multiplying the increment by 2, 3 or 5 gives the same threshold at zero increment. Changing rapid from 2% to 1%/4% gives 226/596 rapid moves and adjusted loss differences −2.11/−3.14 pp. The adjusted major difference remains negative, −13.04/−15.34 percentage points. Changing prolonged from 20% to 15%/30% gives 27/2 moves and adjusted loss differences +6.13/+21.45 pp. These are threshold diagnostics with small prolonged samples. The original report had zero usable joint timing observations. All of these timing results are new observations under the archival debit gate.

## Recommendations for acceptance

| Proposed use after methodology acceptance | Support needed or remaining limit |
| --- | --- |
| Move-weighted expected loss with game-weighted sensitivity, denominators and game-bootstrap uncertainty. Top-10% concentration as a descriptive share with cutoff and count shown. | Development and holdout meet the overall floor. Concentration shifts with coverage and cutoff. Its interpretation is conditional on eligible moves. |
| Descriptive Opening and Middlegame loss, paired opening snapshots, standard preliminary-major rate and secondary ACPL with separate gates. | First-opening-error timing, endgame configuration charts and subgroup trends need stronger samples. Preliminary-major counts need label coverage visible. |
| Descriptive missed-opportunity rate at .65/.10 with the known-outcome denominator, unknown-outcome bounds and supporting moves. Source-only scores, compatible rating records and documented time-forfeit counts. | Preserve source-defined pool, termination semantics and small denominators. Do not rank players or infer missed-opportunity prevalence from verified cases. |
| Recorded clock debit and descriptive rapid versus intermediate comparison for eligible Chess.com Rapid 10+0, with common support and proper terminology. | Confine interpretation to the observed cohort, supported scope and phase. **TBD** live validation for archive quantization, corrections and extensions to increment or other providers. |
| Evidence-linked verified cases, recovery histories and opponent contributions. | Defer generalized defensive skill, conversion/recovery trends, complexity summaries and confidence claims from targeted verification. |
| Defer historical trend labels, adjusted pressure or prolonged conclusions, full-game phase time shares, and MultiPV-adjusted clock interpretations. | Prior window, rare bands, phase or material buckets and full clock sequences remain below coverage rules. Wider supported cohorts and prospective clock evidence remain **TBD**. |

No production analytics or UI were added. These recommendations are inputs to 09.5.1.3.
