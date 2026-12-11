# Analysis Calibration Report

## Status

Stage 09.3.1 measured Stockfish search behavior on a small convenience sample. Results are experimental. The numerical policy in the [analysis specification](ANALYSIS_SPECIFICATION.md) is **Proposed**. A rating-matched holdout and full-game timing validation are **TBD**.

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
