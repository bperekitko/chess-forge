# Stage 09.3.6.2 Analysis Policy Optimization

## Protocol

Experimental policy v1 is the baseline. This experiment uses Stockfish 19 with 3 threads, 128 MiB Hash, native WDL, Turbo disabled and no configured tablebases. Every search starts a fresh UCI game and reconstructs the complete legal history. The runner checks the Turbo control before each search and uses the existing thermal baseline, warning cooldown and stop checks. The local supervisor snapshots and restores Turbo and verifies the readback. The experiment leaves RAPL and other controls at their original settings.

The full-game comparison uses the [existing rated corpus](../tools/diagnostics/evidence/rated-corpus.json). The development games are `rCVPNf48`, `S2oKaByq` and `83C3NBAR` (244 plies). The holdout games are `PyrstHVP`, `fFtQuNNs` and `yqGGPxoj` (209 plies). Development and holdout game IDs and player names are disjoint. The groups include significant and defensive samples and a game ending in board-proven mate apiece. The diagnostic sets user colors White, Black, White in each cohort and uses those assignments across arms. This small, deliberately selected corpus supports matched comparisons. It cannot estimate production prevalence.

The archive supplies the games, legal move histories and previously sampled ply for each game. [Earlier calibration searches](ANALYSIS_CALIBRATION_REPORT.md) used 10 threads and 256 MiB Hash, different search limits and an adjacent depth-26 reference. Their scores and timings remain separate. The new reference uses its own process and unrestricted and played-move-constrained searches at the **same root**. It requests depth 26 with a 12-second engine limit per search. Audit roots are the seven evenly spaced indices from the first to last move, plus the archived sample when distinct. The schedule is independent of each arm's selections or flags.

Only reference pairs with two eligible observations enter the comparison. Eligibility requires target depth, compatible settings, exact score and native WDL from the same scored message, a nonempty legal PV and the requested played root. MultiPV additionally requires every expected distinct scored root at common attained depth. An exact terminal board result remains eligible without engine output for standard screening. Report shortfalls, missing evidence and disagreements. Reference depth, search resets, multithread variability and finite time limits constrain the comparison. The reference does not independently establish alternative-only flags such as competitive alternatives or a single defense within the searched sample.

## Arms

Use six matched development arms, changing one dimension at a time. The diagnostic calls the production v1 standard comparison, screening, critical decision and budget accounting logic. It schedules searches outside the database queue and records identical matched searches once for the experimental arms, charging the same recorded time to every arm that uses the measurement. Per-arm processing time is the sum of measured standard and critical engine search wall times, excluding the separate reference, cooldown, queue, storage and engine setup.

| Arm | Change from v1 |
| --- | --- |
| v1 | Standard depth 18, critical depth 22, existing ranking and candidate/MultiPV limits |
| Standard 16 | Screen the same full games at depth 16 |
| Critical 20 | Start same-root verification at depth 20 and keep escalation to 24 |
| Flexible | Permit up to 18 candidates per 80-ply block under the same game cap and active-search budget |
| Diagnostic order | Within a priority tier put the count of primary signals and severity ahead of the user-color preference |
| Selective MultiPV | Retain checks for defensive candidates. Suppress MultiPV 3 for uncertainty-only candidates. Retain the existing MultiPV 5 escalation for attempted checks. |

Every arm keeps a 180-second active critical budget, a five-second critical reservation and hard deadline, 24 candidates per game, and up to four uncertainty-only candidates per 80 plies. Caps remain four MultiPV 3 checks and two MultiPV 5 escalations per started 80-ply block. The flexible arm changes the block candidate limit from 12 to 18. V1 depth 24 escalation logic and all classification thresholds apply throughout.

The diagnostic considers only faster development arms for holdout nomination. It prefers more confirmed primary reference hits, then fewer primary disagreements, then less processing time. It records the nomination before opening the holdout searches. The holdout compares the nominated arm with v1 across the same three games.

For each primary flag, precision uses TP/(TP+FP) and detection recall uses TP/(TP+FN) inside the eligible reference set. Unresolved, excluded and unscreened reference positives count as undetected; their statuses are retained separately. Ineligible shallow evidence supplies no standard detection. Blank denominators indicate unavailable rates. A disagreement with finite-depth evidence does not establish a model error. Confirmed counts across all full-game positions are also shown, independently of audit agreement.

## Development results

| Arm | Standard / critical search wall s | Total search wall s | Eligible standard | Eligible critical searches | Confirmed / rejected / unresolved / excluded |
| --- | ---: | ---: | ---: | ---: | ---: |
| v1 | 133.00 / 237.15 | 370.15 | 247/247 | 121/131 | 30 / 1 / 14 / 24 |
| Standard 16 | 64.39 / 271.02 | 335.41 | 247/247 | 135/146 | 30 / 0 / 18 / 28 |
| Critical 20 | 133.00 / 164.90 | 297.91 | 247/247 | 128/132 | 33 / 2 / 10 / 24 |
| Flexible | 133.00 / 287.91 | 420.92 | 247/247 | 137/149 | 29 / 1 / 22 / 17 |
| Diagnostic order | 133.00 / 235.13 | 368.13 | 247/247 | 121/131 | 30 / 1 / 14 / 24 |
| Selective MultiPV | 133.00 / 215.24 | 348.25 | 247/247 | 115/124 | 28 / 0 / 17 / 24 |

The independent comparison admitted 22 of 24 reference pairs. Two searches fell short of depth 26. The eligible set had three significant mistakes, one missed opportunity and zero mate transitions. Every standard arm detected all three significant mistakes and the missed opportunity, with zero false positives for these flags. On the final critical decisions, v1, flexible, diagnostic order and selective MultiPV retained the same counts. Standard 16 and critical 20 each ended with **2/2 significant precision and 2/3 recall**, and unavailable missed-opportunity precision with **0/1 recall**. For the other arms, significant precision and recall were both **3/3**, and missed-opportunity precision and recall were both **1/1**. Mate precision and recall were unavailable throughout. The full-game confirmed mate counts ranged from one to three across arms, outside a reference set that could assess their recall.

- **Standard depth.** Depth 16 cut the standard search time by roughly half. It sent more work to critical verification, so total search wall time fell by 9.4%. In `rCVPNf48` ply 40, it screened both primary flags and left the position unresolved after verification. V1 confirmed both.
- **Critical depth.** Starting at depth 20 saved 19.5% overall and produced three more confirmed critical positions across the complete games. It also left the depth-26 significant mistake and missed opportunity at `rCVPNf48` ply 40 unresolved. Across 45 common attempted primary pairs, 44 were eligible at depth 20 and 42 at depth 22, with 42 eligible at both. Seven of the 42 changed label or primary flags. At ply 113 of the same game the depth-22 pair flagged a mate transition and depth 20 did not. That ply was outside the reference audit.
- **Flexible allocation.** The higher block cap reduced exclusions from 24 to 17. It added 50.76 s of total search wall time and increased unresolved decisions from 14 to 22. Confirmed positions fell from 30 to 29. Alternative-budget unresolved outcomes increased from four to eleven.
- **Candidate order.** The reorder changed four candidate outcomes and saved 2.02 s, with the same aggregate confirmations, exclusions and reference agreement. The observed difference provides little support for replacing v1 order.
- **Selective MultiPV.** This arm preserved audited primary detections and saved 21.91 s (5.9%). MultiPV 3 fell from 16 attempts and 10 eligible results to 12 attempts and six eligible results. Its search wall time fell from 67.53 s to 53.25 s. V1's single MultiPV 5 escalation took 5.00 s and was incomplete. Selective scheduling lost two competitive-alternative confirmations and confirmed fewer positions overall. It was nominated for holdout before those games were opened.

## Holdout results

| Arm | Standard / critical search wall s | Total search wall s | Eligible standard | Eligible critical searches | Confirmed / rejected / unresolved / excluded |
| --- | ---: | ---: | ---: | ---: | ---: |
| v1 | 113.15 / 251.89 | 365.04 | 212/212 | 88/107 | 18 / 0 / 20 / 55 |
| Selective MultiPV | 113.15 / 251.89 | 365.04 | 212/212 | 88/107 | 18 / 0 / 20 / 55 |

The eligible reference again covered 22 of 24 pairs, with two depth shortfalls. Both arms screened all five significant mistakes and both missed opportunities with zero false positives. Final significant-mistake precision was **4/4** and recall **4/5**. Missed-opportunity precision and recall were both **2/2**. The fifth significant mistake, `fFtQuNNs` ply 28, stayed unresolved because the depth-24 pair materially disagreed with the primary pair. Neither arm had an eligible reference-positive mate transition or emitted a mate transition within the eligible audit sample. Both confirmed one mate transition in the complete games.

Both arms scheduled exactly the same nine MultiPV 3 checks. One was eligible, and the nine took 42.31 s. Neither scheduled MultiPV 5. All candidate outcomes and search costs matched. This holdout showed no marginal time saving from suppressing uncertainty-only checks. The study also lacks an eligible, paired MultiPV 5 escalation from which to estimate its marginal benefit.

## Decision — Approved

Accepted at `644c670` after CI Quality #76. Retain experimental policy v1. The development depth reductions saved time but lost the same two audited labels on one position. The flexible budget and diagnostic-order arms did not provide a stronger quality–time trade-off in development. Selective MultiPV reduced work in development with fewer alternative confirmations, and its time saving did not carry to holdout. This study supports no policy change. Mate-transition recall and the value of MultiPV 5 remain **TBD**.

The reference excluded four of 48 pairs across the two cohorts. Depth 26 can still revise its evaluation, and one independent pair per sampled move limits assessment of search variance. The sample has few positive cases, and only the nominated variant was run on holdout. The report's search timings measure the analysis workload on this host. End-to-end queue and persistence latency remain outside this experiment.

## Evidence and reproduction

The native experiment took approximately 26 min 37 s and recorded 1,224 search records and 24 completed policy arms. The thermal monitor recorded 18,072 normal samples and a 63 °C peak. The maximum measured critical charge within any game and arm was 130.228 s. The [control readbacks](../tools/diagnostics/evidence/stage-09.3.6.2/control-readbacks.txt) show Turbo disabled during the experiment and restored to its initial enabled state. The [compressed JSONL](../tools/diagnostics/evidence/stage-09.3.6.2/policy.jsonl.gz) contains the manifest, search evidence, candidate outcomes, audit pairs and frozen nomination.

Use the existing pinned project environment. On a host with readable temperature sensors, snapshot the Turbo setting and disable Turbo through an authorized, supervised control with restoration on completion or interruption. The diagnostic checks that Turbo is off before every search. Run the measurement as the normal user with a locally installed Stockfish 19 binary and a new output file. The summary command also works directly on the archived evidence. It emits per-flag confusion counts, position-level disagreements, candidate dispositions and paired depth comparisons.

```bash
stockfish_binary=/absolute/path/to/stockfish
.venv/bin/python -m tools.diagnostics.policy "$stockfish_binary" /tmp/chess-forge-policy.jsonl
.venv/bin/python -m tools.diagnostics.policy_summary \
  tools/diagnostics/evidence/stage-09.3.6.2/policy.jsonl.gz
```
