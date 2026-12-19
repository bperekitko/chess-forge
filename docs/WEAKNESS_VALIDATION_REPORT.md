# Weakness Detection empirical validation — 09.6.2

**Approved** — The user accepted [09.6.1](WEAKNESS_SPECIFICATION.md) and authorized this empirical validation on stored evidence. The operational rules below were approved for the limited 09.6.3b scope. The user accepted and closed 09.6.2 after [Quality #107](https://github.com/bperekitko/chess-forge/actions/runs/50259609114) passed on `37a70d2`. The separately authorized [09.6.2b PoC](LICHESS_CLASSIFIER_POC.md) evaluates stored-line tactical tagging. The [observation replay](#0963b-comparison) records implementation results.

## Frozen evidence and reproduction

A read-only SQLite backup was taken on 2026-12-18 and analyzed in a private working directory at `/tmp/chess-forge-0962.rrTxYF/`. Existing Performance and archive-clock tools provided the canonical frame, eligible stored searches and raw clock joins. The experiment ran entirely offline with Python 3.12 and pinned `chess==2.0.0`. It opened the snapshot with `mode=ro`, `query_only` and a read transaction. No Stockfish searches or user data changes were made.

The Performance frame is diagnostic-included rated Chess.com Rapid 10+0 with standard variant and start. Whole dates stay together. The final third of distinct game dates, rounded up, begins on 2026-10-13. Development covers 176 games from March 23 through October 12 and holdout contains 36 later games. Membership and chosen run IDs were frozen before outcome evaluation. The base protocol was fixed before development evaluation and the evaluator was hashed before running holdout. Only development was used for the sensitivity grid. The earlier [Performance validation](PERFORMANCE_VALIDATION_REPORT.md), [clock revalidation](PERFORMANCE_REVALIDATION_REPORT.md) and [refresh](PERFORMANCE_REFRESH_REPORT.md) had overlapping source games. This is a game-level chronological holdout for this experiment, with prior aggregate exposure and one player throughout. Player-level replication is unavailable.

| Input or output | SHA-256 |
| --- | --- |
| `snapshot.sqlite3` | `df5aa65e2713576370bfd4d08a3ac54d281b0352809fbeab587de30e293863cb` |
| `performance.json` | `071d2fb23ca8962621ecd9f110ed266b15c73a636cf3a2194e66c8290895f697` |
| `clocks.json` | `c842949565ab2c3b624e2ecb6de46d48b19ce74e3f6f6d0b2a35fa856a530b31` |
| `development.json` | `ac9fb21f55e849e46fbd8939c53a8cb951e26b2217e290bc9f2c2be725ee7563` |
| `holdout.json` | `25de7df1ddad5c74faa5f0babfb057dea6c3f4815d10598ffddf6436b738175f` |
| [Protocol](../tools/diagnostics/weakness_protocol.json) | `ce629e3d98a74dcacd622c9cb8550dc5aaf4b9f551ce268d4c529b4ba55c9e8c` |
| [Evaluator at validation revision](https://github.com/bperekitko/chess-forge/blob/37a70d2/tools/diagnostics/weakness_validation.py) | `56d897c653963f77c4214574e2854c76a28c768ae484aa769e16a13df6f48901` |
| `development-results.json` | `780246ff228518554e9654c31d4c5fca23bd796dffc3255fb50377ded1a9d9d7` |
| `holdout-results.json` | `90910e4dc81d6d25b029f1aa013787b04cc3db718e9e7a9ce50d2389b691db45` |

For exact reproduction use the frozen files and the commands below from the repository root. The full manifests and result files contain local evidence and are kept private. The result rows retain game/run IDs, plies, Before/After position IDs and WDL, with alternative-position IDs and clock evidence traceable in the frozen inputs. The evaluator checks the snapshot hash, disjoint split membership and selected run IDs. For a new snapshot, follow the [Performance freeze commands](PERFORMANCE_REVALIDATION_REPORT.md#reproduction), then regenerate both private memberships using the code below before evaluating either split. A later snapshot can change memberships and selected runs.

```bash
umask 077
work=/tmp/chess-forge-0962.rrTxYF
.venv/bin/python - "$work" <<'PY'
import json
import sys
from pathlib import Path
from tools.diagnostics.performance_metrics import select_run

work = Path(sys.argv[1])
m = json.loads((work / "performance.json").read_text())
games = {g["id"]: g for g in m["games"]}
for split in ("development", "holdout"):
    membership = {}
    for gid in m[split]:
        run = select_run(games[gid]["profiles"].get(m["profiles"][0], ()))
        membership[gid] = run["id"] if run else None
    with (work / f"{split}.json").open("x") as target:
        target.write(json.dumps(membership, sort_keys=True) + "\n")
PY
```

The membership-generation block is for a new snapshot. For the existing files, run the evaluator directly.

```bash
umask 077
work=/tmp/chess-forge-0962.rrTxYF
out=$(mktemp -d)
for split in development holdout; do
  flags=()
  if [ "$split" = development ]; then flags+=(--development); fi
  .venv/bin/python -m tools.diagnostics.weakness_validation \
    "$work/snapshot.sqlite3" "$work/performance.json" "$work/clocks.json" \
    "$work/$split.json" "$out/$split-results.json" "${flags[@]}"
done
sha256sum "$out"/*-results.json
```

## Corpus, exclusions and evidence

| Funnel | Corpus | Development | Holdout |
| --- | ---: | ---: | ---: |
| Imported source records / canonical games / diagnostic included | 216 / 216 / 216 | 176 / 176 / 176 | 36 / 36 / 36 |
| White / Black | 109 / 107 | 89 / 87 | 18 / 18 |
| Compatible selected games | — | 176 | 33 |
| Source player decisions / eligible standard pairs | — | 6,193 / 6,193 | 1,279 / 1,136 |
| Opening / Middlegame / Endgame eligible pairs | — | 738 / 3,860 / 1,595 | 131 / 791 / 214 |
| Preliminary labels / eligible verified decisions | — | 4,120 / 886 | 744 / 171 |
| Archive-valid debits / joined to compatible pairs | — | 5,741 / 5,741 | 1,210 / 1,073 |

The four excluded games were one Chess.com 15+10, two Lichess 10+0 and one PGN with unknown setting. There were 226 completed runs and no incomplete runs, across 214 analyzed games. The principal profile is Stockfish 19, three threads, 128 MiB, depth 18 capped at five seconds, MultiPV 1 and the Performance policy and identity versions. Three holdout games all played Black lack compatible evidence: two have no completed run and one has only the 20-thread profile. Their 143 decisions remain outside the move-quality denominators. The selected runs have complete compatible standard pairs in this snapshot. Source-only facts and legal replay remain available independently. The [Performance stack](PERFORMANCE_SPECIFICATION.md#population-and-evidence) supplies current-game fingerprints, compatible completed-run selection, legal line checks and explicit missing evidence.

Same-root verification selected 2,234/6,193 and 405/1,136 decisions and resolved 886 and 171. The preliminary major screen coincided with the 10 pp loss screen on all 4,120 and 744 label-eligible moves. In the verified subset, 34/806 and 6/154 comparable labels downgraded across the major boundary, with one and zero upgrades. The deeper checks produced zero .65 Before or .10 loss boundary changes in 161 and 23 eligible comparisons. These selected positions describe corroboration and boundary changes within the available searches. Corpus error rates use standard loss. Raw trigger gaps and known outcomes are reported separately.

## Category-level results

Each count below is **successes / errors / unknown known-trigger outcomes**, followed by distinct games with an assessed outcome and distinct games with errors. Move severity and cost are expected-score percentage points (pp) per error and per opportunity, respectively. Game metrics use unit failure severity and cost as failures per opportunity game. A move-screen success means the loss stayed below the cutoff. It can include a poorer decision or an opponent contribution. Counts for selected analysis tiers and generic phase screens describe those selections. They are coverage checks for the corresponding hypotheses.

| Category or opportunity | Development S/E/U; games/error games | Holdout S/E/U; games/error games | Mean severity / cost, development → holdout |
| --- | --- | --- | --- |
| Tactical awareness, mate in one available | 19/11/0; 22/6 | 2/0/0; 2/0 | 0.00/0.00 → unavailable/0.00 pp |
| Tactical awareness, avoidable mate in one allowed | 263/6/0; 99/6 | 59/2/0; 20/2 | 8.36/0.19 → 50.00/1.64 pp |
| Calculation, selected depth-22 three-root tier screened for ≥10 pp loss | 230/187/0; 131/92 | 41/24/0; 22/15 | 34.09/15.29 → 36.75/13.57 pp, screen only |
| Openings, initial contiguous Before Opening phase | 716/22/0; 176/20 | 129/2/0; 33/2 | 17.74/0.53 → 31.93/0.49 pp |
| Openings, first significant error by game | 156/20/0; 176/20 | 31/2/3; 33/2 | 1/0.114 → 1/0.061 |
| Strategy, generic Middlegame loss screen | 3,190/670/0; 174/157 | 636/155/0; 33/31 | 34.31/5.95 → 34.20/6.70 pp, screen only |
| Endgames, Before Endgame phase | 1,443/152/0; 91/49 | 190/24/0; 14/8 | 38.44/3.66 → 44.73/5.02 pp |
| Time management, rapid debit loss screen | 2,622/259/0; 171/118 | 460/44/0; 33/23 | 32.87/2.96 → 35.15/3.07 pp |
| Time management, intermediate debit loss screen | 2,089/526/0; 169/146 | 377/127/0; 32/29 | 34.59/6.96 → 35.43/8.93 pp |
| Time management, recorded loss on time | 175/1/0; 176/1 | 34/2/0; 36/2 | 1/0.006 → 1/0.056 |
| Advantage conversion, first proven Before ≥.80 | 82/61/0; 143/61 | 14/11/0; 25/11 | 1/0.427 → 1/0.440 |
| Defensive play, Before ≤.20 and known quality | 973/29/0; 106/25 | 95/4/0; 19/4 | 13.83/0.40 → 14.55/0.59 pp |
| Defensive play, first episode and no subsequent recovery ≥.50 | 55/51/0; 106/51 | 12/7/0; 19/7 | 1/0.481 → 1/0.368, episode only |

### Category interpretation and evidence coverage

- **Tactical awareness.** Enumerate legal moves on the actual board. If the player has an immediate mate, credit any legal mating move. Otherwise, count one avoidable threat opportunity only when some legal choices allow an immediate mate and others prevent it. The scan covers all 7,472 decisions including games without a compatible run. Broader material-winning motifs and longer refutations have no validated denominator or recall estimate. All 11 missed immediate mates in development had 0 pp loss. The two holdout cases of allowing mate averaged 50 pp. Report the exact board outcome alongside WDL headroom. The development avoidable-threat stratum clears 20 games / 100 decisions. Holdout has 61 units. Missed immediate mate fails the decision floor in both.
- **Calculation.** The stored depth-22 MultiPV 3 tier contains 417 and 65 alternatives positions, of which 411 and 64 are partial-root. Distinct legal candidate moves and reviewable replies are available. The tested loss screen leaves player reasoning and the population of calculation opportunities unmeasured. Alternative positions are selected by prior analysis. A missed fork, failure to anticipate a reply, and incorrect evaluation of a seen reply can produce the same played move. Diagnostic successes, failures, severity and agreement are unavailable without qualitative evidence.
- **Openings.** Group by color and Before board state (piece placement, mover, castling rights and legal en passant), so transposed move orders share a position. There are 245 and 74 position strata. None has 100 decisions. The initial White position is the largest by games (89 and 18). The first-error game metric allows prefix-known events and complete clean prefixes. The three unknown holdout games place its observable failure rate between 5.56% and 13.89%. Use early loss as context. A preparation gap, opening choice and move-order cause require review.
- **Strategy.** The Middlegame screen identifies positions for review including both costly and lower-loss choices. No systematically annotated positional feature, candidate plans or independent annotations were available. Position-level plan hypotheses and tactical counterexamples can be inspected. There are no eligible strategy success/error, severity or recurrence estimates.
- **Endgames.** The phase screen clears the floor only in development. There are 425 and 63 exact material strata and 80 and 26 grouped strata. No exact stratum passes. The three development groups that pass have symmetric material with pawns and one rook/one minor (18 errors/159 units), two rooks/one minor (25/187), or two rooks/two minors (26/124). Holdout has zero supported groups. The phase precedes the move, including a move that changes material or ends on a board-proven mate or automatic draw. The same phase can contain tactical blunders and moves requiring endgame technique. Technique opportunity coverage is unknown.
- **Time management.** Join legal moves to archived raw and canonical consecutive same-side clocks using the published 10+0 lexical envelope. Development/holdout counts kept outside the valid-debit set include first-for-side (171/36), final recorded ply (89/15), abandonment (78/0), near-zero (113/16) and timeout last-for-side (1/2). Holdout additionally has 137 otherwise valid debits lacking a standard pair. Among joined moves, 174/40 debit bands and 1/0 pressure bands are ambiguous. The baseline adjusted rapid-minus-intermediate loss is −3.56/−5.41 pp on shared phase × Before-state support of 2,881/2,615 and 500/504 units by band. The 60-minute block intervals are [−4.34, −2.84] and [−7.23, −3.54] pp. Both cohorts support Middlegame, development alone supports Endgame, and neither supports Opening. The recorded association can reflect move difficulty, opening familiarity and selection. Baseline pressure (73/24 rare-side units) and prolonged debit (71/25) miss the floors. Zero games qualify for full-game phase shares. Confirmed losses on time use source termination and result over 176/36 identifiable completed games.
- **Advantage conversion.** The first qualifying Before requires known earlier Before states. There were 143/25 triggers, 33/8 known nontriggers and 0/3 unknown trigger states. Eligible outcomes are complete. Excluding documented time and administrative finishes gives 60/134 and 10/24 failures. The 60-minute block intervals for the baseline rates are [33.3%, 51.2%] and [25.0%, 63.2%]. Treating the three unknown holdout triggers as all opportunities with one extreme outcome gives conservative bounds [39.3%, 50.0%]. Episodes measure a result after a winning position. They can support a review of where an advantage was lost, with distinct source endings and links to board evidence.
- **Defensive play.** Low expectation caps the maximum loss, and already-lost positions can admit a relative improvement without a practically saving move. Among 55 and 12 observed recoveries, 52 and 12 crossed after an opponent move. Development's three player crossings were +0.1, +0.3 and +0.8 pp, with no gaps in these episodes. Recovery triggers were unknown in three holdout games. Treating them as all triggered gives conservative no-recovery bounds [31.8%, 45.5%]. The existing targeted verification flags provide 66 and 6 defensive opportunity examples, with 61 and 5 flagged successful defenses. That selective evidence cannot estimate practical-defense recall or frequency. The broad low-state move and recovery measures both miss the holdout game floor.

## Denominator and overlap audit

For a fixed metric, error rate is M/N, severity is the mean over the same M errors, and cost is the sum of those severities divided by N known opportunities. An eligible known success contributes to N. An unknown outcome contributes only to missingness bounds. For example, development Opening has 22 errors in 738 decisions and mean error loss 17.74 pp, giving 0.53 pp per decision. Development allowed-mate cost is 0.19 pp, though the board-level error rate is 6/269. Zero cost for observed successes and errors with zero WDL impact is distinct from unavailable cost in the absence of known outcomes or complete error severity. The game-unit cost for conversion is 61/143 = 0.427 failures per game. Its magnitude cannot order a move-unit cost.

Canonical game and player ply identify a shared move error. The initial error views (mate, Opening, Endgame and low-state defense) contribute 220 labels at 214 distinct development positions, with six Endgame/defense overlaps, and 32/32 in holdout. Phase-first attribution assigns 152 Endgame and 23 defense errors. Defense-first assigns 146 and 29. Both preserve 214 combined move events and retain the original descriptive rates. The three clock comparisons use overlapping sets of the same moves and receive no independent priority weight. In 61/61 development and 11/11 holdout nonconversions there was at least one player move at or after the episode anchor crossing below .80. Of those episodes, 23 and 5 had a crossing also labelled by one of the move screens in the overlap audit. These links establish chronology. Unresolved attribution withholds independent priority credit. For example, a decline through .80 at the anchor can occur in a later win.

A read-only SQL and replay spot check inspected 41 success, loss, episode and clock examples across the eight categories. It independently recomputed WDL from raw ranks, checked stored position IDs, replayed SAN and sampled raw clock endpoints. The sampled linked Before/After values and anchors agreed with the output; recorded game endings and tactical examples were checked against the source and legal board. This was one reviewer using deterministic examples from the frozen files. Formal reviewer agreement, broad tactical recall, strategic feature coverage and player verification are **TBD**. Controlled tests cover exact cost, unknown and zero outcomes, legal tactical successes, isolated recurrence and shared episode anchors. Existing tests also cover stale or incomplete runs, duplicated imports, truncated prefixes, phase transitions, mate/rule draws and clock exclusions.

### Representative positions

Links use the local Game Viewer on the default port. The query specifies the frozen run and the played ply (the Before board is one ply earlier). Results refer to the local corpus.

| Sample | Observation |
| --- | --- |
| Tactical miss and success | [44.Qxa2](http://127.0.0.1:8765/analysis/games/0007e88245824c7abde6ab33d920fe9e?run=cd412b843c594727861cf7264b95ead1&ply=87) missed the legal 44.Rxh7# while standard expectation stayed at 100%. [33...Bf6#](http://127.0.0.1:8765/analysis/games/026b85400ee24e34b42e69d4be44a2e2?run=e8fbdc41b8744ca0920d0ecf1e75eb79&ply=66) is a board-proven success. |
| Tactical threat | [22...f5](http://127.0.0.1:8765/analysis/games/a9c9f64f6bcb473c8e2fd0f207454140?run=3e80d88c4824494bab22b2a48f40e43f&ply=44) allowed and was followed by 23.Qxh5#. The stored 22...g6 line avoids that immediate mate. |
| Calculation | [8.Ne5](http://127.0.0.1:8765/analysis/games/00e4e5fe9b8344ae8211b32bd5f014a1?run=a660885eccc544258f1e803a7d75f45f&ply=15) lost 39.35 pp and met 8...Bb4+ 9.Bd2 Qxd4. The stored three-root tier gives Be2, h4 and Qb3. [16.Qe3](http://127.0.0.1:8765/analysis/games/00bb9e33be62416b84eecc8e22935397?run=2fb0c7f97ea249e49c0d02cba7dcd33e&ply=31) preserved expectation and has a different reply in the stored continuation than in the game. Both support recall questions about considered replies. |
| Opening and shared episode | [4.Be3](http://127.0.0.1:8765/analysis/games/0b0edbc2c0554f9ba4ee2c853782ae35?run=273d3860f59d4e619e99e6f0175e71de&ply=7) fell from 99.6% to 50.4%, with 4.d5 as the Before PV and 4...cxd4 played. This is also the conversion anchor of a game ultimately won. |
| Strategy | [9.O-O](http://127.0.0.1:8765/analysis/games/0007e88245824c7abde6ab33d920fe9e?run=cd412b843c594727861cf7264b95ead1&ply=17) lost 11.15 pp. Review the pin threat after ...Bg4 and the timing of h3 in the stored alternative. Holdout [7.e5](http://127.0.0.1:8765/analysis/games/0b0edbc2c0554f9ba4ee2c853782ae35?run=273d3860f59d4e619e99e6f0175e71de&ply=13) met ...Qa5+ and ...Qxe5. This short tactical reply illustrates why phase loss alone fails as a strategy label. |
| Endgame | [23.Nb5](http://127.0.0.1:8765/analysis/games/0007e88245824c7abde6ab33d920fe9e?run=cd412b843c594727861cf7264b95ead1&ply=45) lost 49.60 pp, with 23...Nxc4 24.Rxc4 Rxb5 in the After PV. [22.b4](http://127.0.0.1:8765/analysis/games/0007e88245824c7abde6ab33d920fe9e?run=cd412b843c594727861cf7264b95ead1&ply=43) in the same game stayed at 100%. |
| Clock counterexamples | At [ply 17](http://127.0.0.1:8765/analysis/games/0007e88245824c7abde6ab33d920fe9e?run=cd412b843c594727861cf7264b95ead1&ply=17), the raw debit was 1.6 s with envelope [1.5, 1.7] s from 570.9 s, with an 11.15 pp loss. At [ply 21](http://127.0.0.1:8765/analysis/games/0007e88245824c7abde6ab33d920fe9e?run=cd412b843c594727861cf7264b95ead1&ply=21), 26.1 s from 563.7 s accompanied a loss below the cutoff. |
| Conversion and forfeiture | The [ply-12 anchor](http://127.0.0.1:8765/analysis/games/af48301fdf234feeb301ca299c78d8ec?run=6b36de24a72a4ddda76030be7dba330a&ply=12) preceded a confirmed loss on time. This episode contributes to both descriptive denominators and is excluded from the conversion ending sensitivity. |
| Defensive play and recovery | [10.Nxg6](http://127.0.0.1:8765/analysis/games/00e4e5fe9b8344ae8211b32bd5f014a1?run=a660885eccc544258f1e803a7d75f45f&ply=19) fell from 10.3% to 0%. [17.Bf3](http://127.0.0.1:8765/analysis/games/0007e88245824c7abde6ab33d920fe9e?run=cd412b843c594727861cf7264b95ead1&ply=33) moved from 12.9% to 23.4%, with recovery crossing only after 17...Qe7 at ply 34. |

## Development sensitivity and holdout checks

All rates below preserve the original unit. Gauges use a common support floor of 20 games / 100 decisions for moves or 20 known games for episodes. Recurrence, missingness and unit comparability are separate checks. The fixed 95% known-outcome gate is scoped to identified opportunities, so missing trigger evidence remains separate.

| Development variant | Errors / known opportunities | Effect |
| --- | --- | --- |
| Standard loss threshold 5/10/15 pp | Opening 53/738, 22/738, 10/738. Endgame 179/1,595, 152/1,595, 131/1,595. Defense 57/1,002, 29/1,002, 9/1,002. | Endgame crosses the illustrative medium band only at 5 pp. |
| Conversion Before .75/.80/.85 | 61/143, 61/143, 60/142 | Failure stays within 42.3–42.7%, but anchor positions and episode provenance can differ. |
| Defensive Before .15/.20/.25 | 15/979, 29/1,002, 36/1,020 | The conditional error rate changes from 1.53% to 3.53% as headroom grows. |
| Rapid debit 1%/2%/4% | Adjusted rapid-minus-intermediate loss −3.71/−3.56/−3.51 pp | Direction holds in the supported overlap. |
| Pressure 15/30/60 s | Adjusted pressure-minus-normal loss −3.00/+1.98/+2.20 pp | Only 60 s meets both floors in development. Direction varies. |
| Prolonged debit 15%/20%/30% | Adjusted prolonged-minus-intermediate loss +6.57/+13.10/+20.52 pp | Only 15% meets both floors in development. Baseline holdout remains sparse. |

The broad phase result is sensitive to aggregation. Move-weighted vs equal-game-weighted development/holdout rates are Opening 2.98/2.55% and 1.53/1.26%, Endgame 9.53/8.64% and 11.21/15.99%, and low-state defense 2.89/3.97% and 4.04/7.89%. Percentile intervals use 2,000 draws, seed 9512, with whole games or 60-minute session blocks (81 development and 27 holdout blocks). For Endgame the game interval is [7.43%, 11.81%] / [5.75%, 20.46%] and the block interval is [7.01%, 12.08%] / [5.76%, 19.55%]. Holdout has only 14 endgame games. The equal 66-day historical windows [2026-08-08, 2026-10-13) and [2026-10-13, 2026-12-18) furnish 17 and 36 source games, with 17 and 33 compatible games. The earlier window misses the game floor and the later window omits three Black games. Withhold directional skill labels.

The shadow ranking is a stress test of numerical gates, using fixed arm-specific denominators and no cross-unit cost comparison. It considers the pooled tactical mate scan, Opening, Endgame, low-state defense and conversion. The base requires 20 games and 100 move decisions or 20 known opportunity games, at least five distinct error games, at least 95% known outcomes, ≥10% error rate for medium and ≥30% for high. Move high additionally requires mean error loss ≥20 pp. The medium/high thresholds and availability of a training action remain unvalidated. Clock association and qualitative categories do not enter the ranking. The base development bands give conversion high and all four move signals low. The frozen holdout gives conversion high, Opening low and the remaining three insufficient, including the pooled tactical scan with just 63 decisions. Base descriptive selection contains only conversion in both. Floors of 10/50 and 30/150 and recurrence minima of three and ten leave the development selection unchanged. Looser priority cutoffs (5%, 25%, 15 pp) add Endgame and pooled mate. Stricter cutoffs (20%, 40%, 25 pp) leave only conversion. Attributed phase-first and defense-first screens keep the same base selection. Exact ties at the third slot remain shared candidates with the cutoff slot withheld, as checked on fixtures.

This sensitivity shows a stable high rate of nonconversion in both cohorts and unstable membership when three descriptive slots are forced by relaxed bands. It supplies no confirmed diagnosis, as a frequency threshold on binary game outcomes is easier to cross than one on individual moves, and all categories lack adjudicated causal labels. A cross-category top three of actionable weaknesses remains unsupported. A descriptive conversion review candidate is available.

## Decisions for approval before 09.6.3

The [09.6.3a methodology](WEAKNESS_SPECIFICATION.md#evidence-based-training-hypotheses--approved-methodology) governs how these findings can inform hypotheses and validation. The shadow ranking and all candidate ranking gates and cutoffs retain their experimental status. The known-outcome and recurrence screens have no diagnostic role in 09.6.3b. The single-player chronological holdout with prior aggregate exposure provides no independent player replication, diagnosis validation or evidence of training transfer. The approved limit of three active priorities, with user approval and no forced quota, supersedes the earlier open question about empty slots. The user approved the operational rules for 09.6.3b observation, descriptive reporting and review-candidate selection.

| Status | Operational rule |
| --- | --- |
| **Approved** | Reuse the canonical and compatible-run gates and publish known eligible successes, errors, unknown triggers/outcomes, distinct games, distinct error games and position links. Retain the 10 pp standard move screen and separate targeted verification. In comparable move strata use pp per opportunity for cost. Publish binary game rates in their own units. |
| **Approved** | Use 20 games / 100 decisions and 20 known opportunity games as quantitative display floors. Keep slim strata as drill-down with explicit counts. Treat numerical recurrence and missingness thresholds in this experiment as screening settings. Require corroborated recurring evidence and a specific practice target for an actionable priority. |
| **Approved** | Surface deterministic immediate-mate findings as board observations with separate strata for missed mates and avoidable allowed mates. Keep the impact in standard WDL alongside the board outcome. Defer broader tactics prevalence and automatic motif diagnoses pending positive/negative adjudicated samples and opportunity-recall validation. |
| **Approved** | Permit descriptive Opening loss and first-error timing, with position/color links and no preparation labels. Permit supported Endgame phase and grouped material summaries, retaining exact tuples. Defer branch and material recurrence labels where the floors fail, and ask for review of opening preparation or specific technique before diagnosing them. |
| **Approved** | Surface rapid/intermediate archived-clock associations only where both bands have common phase/state support and keep source forfeits separate. Defer pressure, prolonged and full-game phase-share contrasts. Interpret running out of time and measured clock debit as separate observations. |
| **Approved** | Report first-trigger conversion outcomes and ending sensitivity, including wins and failed episodes with traceable losses. Report supported low-state quality and recovery separately with crossing mover and gaps. Defer missed practical defenses until candidate alternatives and reference judgments support an opportunity denominator. |
| **Approved** | Offer calculation and strategy positions for qualitative review only. Collect the player's considered replies or plan, competing explanations and disconfirming examples. Use a second annotator for validation if available. |
| **Approved** | Preserve secondary labels and metric-specific denominators, group move evidence once by game/ply, and link episodes only with corroborated evidence. Withhold shared priority credit when attribution is uncertain. Offer conversion episodes as review candidates. |
| **TBD** | Cross-category ordering, final high/medium/low cutoffs, minimum recurring-error confidence, review lifecycle and trackable technique labels. Revisit after independent qualitative evidence and a separately authorized validation sample. |

## Verification

The targeted Weakness, Performance validation/revalidation, archive clock, Phase Analytics and Time Analytics tests passed (44 tests). Ruff check and format and the targeted mypy check passed. The private snapshot and manifests are required for reproduction of the corpus results. Ordinary fixture tests require no user data or engine process.


## 09.6.3b comparison

The private frozen snapshot and manifests were unavailable at the documented path. The observation engine used a read-only transaction on the available local archive with the same rated Chess.com Rapid 10+0 cohort, standard start, profile and October 13 split. This compares aggregate results against the report. Exact snapshot and membership hashes could not be verified.

| Check | Development | Holdout |
| --- | ---: | ---: |
| Source games / compatible games | 176 / 176 | 36 / 33 |
| Source decisions / compatible pairs | 6,193 / 6,193 | 1,279 / 1,136 |
| Immediate mates missed / avoidable mates allowed | 11 / 6 | 0 / 2 |
| Nonconversions / known opportunities | 61 / 143 | 11 / 25 |
| Nonconversions excluding time and administrative finishes | 60 / 134 | 10 / 24 |
| No recovery / known recovery opportunities | 51 / 106 | 7 / 19 |
| Rapid minus intermediate adjusted loss in pp | −3.56 | −5.41 |
| Calculation / strategy review candidates | 417 / 3,860 | 65 / 791 |

Success, error and unknown counts matched for all 12 implemented summaries, including opening timing, endgame and low-state quality, and forfeits. The mate, opening, endgame and defense error screens produced 220 labels at 214 distinct decisions in development and 32 labels at 32 decisions in holdout. Both cohorts supported the middlegame clock contrast. Development also supported Endgame, and both Opening contrasts fell below the floors. The regular Performance phase-prefix rule can stop earlier than the frozen experiment's player-ply-only opening check if the phase leaves Opening between player turns and returns. There was no aggregate discrepancy in this archive. Recorded forfeits use Performance's provider corroboration gate. The archive had 43 raw ambiguous debit bands in holdout, of which 40 joined a compatible standard pair, matching the experimental joined denominator. Clock uncertainty in the engine uses the existing game-cluster bootstrap. The experimental session-block intervals remain in this report.
