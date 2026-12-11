# Analysis Calibration Report

## Status

Stage 09.3.1 measured Stockfish search behavior on a small convenience sample. Results are experimental. The numerical policy in the [analysis specification](ANALYSIS_SPECIFICATION.md) is **Proposed**. A rating-matched holdout and full-game timing validation are **TBD**.

The Stage 09.3.1 calibration was accepted after review of `68347acffd713e7e20b4e94c569b9105dfbb19d0` and successful [CI Quality #60](https://github.com/bperekitko/chess-forge/actions/runs/48827032205). The acceptance establishes an experimental baseline. The measured limitations and open validation work still apply.

## Corpus and reproduction

Source is the [Chess.com August 2020 public monthly archive](https://api.chess.com/pub/player/gothamchess/games/2020/08). Select four games to span the closest available rating pairing, a short mating attack, a different opening/medium-length mate and a long ending. All are completed standard Rapid games, sampled from both sides of the board. The archive had 23 unrated Rapid games and no rated Rapid games. Attempts to retrieve two additional player-month archives returned HTTP 403, so the rated cohort was unavailable for this run.

| Game ID | White / Black rating | ECO | Plies | Ending |
| --- | ---: | --- | ---: | --- |
| [5246840499](https://www.chess.com/game/live/5246840499) | 1861 / 2167 | A85 | 110 | Non-checkmate |
| [5343626617](https://www.chess.com/game/live/5343626617) | 2167 / 1108 | B12 | 23 | Checkmate |
| [5343444371](https://www.chess.com/game/live/5343444371) | 2167 / 1418 | B11 | 51 | Checkmate |
| [5343780083](https://www.chess.com/game/live/5343780083) | 1172 / 2167 | E46 | 192 | Checkmate |

The convenience sample shares one player and overrepresents decisive and mating outcomes. It spans early development, tactical middlegames and late defensive/conversion play. The sample is clustered by game, and neither positions nor adjacent moves are independent. Treat all rates as descriptive.

Download the linked archive into a disposable directory. From the repository root, using the existing pinned project Python environment, run:

```bash
timeout --kill-after=5s 570s .venv/bin/python -m tools.diagnostics.calibrate \
  /tmp/cf-calibration/chesscom.json \
  /absolute/path/to/stockfish /tmp/cf-calibration/evidence.jsonl --seconds 540
.venv/bin/python -m tools.diagnostics.calibration_summary /tmp/cf-calibration/evidence.jsonl
```

Use a new output file for every run. Run on a host with accessible CPU sensors and an outer process timeout if the environment can block sensor I/O. Inputs and runtime output are isolated from the application and its production records. The tracked compact JSONL retains search evidence, PVs and a manifest. PGNs and the source archive remain outside the repository. Archive SHA-256 is `a18dc550dc8942bbcf828c49bc09c517fdb9f870cb1b75eeede09adb490f0173`.

## Protocol

Stockfish 19 Linux x86-64 Universal, SHA-256 `0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19`, with default embedded NNUE, no configured Syzygy path, native WDL enabled and Balanced validated at 10 Threads / 256 MiB Hash on an Intel i9-13900H host. Use one UCI process and `ucinewgame` before each search to reset search state. Every board includes the legal mainline prefix. Search White scores and normalize only for paired comparisons.

At six predefined plies per game (6, one-third, one-half, two-thirds, four before the end and two before the end), select the move and its adjacent root. Request depths 14–24 at MultiPV 1 and shuffle depth order within each board with fixed seed 931. The third and last selected plies per game get an independent depth-18 repeat, depth-18 MultiPV 3 and 5, depth-18 root-constrained played move and a depth-26 reference on both adjacent boards. Verification positions were predefined by index, so the subset also contains non-critical positions useful for comparing missed flags. This ordering front-loads reference checks so interrupted runs can still retain deep evidence. It leaves timing susceptible to thermal drift between the early reference checks and the main sweep.

The engine receives depth and move-time limits (5 seconds standard, 10 seconds reference). The outer per-search guard is 15 seconds and the full search window is 540 seconds. The existing hardware-specific thermal policy samples during searches and between searches, aborting at the application stop threshold. The evidence includes host CPU usage over each search, cumulative engine RSS high water mark and observed peak temperature. Report mate separately and exclude unusable or depth-shortfall pairs from reference agreement. Exact mate discovered early can still be valid evidence, but remains outside the attained-depth comparison here.

## Measurements

Measurement date was 2026-12-11. The native run replaced a sandbox attempt that blocked while reading hardware sensors and produced no position results. The legacy diagnostic CLI also exposed a native WDL serialization error with the installed python-chess version. The calibration and standalone CLI now share the corrected serializer.

The run completed **330 searches in 239 seconds** (238.68 seconds summed search wall time). Median observed host CPU utilization was 49.31%; engine RSS high water mark was 812.84 MiB. The observed temperature peaked at 91 °C and the 98 °C application stop threshold was not reached (Intel coretemp, 100 °C hardware critical trip). The 24 sampled moves included 13 White and 11 Black moves and, by the proposed depth-18 WDL bands, 12 positions in contention, 10 losing, and 2 winning for the mover. There were 47 distinct adjacent roots and 79 searches with a mate score in the first line. All recorded PV moves were replayed for legality and all WDL triplets summed to 1000 against the reconstructed corpus.

Raw data is retained in [stage-09.3.1.jsonl](../tools/diagnostics/evidence/stage-09.3.1.jsonl). Each search record includes root FEN, corpus game and ply, wall time, attained depth, CP or mate, native WDL, PV, nodes and NPS. The first PV move is the engine's first choice for that search configuration.

| Depth | Target reached / searched | Median s | Mean s | Median nodes | Median NPS |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 14 | 47/47 | 0.055 | 0.131 | 347,357 | 9,022,000 |
| 16 | 47/47 | 0.125 | 0.164 | 976,412 | 8,603,093 |
| 18 | 46/47 | 0.237 | 0.374 | 2,130,555 | 8,515,819 |
| 20 | 47/47 | 0.391 | 0.475 | 3,447,506 | 8,448,817 |
| 22 | 46/47 | 0.750 | 0.920 | 6,250,489 | 8,349,447 |
| 24 | 45/47 | 1.464 | 1.578 | 12,287,862 | 8,329,997 |

The time table includes bounded depth shortfalls, as those searches still consumed time. Agreement uses only pairs at target depth with usable WDL. The significant flag is loss ≥10 percentage points. The combined critical signal includes significant loss, lost advantage and mate changes as defined in the summarizer. FP/FN denote candidate flags in disagreement with the depth-26 reference, not errors established by ground truth.

| Depth | Best move agreement | Median absolute loss difference | Band agreement | Significant TP / FP / FN | Combined agreement |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 14 | 7/8 | 0.00 pp | 8/8 | 1 / 0 / 0 | 8/8 |
| 16 | 7/8 | 0.00 pp | 8/8 | 1 / 0 / 0 | 8/8 |
| 18 | 8/8 | 0.02 pp | 8/8 | 1 / 0 / 0 | 8/8 |
| 20 | 7/8 | 0.00 pp | 8/8 | 1 / 0 / 0 | 8/8 |
| 22 | 7/8 | 0.00 pp | 8/8 | 1 / 0 / 0 | 8/8 |
| 24 | 5/6 | 0.00 pp | 5/6 | 0 / 0 / 0 | 6/6 |

The combined flag had zero observed false positives and zero missed flags in these comparisons. Depth 24's eligible subset excluded the single significant depth-26 example, so its zero true positives do not indicate that it missed the example. There are too few positives to estimate recall or precision. The corpus does not validate missed defensive opportunities, forcing motifs, or instability flags as independent categories.

Against depth 24 on the broader set of 21 eligible pairs, depth 18 agreed on best move 17/21 and on the loss band 17/21. Depth 14 agreed on best move 13/21 and band 20/21; depth 22 agreed 18/21 and 15/21, respectively. All compared depths agreed on both significant positives and the combined critical flags in this set. Greater depth did not monotonically improve agreement. A higher depth is a cross-check, and disagreements near a boundary warrant retention of both observations.

## MultiPV, repeatability and same-root evidence

| Depth-18 search | Median s | All requested lines reached depth / roots |
| --- | ---: | ---: |
| MultiPV 1 independent repeat | 0.233 | 8/8 |
| MultiPV 3 | 0.653 | 5/8 |
| MultiPV 5 | 1.555 | 4/8 |

New-game repeats at the same depth and resources agreed on best move in 7/8 roots. Largest absolute expectation shift was 1.00 percentage point and median was 0.00. The changed best move occurred in a saturated losing endgame even though its WDL estimate stayed unchanged. This demonstrates search variability at fixed depth independently of the depth comparison. The experiment lacks full repeats at each depth and cannot decompose all variance into depth and random search effects.

The adjacent and root-constrained depth-18 comparisons agreed on all eight WDL loss bands. The largest observed difference was 0.80 percentage points. In game 5343444371 at ply 25, Black played `f8e7` instead of the searched `d7f6`. White-centric depth-18 scores were +56 CP before, +179 CP after, and +205 CP for the forced move. Mover loss was 43.55 pp adjacent versus 44.35 pp same-root. Depth 26 still found `d7f6` and a 47.80 pp adjacent loss. MultiPV 3 did not include the played move; MultiPV 5 did. In game 5343780083 at ply 190, White was in a forced mate sequence for Black (White score mate −1, PV begins `a8b8 a5c6`). The mate stayed separate from CP. Seven of the eight root-constrained comparisons had adjacent loss ≤0.05 pp, so the small observed differences do not establish equivalence near policy boundaries.

## Game and batch costs

For an illustrative 80-ply game with 81 searches and adjacent result reuse, depth 18 scales to 19–30 seconds at the observed median and mean per root, respectively. Depth 24 scales to approximately 119–128 seconds. These are two summary-based workload scenarios, not a confidence interval. They omit queue, parsing, storage, cool-down, deeper verification and application overhead. Real games, position mix, competing load and host limits can change either estimate.

| 80-ply games | Depth 18 median-based | Depth 18 mean-based |
| ---: | ---: | ---: |
| 10 | 3.2 min | 5.1 min |
| 100 | 32.1 min | 50.5 min |
| 1000 | 5.34 h | 8.42 h |

A selected candidate adds searches. For scale, eight MultiPV 3 searches at the observed median would add about 5.2 seconds, excluding unrestricted deep and forced-move searches. Budget using measured complete-game tails once that experiment is available; these numbers are not a queue ETA.

## Proposed decisions and unresolved validation

Use depth 18 / MultiPV 1 as an initial screening candidate. In this experiment it was about six times faster than depth 24 at the median and had good agreement with the deeper searches, with limited evidence on significant errors. Use the paired adjacent result to screen and verify severity, near-threshold or unstable moves with a same-root search and a bounded deeper recheck. Prefer MultiPV 3 on selected ambiguity, and escalate to 5 only when alternatives matter and time permits. Keep signed mate, native WDL, and provenance. Let deeper verification revise or withdraw the provisional result.

Before promoting the numerical policy to **Approved**, run a larger and more diverse rated Rapid holdout, deliberately sample moves around every band boundary and near mate transitions, and use blinded human review of disputed critical positions. Repeat each depth at a subset of matched roots, include competitive defensive moves and compare full-game timings on several hosts. Clock policy requires provider-specific validation. Evidence for an independently calibrated human WDL model is outside this stage.

## Local quality checks

264 pytest tests (including native Stockfish), 3 standalone diagnostics tests, 28 Vitest tests and 16 Playwright tests passed. Dependency checks, Ruff lint and formatting, mypy, ESLint, Prettier, TypeScript and the production frontend build passed.

## Rated Rapid extension

This second experiment extends Stage 09.3.1. The original four-game run remains a historical pilot and its legacy summary is not the eligibility contract for the rated experiment.

### Corpus and reproducibility

Chess.com player-month archive requests returned HTTP 403. The fallback is the [Lichess open game database](https://database.lichess.org/), standard rated archives for January 2024, July 2024 and January 2025, using byte range 0–2,999,999 of each compressed PGN. A range prefix decodes to complete games followed by a truncated tail. The selection requires a valid parsed game, explicit `Rated Rapid game`, a completed result, 28–150 plies, and both observed Lichess ratings in 1800–2200. These are Lichess ratings and are not converted to Chess.com ratings.

| Lichess archive | Range SHA-256 |
| --- | --- |
| 2024-01 | `73b847a4a90925337ddc30c822da47abcaec1b24705d23718fee5050be3619aa` |
| 2024-07 | `24d5282aa39fe0f0be089d0a3ca342765daf69441a54809132e6f1ecd39dd334` |
| 2025-01 | `1397996d88fc64bf65b48d27371a5a4f0aa167f05b68c0f1addeabc271110c93` |

Select 12 games per monthly prefix, one per mover color in each of six strata. The sample uses the source's existing CP annotations to identify balanced, three near-threshold proxy strata, significant-loss and defensive contexts. The thresholds are applied to native WDL only in the experimental comparison. Source annotations can be wrong, missing or rounded. This intentionally enriches the sample and cannot measure natural prevalence. No player appears twice. January 2024 supplies 12 development positions. July 2024 and January 2025 supply 24 game- and player-disjoint holdout positions. Neither the split nor thresholds were changed after observing holdout outcomes. The 36 games span 31–138 plies, 31 ECO codes and ratings 1802–2198, with a median within-game rating gap of 38.5. Results include 15 White wins, 20 Black wins and one draw. Twenty-three games are 10+0 and nine are 10+5. The remaining four use other provider-labeled Rapid controls. The sample is still a small, non-random slice of rated play.

The [corpus manifest](../tools/diagnostics/evidence/rated-corpus.json) retains rating, source, full legal UCI prefix, selected ply and the sampling proxy for each game. To reproduce it, download the range above for each archive, decompress to the corresponding `YYYY-MM.pgn` file (the truncated zstd tail is expected), and run:

```bash
.venv/bin/python -m tools.diagnostics.calibration_corpus /tmp/rated-corpus.json \
  /tmp/2024-01.pgn /tmp/2024-07.pgn /tmp/2025-01.pgn
timeout -k 5s 1530s .venv/bin/python -m tools.diagnostics.calibrate_holdout \
  /tmp/rated-corpus.json /absolute/path/to/stockfish /tmp/rated-run.jsonl
.venv/bin/python -m tools.diagnostics.holdout_summary \
  /tmp/rated-corpus.json /tmp/rated-run.jsonl
```

All files used for runtime are disposable. No application data are involved. The measured configuration was Stockfish 19 with the executable SHA-256 and Balanced effective settings above. Each search begins with a new-game reset and retains mainline history. For each of 36 sampled moves run two independent passes at each depth 14, 16, 18, 20, 22 and 24, with both adjacent roots. Deterministically shuffle the depth/repetition order per game. Request depth 26 once at each root as the bounded comparison and repeat the played move at the depth-18 root under a forced-move constraint. Request MultiPV 3 and 5 for the defensive and significant strata at depth 18. Depth 26 measures agreement with a finite reference and is subject to the same eligibility gate.

Each engine request has a 2-second engine limit below depth 24, 3 seconds at depths 24 and 26, and an 8-second outer guard. The complete run is bounded at 1,500 seconds, with a separate process-group timeout. Record completed rows incrementally. Sample thermals during search and cool down on warnings at 20-search checkpoints. Abort at the hardware-specific application stop temperature or loss of readable coverage.

Three full-game timing probes use the upper middle game by length from each monthly cohort. Screen every root at depth 18 with adjacent reuse, including exact terminal handling, then spend up to six candidate slots on paired depth-22 unrestricted/forced searches. The trigger in this timing probe is adjacent loss ≥8 pp. Measure wall time including setup of each game, search resets, monitoring, candidate selection and verification. This bounded timing workload is a prototype of significant-loss review, not the complete proposed candidate taxonomy.

### Complete-game timing with verification

| Game | Plies | Standard wall s | Total wall s | Screened candidates | Verification attempted / eligible |
| --- | ---: | ---: | ---: | ---: | ---: |
| [9E8ejFps](https://lichess.org/9E8ejFps) | 72 | 24.82 | 36.37 | 9 | 6 / 5 |
| [PyrstHVP](https://lichess.org/PyrstHVP) | 85 | 36.66 | 55.20 | 23 | 6 / 3 |
| [yqGGPxoj](https://lichess.org/yqGGPxoj) | 68 | 32.09 | 52.28 | 7 | 6 / 3 |

The probes produced eight provisional lost-advantage candidates. Verification changed one of 11 eligible classification bands and neither added nor removed a significant flag among those eligible checks. Seven of the 18 attempted checks were unresolved under the exactness and depth gate. The time includes those attempts. PyrstHVP ends at an exact White checkmate outcome on the board, represented by winner and zero mate plies with no UCI search at that root. Across 219 eligible adjacent move pairs in these timing probes, 26, 7, 2 and 4 pairs respectively fell within 1 pp of the 2%, 5%, 10% and 20% boundaries. These pairs were not used as independent holdout trials.

At the observed median of 52.28 seconds per game, 10, 100 and 1000 comparable games would cost about 8.7 minutes, 87 minutes and 14.5 hours of sequential work. Scaling the observed range gives 6.1–9.2 minutes, 61–92 minutes and 10.1–15.3 hours, respectively. These scenarios omit production queue and storage overhead and do not estimate distribution tails or the cost of a larger verification budget.

### Matched searches and repeatability

The main run on 2026-12-11 completed 1,259 engine searches and one board-proven terminal row in 18 min 34 s. It retained 76 bounded scored lines with direction. Median sampled host CPU was 51.17%, peak engine RSS was 812.46 MiB, and temperature reached 96 °C without hitting the 98 °C stop. The runner preserved all completed observations in the [main JSONL archive](../tools/diagnostics/evidence/rated-searches.jsonl.gz). The summarizer reconstructs boards and independently checks turn, FEN, terminal outcomes, PV legality and eligibility from the saved evidence.

| Depth | Eligible roots across both runs / 144 | Median s per root | Eligible first-pass holdout pairs / 24 | Same-depth band agreement | Same-depth best move agreement | Median absolute loss shift, pp |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 14 | 144/144 | 0.070 | 24/24 | 21/24 | 16/24 | 0.57 |
| 16 | 143/144 | 0.154 | 24/24 | 20/24 | 22/24 | 0.38 |
| 18 | 139/144 | 0.336 | 22/24 | 20/21 | 18/21 | 0.60 |
| 20 | 131/144 | 0.616 | 19/24 | 14/16 | 12/16 | 0.47 |
| 22 | 106/144 | 1.381 | 14/24 | 8/10 | 6/10 | 0.40 |
| 24 | 104/144 | 2.110 | 14/24 | 11/12 | 11/12 | 0.43 |

Each repeat denominator requires both adjacent positions eligible in both repetitions. Even at fixed depth the band and best move could change. Depth 18's first pass identified eight significant losses, two missed opportunities and one lost-advantage flag on the holdout (flags can overlap). Seven holdout pairs stayed within 5 pp of 50% expectation on both roots. Five losses lay within 1 pp of the 2% boundary and one lay within 1 pp of 10%. No loss lay within 1 pp of 5% or 20%; those two boundaries remain particularly under-sampled.

Depth 18 and depth 22 agreed on 10/14 bands and 13/14 combined critical flags where both were eligible. Depth 18 flagged one position not flagged at depth 22 and missed none in that eligible comparison. Use the difference as a verification signal, not proof either depth was correct.

In the 22 eligible holdout same-root comparisons at depth 18, the adjacent and forced-move results agreed on 19 loss bands. The median absolute difference was 0.20 pp and the largest was 7.15 pp. A forced root can change the label even under the same depth and resources.

Across both cohorts, MultiPV 3 produced all requested eligible lines in 10/12 sampled roots. MultiPV 5 did so in 6/12. The probe found seven and five roots respectively with at least two alternatives within 3 pp. Among roots with an eligible forced counterpart it found three defensive candidates out of ten for MultiPV 3 and one out of six for MultiPV 5. The differing denominators and depths attained prevent treating those counts as a direct quality ranking. Defensive and competitive flags were probed at depth 18 only and have no corresponding deeper MultiPV validation in this run.

### Deeper reference

The 3-second depth-26 cap yielded only seven eligible reference pairs on the holdout, all without a combined critical flag. A higher agreement rate on this censored subset would not establish recall on harder positions. A separate thermally guarded pass tests all 24 holdout moves at depth 26 with an 8-second engine limit and a 12-second outer per-root guard, preserving the original 3-second output. Invoke it with the same corpus and executable:

```bash
timeout -k 5s 435s .venv/bin/python -m tools.diagnostics.calibrate_holdout \
  /tmp/rated-corpus.json /absolute/path/to/stockfish /tmp/deeper-run.jsonl \
  --reference-only --seconds 420
.venv/bin/python -m tools.diagnostics.holdout_summary \
  /tmp/rated-corpus.json /tmp/rated-run.jsonl /tmp/deeper-run.jsonl
```

The [longer reference archive](../tools/diagnostics/evidence/rated-deeper-reference.jsonl.gz) contains all 48 requested searches, completed in 194 seconds at a 95 °C peak. Sixteen of 24 pairs had both roots eligible. On those 16 the reference contained five significant flags, one lost-advantage flag and one missed-opportunity flag (overlapping).

| Depth | Band agreement | Best move agreement | Median absolute loss difference, pp | Combined critical agreement | Critical FP / FN |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 14 | 11/16 | 12/16 | 1.75 | 15/16 | 0 / 1 |
| 16 | 14/16 | 12/16 | 0.70 | 16/16 | 0 / 0 |
| 18 | 13/16 | 11/16 | 0.97 | 16/16 | 0 / 0 |
| 20 | 13/15 | 13/15 | 0.80 | 15/15 | 0 / 0 |
| 22 | 11/12 | 8/12 | 0.42 | 11/12 | 0 / 1 |
| 24 | 12/13 | 12/13 | 0.35 | 13/13 | 0 / 0 |

Comparisons use the intersection of exact eligible pairs at the tested depth and the longer reference. FP/FN describe disagreement with that reference and are not validated mistakes. Depth 18's 16/16 combined agreement includes only five reference positives, excludes eight holdout moves without comparable reference evidence, and coexists with disagreement against depth 22. It does not establish a general error rate. Development outcomes and category counts can be reproduced with the summarizer; no threshold was fitted to the holdout.

### Recommendation after the extension

Retain depth 18 / MultiPV 1 as a **Proposed** screening candidate. Depth 16 was cheaper and competitive on this sample, so the extension does not establish depth 18 as the uniquely best choice. Keep the 2/5/10/20 pp bands provisional. Verify near-boundary and high-impact moves at the same root, and preserve uncertainty when depth or exactness is insufficient. Prefer MultiPV 3 before escalating to 5; the additional lines carried a substantial attainment cost under the same time limit. Do not equate best-move agreement with classification agreement.

Before approving production parameters, the remaining uncertainties are threshold coverage in an independently wider holdout, deeper defensive-alternative verification, human review of disputed flags, and hardware-dependent timing tails. The reference repeat was bounded and partly censored even at 8 seconds. These results do not authorize a production pipeline or Stage 09.3.2.

The full local suite passed with 264 pytest tests including native Stockfish, 6 standalone diagnostic tests, 28 Vitest and 16 Playwright. Dependency, lint, formatting, type and production build checks passed.
