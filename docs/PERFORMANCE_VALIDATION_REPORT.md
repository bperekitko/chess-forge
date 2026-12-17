# Performance & Time Analytics — Empirical Validation

## Status

See [revalidation 09.5.1.2c](PERFORMANCE_REVALIDATION_REPORT.md) for updated compatible coverage and the archived 10+0 clock comparison.

Stage 09.5.1.1 is **Approved** at `06eb5ac085a4dddb3bf5633ed70efeab40e02ae6` after [Quality #89](https://github.com/bperekitko/chess-forge/actions/runs/49628720914). Stage 09.5.1.2 executed the [validation protocol](PERFORMANCE_SPECIFICATION.md#empirical-validation-protocol--09512) to the extent supported by existing evidence. This report records the candidate defaults at the time of validation. See [09.5.1.3](PERFORMANCE_SPECIFICATION.md#methodology-acceptance) for the approved methodology and remaining validation limits.

## Frozen design and reproduction

The [frozen protocol](../tools/diagnostics/performance_protocol.json) was written before calculating performance outcomes. The analytical frame was diagnostic-included canonical rated Chess.com 600-second Rapid games with a standard start. The split held whole calendar days together and reserved the last third of distinct game dates, rounded up. Development had 173 games and holdout had 33, beginning September 10, 2026. Historical comparisons use adjacent half-open windows [June 5, September 10) and [September 10, December 16), both 97 days. Results below retain the original split and base holdout definitions. Sensitivities use development only. Findings apply to one local player.

The input was a disposable SQLite backup made through a connection opened with `mode=ro`. The extractor uses `mode=ro`, `query_only` and a read transaction. No engine process was started. Snapshot SHA-256 `1d5f45d50521017d582b3b33bd213a2224773df48b6b4b5b84c2bdf02d963861`. Frozen manifest SHA-256 `a340c91e2b30d02c5d70dc7d268cbe19ab98ef0bec991e01c1055e57e7ad09b3`. Both files were retained locally under `/tmp/chess-forge-performance-9512/` for this execution. Manifest and results contain local evidence and should stay private.

```bash
umask 077
work=$(mktemp -d)
# Supply a disposable backup or a fixed existing snapshot.
.venv/bin/python -m tools.diagnostics.performance_validation freeze \
  "$SNAPSHOT" "$work/manifest.json"
.venv/bin/python -m tools.diagnostics.performance_validation evaluate \
  "$work/manifest.json" "$work/results.json"
.venv/bin/python -m pytest -q tests/test_performance_validation.py
```

The manifest records canonical and source IDs, game fingerprint, split, full compatible profile, completed run IDs, position and revision IDs, linked WDL evidence, exclusions and reuse origins. Position IDs and plies trace representative results and absences to the selected SQLite evidence. For an exact rerun use the frozen manifest. A later backup can legitimately change the cohort. The JSON result has full stratum counts, bootstrap intervals and coverage. Source-only facts use the game record.

Replay verifies legal moves, Before phase and terminal outcomes. Nonterminal observations require legal complete PV, exact native WDL, attained depth and matching search parameters. Standard pairs use the existing comparability rule. WDL thresholds use integer units of 1/2000. Concentration uses an integer loss histogram and recomputes the top-count share for each resample. Equal losses at the boundary have the same contribution. Same-root checks independently verify the reference and forced links. The main profile is Stockfish 19, 3 threads, 128 MiB, depth 18 with a 5-second cap, MultiPV 1 and standard new-game reset under standard-critical-v1 / native-wdl-v1 / experimental-v1. The 20-thread profile remains separate.

The bootstrap uses Python 3.12.3 `random.Random` with MT19937, seed 9512, 2,000 replicates and linear 2.5/97.5 percentiles. It samples canonical games, including games without evidence, as intact clusters. Historical differences resample the two windows independently. A sensitivity run groups sequential games when the next start is within 60 minutes of the previous end. Missing or inconsistent timestamps break blocks. Defined coverage under 95% suppresses the interval. Below support floors the report uses intervals as diagnostic descriptions of this sample.

## Coverage and historical comparability

| Funnel | Corpus | Main development | Main holdout | Adjacent prior |
| --- | ---: | ---: | ---: | ---: |
| Canonical games | 210 | 173 | 33 | 15 |
| Games with selected compatible run | 44 across profiles | 7 | 32 | 7 |
| Player decisions in source games | 7,327 | 6,055 | 1,150 | 601 |
| Player decisions in selected games | — | 249 | 1,111 | 249 |
| Eligible standard pairs | — | 248 | 1,105 | 248 |
| Eligible pairs with preliminary label | — | 167 | 716 | 167 |

The corpus had 210 source links, 210 dated games with results and two stored ratings, 44 completed runs and 67 incomplete runs. Of the 210 games, 206 were in the main frame, one rated Chess.com game used 900+10, two rated Lichess games used 600+0, and one PGN game had unknown setting, rating status and category. No OTB cohort was identified. The principal search profile had 43 completed runs across settings and controls, 39 in the main frame. The other profile had one. There is no compatible bridge. All 39 games in the main frame had exactly one compatible completed run. Latest and coverage-prioritized selection changed zero games and zero pairs. The disposable reanalysis fixture checks that the policies diverge when an older eligible run and a newer sparse run coexist.

Development coverage was 2/85 Black and 5/88 White. Holdout coverage was 16/17 Black and 16/16 White. In the equal-length prior window coverage was 7/15 versus 32/33 in holdout, with 10 White games out of 15 versus 16 out of 33. Mean opponent-minus-player rating gap shifted from −13.2 to −3.6 over all source games in those windows. The loss contrast, holdout minus prior, was +1.59 expectation percentage points (pp), with game bootstrap [−1.16, +3.92] pp and session bootstrap [−0.22, +4.58] pp (10 prior and 24 holdout blocks). The preliminary-major contrast was +9.77 pp with game interval [−0.53, +18.18] and session interval [+0.95, +19.74]. Prior support and coverage are insufficient and inference depends on the resampling unit. Historical direction remains undetermined.

The older [rated calibration archive](ANALYSIS_CALIBRATION_REPORT.md#rated-rapid-extension) provides a separate enriched cross-player check (12 development and 24 player-disjoint held-out positions from 36 games). Its positions were selected by proxy strata and lack compatible full-game series. Its deeper and MultiPV results inform boundary risk and provide no additional broad cohort games.

## Move quality and sensitivity

| Metric | Development | Frozen holdout |
| --- | ---: | ---: |
| Move-weighted loss | 4.47 pp | 6.06 pp |
| Game-weighted loss | 4.70 pp | 6.12 pp |
| Preliminary major | 21/167 (12.57%) | 160/716 (22.35%) |
| Top 10% loss share | 84.51% | 75.26% |
| ACPL | 44.43 / 244 pairs | 61.79 / 1,064 pairs |

The development top 1%, 5% and 10% comprised 3, 13 and 25 moves, capturing 25.36%, 64.15% and 84.51% of observed loss. Game-bootstrap intervals were [12.84%, 45.84%], [41.74%, 83.85%] and [68.01%, 94.29%]. Holdout top 10% interval was [69.08%, 81.03%]. Mean-loss intervals were [2.30, 7.36] pp in development and [4.98, 7.33] pp in holdout. The development session check gave [0.29, 6.30] pp (79 blocks, 1,972 defined replicates). Opening ranked lowest under both weightings. Development endgame ranked above middlegame with move weighting (5.17 vs 4.92 pp) and below with game weighting (2.86 vs 4.95 pp). The endgame had 31 pairs in two games. Holdout phase coverage was Opening 125 pairs / 32 games, Middlegame 764 / 32, Endgame 216 / 13.

| Most recent development games | Games with eligible pairs | Pairs | Loss | 95% game interval |
| ---: | ---: | ---: | ---: | --- |
| 25 | 7 | 248 | 4.47 pp | [2.31, 6.97] pp |
| 50 | 7 | 248 | 4.47 pp | [2.30, 7.29] pp |
| 100 | 7 | 248 | 4.47 pp | [2.34, 7.12] pp |
| 200 | Insufficient (173 available) | — | — | — |

The first three windows all reuse the same seven analyzed games. Equal estimates expose coverage saturation. They give no evidence that larger analyzed samples stabilize the metric. A 10-game floor would still reject the development result and would admit the holdout endgame at 100 units. A 30-game floor still admits holdout opening and middlegame at 100 units. Moving the unit floor to 200 excludes holdout opening at 125 pairs. Grouping endgames by separate player and opponent queen, rook, combined minor counts and pawn presence reduced development configurations from 7 exact to 4 grouped and holdout from 61 to 27. The maximum supported-by-data count per configuration rose from one game exact to four grouped in holdout. Zero strata met the proposed floor of 20 games and 100 pairs.

After moves 10 and 15, both snapshots were available in 7 development and 32 holdout games. The paired change was +10.26 pp development and +10.90 pp holdout. Holdout interval [−1.23, +23.44] pp. Development had 5 games ending before move 10 and 12 before move 15, plus 161 and 154 reached games without usable snapshots. First significant opening loss was observed in 1/7 and 2/32 classifiable games, with median full move 5 in both. The median intervals were suppressed (1,252 and 1,720 defined replicates).

## Missed opportunities and game outcomes

| Before threshold | Loss threshold | Development misses / known outcomes | Per eligible player pair | Game-weighted opportunity rate |
| ---: | ---: | ---: | ---: | ---: |
| .65 | .10 | 10/91 (10.99%) | 4.03% | 30.85% |
| .55 | .10 | 10/97 (10.31%) | 4.03% | 20.14% |
| .75 | .10 | 9/89 (10.11%) | 3.63% | 31.32% |
| .65 | .05 | 11/91 (12.09%) | 4.44% | 31.89% |
| .65 | .15 | 8/91 (8.79%) | 3.23% | 28.76% |

For the base definition, 4/6 development games with a known opportunity outcome contained at least one miss. This game incidence, the all-pairs flag rate and the opportunity-conditional rate answer different questions. Holdout: 78/442 (17.65%), with four known opportunities of unknown outcome, giving bounds [17.49%, 18.39%]. The game-weighted rate was 20.44% and game incidence was 20/23. Game-bootstrap intervals for the pooled opportunity rate were [1.26%, 41.94%] and [12.87%, 24.70%]. The bounds condition on observed opportunities, so unobserved games or Before positions can change the population rate.

Advantage conversion was 3/6 in development and 13/23 in holdout. Removing documented time/administrative endings gives 2/5 and 13/22. Defensive recovery was 3/5 and 11/19, with final nonloss in 2/5 and 6/19. Conversion and recovery had 166 development and one holdout games with unknown first-trigger status. Holdout bootstrap intervals were [36.35%, 76.21%] for conversion and [35%, 80%] for recovery. Known outcomes were complete among triggered games for these two metrics. In every observed recovery the threshold crossing followed an opponent move. One development crossing had missing earlier evidence and is earliest observed. The immediately preceding compatible observation shows a gain of at least 10 pp on 1/3 development and 11/11 holdout opponent crossings. These gains describe opponent contributions to observed recovery. Evidence of a successful defense requires a linked, corroborated player choice, with search-width and selection caveats. There were two such stored targeted positions in each period.

Source-only game points were 92.5/173 development and 14.5/33 holdout, with W/D/L 87/11/75 and 14/1/18. Identified time losses were 1/173 and 2/33. Raw Chess.com rating fields and PGN Elo headers matched both canonical ratings in all 206 main games. This confirms import consistency. The pre-game interpretation is a source-record convention that still requires ratification. Prior and holdout endpoint changes under this convention were +19 and −36. One holdout game fell below the −100 opponent-gap band and the other 32 lay within ±100. No higher band had observations. These rating observations remain pool-local, with no cross-provider or external rating validation.

## Targeted verification and deeper evidence

| Eligible standard stratum | Development selected / eligible | Development resolved | Holdout selected / eligible | Holdout resolved |
| --- | ---: | ---: | ---: | ---: |
| All | 79/248 | 27 | 398/1,105 | 164 |
| Preliminary major | 21/21 | 16 | 160/160 | 103 |
| Other preliminary label | 44/146 | 9 | 162/556 | 39 |
| No preliminary label | 14/81 | 2 | 76/389 | 22 |
| Opening | 5/31 | 2 | 16/125 | 8 |
| Middlegame | 60/186 | 19 | 316/764 | 120 |
| Endgame | 14/31 | 6 | 66/216 | 36 |
| Low position state | 14/34 | 0 | 34/78 | 5 |
| Interior | 49/127 | 20 | 228/618 | 93 |
| High position state | 16/87 | 7 | 136/409 | 66 |

Selection uses stored flags or final verification status. Of selected moves, 52/79 development and 234/398 holdout were unresolved. Eligible same-root links existed on 47 and 214 moves, including some unresolved cases. These counts describe stored evidence and can undercount attempted searches without surviving links. Combined phase × state × screening counts are available in the reproducible output.

Of paired moves with both labels, 0/25 and 7/142 crossed the major boundary, all seven downgrades in holdout. Other resolved moves lacked the preliminary label. Verified major rates were 18/27 and 112/164 in the targeted subset. Holdout preliminary majors were selected at 100%, versus 29.14% for other labelled moves. The verified rate cannot estimate prevalence. The verified opportunity calculation including corroborated mate abandonment gave 7/7 and 59/76 misses, compared with WDL-only 6/7 and 51/76. In 2 development and 30 holdout matched resolved depth-22/depth-24 pairs, no .65 opportunity or .10 loss boundary changed. The deeper subset provides weak evidence on boundary stability.

Eligible depth-22 MultiPV 3 was available on 15 development positions from four games and 51 holdout positions from 22 or more games. The partial-root stratum gave 5/15 and 14/50 positions with one near-best searched root. The sole full-root holdout position had multiple near-best roots. Keep search width and legal-root coverage visible. These subset results describe searched choices.

## Clock evidence and disposable fixtures

For the subsequent provider-specific audit of archived clock debits, see [Chess.com clock validation](CLOCK_VALIDATION_REPORT.md). The findings below describe the original validation gate.

The snapshot had 14,649 canonical move clocks and 14,639 PGN clock tags. All 7,327 player decisions had an unvalidated clock convention: 7,232 Chess.com, 58 non-Swiss Lichess and 37 PGN. The Lichess entries had provider arrays and control metadata, with no Swiss provenance. Raw clocks or successful parsing alone cannot establish when play started, credit at final move, corrections or lag. Joint clock/quality and clock/MultiPV support were zero for all threshold variants. Mean time, phase share, time-pressure effects, adjusted comparisons and empirical clock sensitivity are unavailable. OTB, staged controls, delay systems, and provider-specific clock semantics remain unvalidated.

| Disposable check | Independently calculated expectation and observed result |
| --- | --- |
| Native WDL 600/200/200, bounded or illegal PV and missing line | White .70 and Black .30. Three ineligible variants rejected. |
| Fool's mate and bare kings | Exact terminal White 0 and draw .50. Wrong terminal colour rejected. |
| Same-day split and reanalysis | Two games on the cutoff day stay together. The latest sparse run and older fully covered run win their respective policies. |
| Opening prefix and consecutive opportunities | First event on move 1 when prefix is complete. A gap leaves first-event status unknown. Three qualifying choices give 1 miss, 2 known outcomes, 1 unknown and bounds [1/3, 2/3]. |
| Gap, censoring and opponent recovery | Recovery on opponent ply 4 is earliest observed after a gap. Stopping at ply 3 yields unknown and ending at covered ply 2 yields no event. Aborted source result is excluded. |
| Concentration and endgame buckets | Losses {100, 50, eighteen zeros} give shares 2/3, 2/3, 1. Zero total gives unavailable. Bishop and knight configurations remain distinct exact tuples and share the grouped bucket. |
| Timing and stage credits | First decision 60 s + 2 s − 58 s gives 4 s. At a stage boundary, 5 s + 30 s − 33 s gives 2 s. The next decision uses 33 s with no repeated credit and takes 1 s. Negative debit inside tolerance clips to [0,5] ms; beyond tolerance it is rejected. |
| Threshold sensitivity and common support | At 4 s remaining in 60+0 and 100 ms thinking, raising pressure 5% to 10% and rapid 2% to 4% changes normal/intermediate to pressure/rapid. At 7 s in 60+2 and 1.6 s thinking, raising the increment multiple from 3 to 5 and lowering the prolonged cutoff from 20% to 15% changes normal/intermediate to pressure/prolonged. A rounding interval spanning a threshold is ambiguous. With one unsupported endgame stratum, a hand-calculated +15 pp unadjusted contrast becomes +5 pp on the shared opening stratum. |
| Verification revisions and resampling | One verified pair, one unresolved pair and one pending choice yield a single verified count. A corroborated mate abandonment crosses the miss rule even at 199/2000 loss. Zero-loss bootstrap reports observed degeneracy while concentration remains unavailable. |

The focused run also exercised existing disposable data-store and import fixtures covering custom Black starts, stale evidence, unresolved revisions, same-root compatibility, and PGN duplicate/merged links. The live population had no duplicate source links or diagnostic exclusions to exercise those gates empirically. Phase transition and checkpoint counts use legal replay and the stored standard position IDs. No manual annotation of chess skill or calibrated human WDL was available.

## Recommended definitions and open decisions

- **Proposed** — Use the latest compatible completed run at dashboard scope and expose coverage separately. Retain the coverage-prioritized policy as a validation comparison when eligible reanalysis history becomes available. Use a series break at unbridged profile changes.
- **Proposed** — Use move-weighted expected loss with game-weighted sensitivity and retain 10% as the concentration candidate. Show the top count and denominator. Keep actual game coverage visible alongside window size and suppress trend interpretation below the candidate floors.
- **Proposed** — Use known-outcome opportunities as the missed-opportunity denominator and display missing outcomes and bounds. Keep .65/.10 as the candidate pending a more informative development set. Label conversion, defensive recovery, final nonloss and verified choice evidence independently.
- **Proposed** — Preserve exact endgame tuples for drill-down. Use grouped material only for descriptive summaries until grouped strata have support. Keep the MultiPV proxy conditional on the searched roots and report the selection funnel.
- **TBD** — Approve the cohort and support/coverage rules, cutoff and thresholds, evidence and terminology for defensive choices, provider and rating conventions, time bands and session handling. The development set cannot ratify these parameters.
- **TBD** — Decide whether to authorize more compatible stored coverage or a separately bounded engine run, broader dated/player cohorts, comparable reanalyses and a documented clock validation set. Timing inference, cross-profile bridges and material-specific trends remain open. No downstream stage began.
