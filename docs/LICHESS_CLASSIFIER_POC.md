# Lichess Tactical Classifier PoC — 09.6.2b

**Approved** — 09.6.2 was accepted after [Quality #107](https://github.com/bperekitko/chess-forge/actions/runs/50259609114) passed on `37a70d2`. ChessForge prioritizes training orchestration, consistency, progress tracking and integration of external chess resources over rebuilding existing chess tools. See the [decision record](DECISIONS.md#training-orchestration-and-external-chess-resources) and [empirical validation](WEAKNESS_VALIDATION_REPORT.md).

**Proposed** — Adapt the Lichess tagger for optional, human-reviewed drill selection, subject to licensing clearance and independent motif annotation. Across 100 positions, its offline tagging path matched the exact mate-in-one reference on every supported line. The broad motif tags appeared on 18 of 30 quiet controls and require a decision-level evidence check before they can guide training. Production integration and 09.6.3 require separate authorization.

## Upstream selection

| Candidate | Licensing and maintenance at reviewed revision | Inputs and dependencies |
| --- | --- | --- |
| [ornicar/lichess-puzzler](https://github.com/ornicar/lichess-puzzler/tree/8e24b6d5e2b9618e41581a327926e4ac67c610a2) | AGPL v3 license text. The Oct 23, 2026 HEAD merges a king-fork enhancement. The Sep 29 change fixes engine shutdown in the auxiliary zugzwang path. | The deterministic [`cook(Puzzle)`](https://github.com/ornicar/lichess-puzzler/blob/8e24b6d5e2b9618e41581a327926e4ac67c610a2/tagger/cook.py) accepts a PGN mainline, with a preceding opponent move and a solver-relative centipawn score for non-mates. The tagger CLI pins `chess==1.3.0` and `pymongo==3.11.0`. The PoC imported the pure tagger directly using ChessForge's existing `chess==2.0.0` and Python 3.12.3. MongoDB belongs to the upstream workflow around the tagger. |
| [cakiki/chess-puzzler](https://github.com/cakiki/chess-puzzler/tree/e7d2fae6d2f57c9407beb93766acddba4face204) | The package declares `AGPL-3.0-or-later`. The Apr 11, 2026 HEAD and preceding four commits update the README. Version 0.1.1 exposes a package API with modular tag functions. | Python ≥3.10 with `chess`, `tqdm` and `click` as declared dependencies. Tagging uses a populated PGN node/mainline and explicit solver color. `cook(puzzle, engine=None)` tags stored lines. The finder uses a game and UCI engine. Passing an engine to the tagger enables zugzwang and search-based difficulty checks. |

Select **ornicar/lichess-puzzler** for its more recent work on the tag rules and the small import surface of the pure classifier. Both candidates can tag precomputed lines and both carry copyleft obligations. The package API in cakiki is easier to call, but the upstream Lichess code includes the newer king-fork change. Only the Lichess candidate was executed on the frozen sample.

### Licensing assessment

Lichess ships the [AGPL v3 license text](https://github.com/ornicar/lichess-puzzler/blob/8e24b6d5e2b9618e41581a327926e4ac67c610a2/LICENSE). The cakiki license expression is in its [package metadata](https://github.com/cakiki/chess-puzzler/blob/e7d2fae6d2f57c9407beb93766acddba4face204/pyproject.toml). The PoC runs an unmodified local upstream checkout. ChessForge's repository carries the diagnostic runner and report. Under the AGPL, conveying a covered work brings license, notice and Corresponding Source obligations, and §13 requires a source offer for remote users of a modified covered program when they interact with it over a network. ChessForge has no project-wide license file. Before copying, embedding or distributing a tagger, resolve the intended distribution and integration boundary, the applicable notices and source obligations, and compatibility with the pinned GPL-licensed `chess` library. Launching an external process alone does not settle whether the resulting work is covered. [ChessForge release terms](../README.md#licensing-and-distribution).

## Frozen sample and protocol

The PoC reused the 09.6.2 [private SQLite snapshot and Performance manifest](WEAKNESS_VALIDATION_REPORT.md#frozen-evidence-and-reproduction). It read an immutable copy of the snapshot with a read-only connection and selected compatible completed runs in the principal analysis profile. The run is one intentionally enriched sample across development and holdout from a single player's rated Chess.com Rapid 10+0 games. It contains 100 distinct board states from 74 canonical games. Eligibility required a known standard loss pair and a preceding actual move to provide the Lichess puzzle trigger. Strata were selected before running the tagger. Within each stratum the runner ordered games and plies by a fixed SHA-256 key and skipped repeated EPDs.

| Stratum | Candidate decisions before EPD deduplication | Frozen positions | Player best-line motif tags present | Opponent reply-line motif tags present |
| --- | ---: | ---: | ---: | ---: |
| Mate in one played | 21 | 10 | 10 | 0 |
| Mate in one missed | 11 | 10 | 10 | 5 |
| Avoidable mate in one allowed | 8 | 8 | 3 | 8 |
| Avoidable mate in one prevented | 304 | 12 | 6 | 4 |
| Other loss of at least 10 expected-score percentage points | 974 | 30 | 14 | 20 |
| Quiet opening control | 390 | 30 | 8 | 13 |

Quiet controls were plies 3–10 with loss at most 1 pp, no check on the player, and a played move that gave no check and captured nothing. The mate strata take precedence over the other screens. A quiet control tests whether tagging a PV would spuriously flag the original decision. It supplies no reference label for motifs in the continuation. Motif counts exclude scoring, length, endgame and contextual tags such as quiet moves, castling, general flank attacks and defensive moves. The private output retains all upstream tags.

The adapter replayed two standard rank-one PVs per decision wherever usable. The previous actual move is the trigger for the player's best line. The played move is the trigger for the opponent's reply line. These roles keep the two solvers' tags distinct. The adapter checks legal UCI replay, reads stored White-relative scores as solver-relative centipawns, and recognizes a mating endpoint on the board. The private manifest preserves game, run, ply, position IDs, FENs, UCI moves, line ranks and scores, including eligible stored alternatives. Eight positions had unrestricted MultiPV and all eight covered only part of the legal roots. Fifty-two had a stored played-root search. The PoC collected these records for review, and its headline counts use the two standard PVs only. Different roots, search depths and horizons may affect which tactics appear.

## Results and error review

- **Coverage.** The classifier ran on 99/100 player best lines and 87/100 opponent reply lines. Eighty-six positions had both lines classified. Ten opponent reply lines were inapplicable because the player's actual move ended in mate. Four PVs finished with the designated solver getting mated, outside the puzzle convention. This affected one player best line and three opponent reply lines. No additional missing PV or incomplete-mate-score case occurred in this sample. Starting positions without a legal preceding trigger were outside the sampling frame.
- **Motifs.** The most frequent non-mate labels were clearance (18 best / 26 reply), sacrifice (7 / 8), pin (2 / 6), discovered attack (2 / 3), fork (2 / 2), and exposed king (4 / 2). The same line can have multiple tags. The definitions and puzzle assumptions come from the upstream rules. They allow motifs arising deep in a hypothetical line.
- **Exact reference.** Legal move enumeration established whether either root had a mate in one, independently of the tagger and PV. On supported lines, `mateIn1` had 20 matching positives and 79 matching negatives at the player root, and eight matching positives and 79 matching negatives at the reply root. There were zero false positives and zero false negatives against this narrow board reference. The 14 unclassified or inapplicable lines sit outside those comparisons. The sample deliberately enriched immediate mates and used the same deterministic mate rule to define strata. These counts do not estimate general classifier accuracy.
- **Missed and allowed opportunities.** The board reference establishes ten missed immediate mates and eight decisions allowing an avoidable immediate mate. The tagger found `mateIn1` in the relevant PV for all 18 cases. The ten correctly played mates also carried the tag. The twelve successful mate preventions had no immediate mating reply. Proving a threat was avoidable required examining the other legal player moves. A label in the played line alone does not establish avoidability. A WDL loss screen alone would miss P011 and P021, both with zero recorded loss on the standard expected-score scale.
- **Decision-level false alarms.** Eight quiet controls had motif tags on the best line, thirteen on the reply line, and eighteen on at least one. P087 played the engine's first choice `Nf3` with zero recorded loss and still received clearance tags in both lines. Treating every tag as evidence of a mistake gives a false alarm in that example. The underlying motif may be valid within its hypothetical line. P058 tags a fork in the alternative starting `Nh5`, with the fork appearing much later. A large recorded move loss plus that tag is insufficient to say that the player missed a fork at the original board.
- **Unknown motif false positives and false negatives.** Sixteen of thirty other significant-loss positions had no best-line motif under the PoC grouping. Those errors may be positional, outside the rules, or rely on tactics absent from the chosen PV. Longer forced mates, forks and material gains lack a separately adjudicated reference across the sample. Their false-positive and false-negative counts are therefore unknown. Untested alternatives and motifs beyond the stored horizon remain unsupported. Counting tag absences as negatives would conceal those gaps.

A tag describes a pattern seen in one continuation. A diagnostic finding needs the player's opportunity, outcome, available alternatives and a concrete consequence tied to the actual choice. A recurring weakness additionally needs compatible cases, successful and disconfirming examples, and user review. The [approved interpretation rules](WEAKNESS_SPECIFICATION.md#diagnostic-interpretation--approved) govern confirmation, priority and the separation from mastery, rating and XP.

## Manual verification

The IDs below locate full board and continuation records in the private manifest. Open the `fen` in a board editor, replay the listed move and use `before` / `after` evidence matching the corresponding position IDs. The row contains the original game and ply for inspection in ChessForge. The table leaves source identifiers and full positions in the private artifacts.

| Sample ID | Replay and check |
| --- | --- |
| P001 | The player chose `Rg1#`. Check the before-line mate tag and the terminal board with no opponent reply. |
| P011 | The player chose `Kf8` with `Bf2#` available. Check the mating move from the original board and the independently stored zero expected-score loss. |
| P021 | The player chose `Qb3`, allowing `Qg7#` or `Qe8#`. Compare the best root `Qg6` and verify whether it prevents immediate mate. |
| P028 | The player chose `Rg1`, allowing `Ra8#`. The before PV starting `Re1` ends in the designated solver being mated. Inspect why the before line is unsupported even though the played line classifies. |
| P029 | The player chose `gxf6`, preventing an immediate mate. Compare legal alternatives, then inspect the clearance and pin tags in the opponent's later continuation. |
| P058 | The player chose `Nxe4` (50.4 pp standard loss). Inspect the fork tag on the long alternative starting `Nh5` and the reply beginning `Nxe4`. Identify which ply contains a fork before attributing the error. |
| P087 | The player chose `Nf3` (0 pp standard loss). Follow the long PVs to inspect clearance while verifying that the played move matched the best root. |

## Runtime, reproduction and verification

The seven timing passes measured PGN construction, legal replay, SAN conversion and tagging for the 200 attempted branches. The measurement excludes upstream checkout, SQLite extraction, reference enumeration and JSON output. On an Intel Core i9-13900H with Python 3.12.3 and `chess==2.0.0`, median runtime was about 2.95 s per 100 decisions (about 30 ms per decision). The runner launched zero UCI engine processes. Running upstream puzzle generation or engine-dependent zugzwang checks would require more analysis. Recovering lines outside stored evidence would also require further search or independent annotations. That work was outside this PoC.

Use the [diagnostic runner](../tools/diagnostics/lichess_classifier_poc.py) from the repository root with the existing environment. The original `sample.json` and `results-final.json` are in `/tmp/chess-forge-poc.fNaRlK/` on the execution host. Keep them private. If the temporary files expire, regenerate the sample from the frozen 09.6.2 inputs. The ordered sample digest is `bad6c78a6299bad9a956eb5d8c10d2e3b6384a360f64d88c860e1a6425322453`. Result timings vary across runs.

```bash
umask 077
source_dir=/tmp/chess-forge-0962.rrTxYF
poc_dir=$(mktemp -d)
git clone https://github.com/ornicar/lichess-puzzler.git "$poc_dir/lichess"
git -C "$poc_dir/lichess" checkout --detach 8e24b6d5e2b9618e41581a327926e4ac67c610a2
.venv/bin/python -m tools.diagnostics.lichess_classifier_poc freeze \
  "$source_dir/snapshot.sqlite3" "$source_dir/performance.json" "$poc_dir/sample.json"
.venv/bin/python -m tools.diagnostics.lichess_classifier_poc classify \
  "$poc_dir/lichess" "$poc_dir/sample.json" "$poc_dir/results.json"
sha256sum "$poc_dir/sample.json"
```

Two classification runs produced identical tags. A separate replay check verified all 200 mate-in-one root labels from legal SAN and the report links resolve locally. All 44 targeted Weakness, Performance validation/revalidation, archive clock, Phase Analytics and Time Analytics tests passed. Ruff lint and format passed on the runner.

## Recommendation

Under the [09.6.3a methodology](WEAKNESS_SPECIFICATION.md#evidence-based-training-hypotheses--approved-methodology), a continuation tag is potential review context tied to a specific stored line. Tags on two lines for the same decision can inform competing hypotheses but cannot establish independent corroboration. Keep missing or inapplicable lines explicit. The enriched, partly overlapping sample supplies neither an independent diagnostic test set nor a basis for assessing intervention effectiveness.

**Proposed — Adapt.** Keep exact mate findings grounded in legal move enumeration. Consider the Lichess tags as navigation aids for reviewing evidence and finding drills in external training resources. Any future adapter would need the solver, root, motif ply and consequence, with an explicit unsupported outcome when the available evidence ends. Test against a blinded, independently annotated set with positive and negative examples before using material motifs to select diagnostic priorities. Licensing and production authorization remain **TBD**.
