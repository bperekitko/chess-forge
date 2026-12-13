# Analysis Specification

## Approved scope and status

Stage 09.3.1 calibrates an analytical methodology. The accepted Engine Foundation provides bounded UCI search, resource validation and thermal guards. The approved pipeline sequence is recorded in the [roadmap](ROADMAP.md). Preserve evidence and provenance, prioritize diagnostic reliability and require human verification before attributing causes or recommending training. See [Game Analyzer](GAME_ANALYZER.md) and [calibration evidence](ANALYSIS_CALIBRATION_REPORT.md).

The user accepted policy v1 as a versioned experimental baseline after review of `68347acffd713e7e20b4e94c569b9105dfbb19d0` and successful [CI Quality #60](https://github.com/bperekitko/chess-forge/actions/runs/48827032205). The numerical values still require broader validation before adoption as definitive production policy. A lower-depth label is preliminary. All thresholds are inclusive at their lower edge unless specified.

## Evaluation contract

- Before is an unrestricted search at the legal root immediately before the move. After is the unrestricted search after applying the actual move with the legal history retained. Reuse After as the next Before only when the exact search identity matches. Retain the root move and full legal principal variation. For checkmate and rule draws store explicit terminal outcomes, using game history to distinguish automatic draws from claimable draws.
- Store scores in White perspective with CP and signed mate as distinct variants. For mover-relative reporting negate CP and mate sign and swap W/L for Black. A terminal mate also carries explicit winner because signed zero cannot retain direction. Mate distance stays in the engine's declared unit. Never manufacture a CP equivalent for mate.
- Native UCI WDL is in permille. Validate nonnegative components summing to 1000. Expected score is `(W + D/2) / 1000`. It models engine outcomes and does not predict the result of an individual human game. Keep model-derived fallback separate from native WDL. Default policy leaves expected loss unavailable when native WDL is missing, except exact terminal outcomes.
- Retain signed deltas and expose loss as `max(0, before - played)` in mover perspective for comparable finite CP and expected scores. Negative raw deltas expose search noise. Missing, truncated PV, depth shortfalls, bounds and cancelled searches remain explicit. Bounds retain direction and may establish only a conservative interval. Require exact scores for normal classification. Record requested and attained depth, elapsed time, nodes, NPS and interruption cause.
- Adjacent searches use different turns, horizons, root branching and WDL material context. Even identical requested depths can produce incomparable effective horizons. A root-constrained recheck forces the played move at the same Before root and searches the unrestricted reference at the same depth and resources. Both searches can still differ in extensions, pruning and effort. Keep both versions and revise the preliminary label when they disagree materially. Avoid any claim of certainty from a single PV or finite-depth search.

### Evidence eligibility

Use the same gate for standard, repeat, alternative and root-constrained comparisons. An engine line must reach the requested depth, carry an exact CP or mate score and native WDL with valid counts, and have a nonempty legal PV. For a forced search the PV must begin with the requested move. Read bound, score and WDL from the same scored UCI message. Keep lower/upper direction in the stored perspective, reversing it on sign inversion. When alternatives are compared at a common depth, each contributing line must independently pass the gate. Shortfall, bounds, missing WDL or invalid PV are retained for audit and excluded from reference agreement. Report the resulting denominators so exclusions cannot masquerade as agreement.

For a board-proven terminal condition, keep the exact outcome independently of engine depth. Checkmate records the winning color and zero plies to mate. A draw records its terminal reason. An aborted game or a published result without a terminal board does not substitute for an engine score. Use `Board.turn` from the reconstructed legal position to choose mover perspective, including setups with Black to move.

Repeated comparisons must use matched positions, the same engine and effective options, and equivalent reset conditions. Report disagreements separately within a depth and against a bounded deeper reference. Hold out entire games and players from method development. A stratified sample intentionally enriched for problems can measure agreement on sampled positions but cannot estimate production prevalence.


For persisted analysis, compare matching requested depth, time, node and MultiPV limits and matching effective configuration within a run. At equal time or node limits with no fixed depth, require the same attained depth. An exact adjacent terminal outcome needs no synthetic search settings. A verified played-move comparison records both the unrestricted reference and the constrained played-move search at the same legal root. Eligible MultiPV requires every expected distinct scored root, capped by the legal move count or one constrained root. Preserve shorter results as incomplete. Processing completion, coverage and analytical eligibility are separate fields in repository results.

## Move classification

| Proposed band | Expected-score loss | CP fallback candidate when WDL unavailable |
| --- | ---: | ---: |
| Best or equivalent | < 0.02 | < 20 |
| Good | 0.02–<0.05 | 20–49 |
| Inaccuracy | 0.05–<0.10 | 50–99 |
| Mistake | 0.10–<0.20 | 100–199 |
| Blunder | ≥0.20 | ≥200 |

Label Best when the searched best move was played and evidence is coherent, or Equivalent when a same-root search corroborates the smallest band. Treat CP fallback bands as review candidates only. CP can highlight WDL saturation, sign reversals and disagreement around equality. A 200 CP change in a won or lost position need not change its practical class. Record before state as winning (≥0.80), losing (≤0.20), or in contention. In already lost positions report deterioration and defensive chances without inflating the severity on CP alone. Winning-to-winning changes receive a conversion flag only where corroborated by WDL or a mate transition.

Treat giving up a verified forced win, permitting a new forced loss, or reversing a mate sign as discrete events. A shorter mate within the same outcome changes urgency and can trigger review without an automatic severity change. Confirm transitions with same-root analysis and legal lines, including a terminal outcome where applicable. Insufficient evidence leaves the classification unresolved. Numerical signals alone establish no motif, cognitive cause or psychological explanation.

## Critical candidates and verification

| Candidate | Proposed trigger in mover perspective |
| --- | --- |
| Significant mistake | Expected loss ≥0.10 or new forced loss |
| Missed opportunity | Best expectation ≥0.65 and loss ≥0.10, or forced win abandoned |
| Lost advantage | Before ≥0.80 and played <0.70 |
| Defensive opportunity | Before ≤0.50, and only one of up to five searched alternatives stays within 0.05 of best while played loses ≥0.10 |
| Forced tactical sequence | Confirmed mate or a forcing PV candidate with consecutive checks/captures/promotions and a ≥0.10 gap to a verified alternative |
| Competitive alternatives | At least two MultiPV lines within 0.03 of best at common attained depth, with comparable exact WDL |
| Unstable | Band changes, mate sign/presence changes, expected score shifts ≥0.05, or best move changes with an unresolved alternative gap |

**Approved for experimental v1.** Screen depth 18 MultiPV 1 evidence. Use one candidate per ply and retain its screening signals. Order candidates by mate transition, then significant loss, then other substantive signals, then uncertainty. Within each tier prefer the user's moves, larger losses or swings, and diversity of phases among equal-priority candidates, with ties by ply. Group an uncertainty-only successor with a selected mate candidate only when both played moves follow that earlier principal variation. Preserve the successor with an explicit grouping outcome. For defensive screening, consider loss of at least 0.10 from any Before expectation at or below 0.50, including the already-losing band. An apparent successful defense can also enter screening when the best move was played with loss below 0.02 and the Before expectation exceeds 0.05, leaving room for the required alternative gap. Confirm defenses with eligible alternative evidence.

Search unrestricted and forced at depth 22 from the same legal root. Attempt depth 24 only for material disagreements with screening or alternative evidence, including a classification change, a mate discrepancy, or an expected-score difference of at least 0.05. If the deeper pair still materially disagrees with depth 22 or the evidence is incomplete, report an unresolved outcome. An eligible comparison can revise a move classification even if it rejects the critical-position flag. Preserve the preliminary record and every attempted search.

Allow at most 12 candidates including 4 uncertainty-only candidates in each consecutive 80-ply block, and 24 candidates across the game. Allow up to 4 MultiPV 3 checks and 2 MultiPV 5 escalations per started 80-ply block, subject to the same active-search budget. Cap MultiPV at the number of legal moves. Require complete, distinct, eligible lines at a common attained depth for alternative claims. Describe a single defense within the searched sample and record full legal-root coverage when available. Reserve five seconds durably before each search under the 180-second game cap. Release the unused portion on settlement using monotonic elapsed milliseconds rounded up. Charge the full reservation when a crash prevents measurement. Retry the uncommitted search with its original settings when another five-second reservation fits. A retry uses the same logical MultiPV check. Report exclusions, incomplete evidence and unresolved candidates explicitly. A finite reference comparison measures experimental agreement.

## Game phase and clocks

Proposed phase policy v1 uses Before. Sum non-pawn material for both sides with queen 4, rook 2, bishop and knight 1. Endgame when total ≤8, or queens are absent and total ≤12. Otherwise Opening when both queens remain, each side has at least three minor pieces of its own color on its original minor-piece home squares, there have been no promotions, and at least 12 queens, rooks, bishops and knights remain in total. Middlegame otherwise. Evaluate from position and history; phases can change after promotion, and the rule is descriptive rather than strategic.

Preserve each observed clock value, source, move association, units, precision and applicable time control. Derive time spent as previous same-player post-move time plus earned increment and any known stage credit minus current post-move time. Use initial time for the first move only when known. Apply the formula only where the provider's clock convention, increment and stage transition are documented. Delay, disconnects, lag, corrections, missing same-player samples or impossible negative values invalidate per-move thinking time. Preserve raw readings and the reason. Do not interpolate missing clocks. Handle rounding deviations within source resolution as an interval containing zero.

## Reuse and statistical comparison

Exact identity includes engine version and executable SHA-256, network/tablebase identities if enabled, effective options affecting search (including Threads/Hash), reset protocol, limits, MultiPV and any forced moves, variant, starting position and full legal move prefix, and methodology/evaluation/classification versions. Include full counters and repetition context. Identical FEN can mask repetition history and does not establish exact reuse. Only completed eligible outcomes are reusable. Search can vary even with the same identity, especially with several threads. Stored evidence reuse means reusing the measured outcome.

Stage 09.3.6.3 looks up native Stockfish observations from completed runs using the indexed v2 digest. The production protocol identifies the `ucinewgame` reset and distinguishes the standard search deadline from the critical hard deadline. The executable SHA-256 covers the embedded NNUE networks. Native WDL uses the frozen UCI configuration with tablebases disabled. Earlier digests lack an explicit protocol and stay outside reuse. Each hit retains the original scores, lines, depth, timing and original game/run/position IDs. Automatic terminal results are derived from the receiving game's rules and history.

The receiving run applies its own move context and candidate decisions. A critical hit charges the original measured duration to the experimental v1 budget so reuse cannot add policy work. Misses execute the existing engine path. Explicit fresh analysis bypasses the lookup.

Comparability uses compatible engine/WDL model, policy versions, attained depth bands, MultiPV and resource/search protocol. Stratify by color, phase and position state and preserve denominators and missingness. Keep time-limited searches and different engine versions separate until validated on shared positions. Statistical compatibility never grants exact reuse. Threshold validation, a rated matched cohort, phase/clock provider validation and queue/checkpoint details remain **TBD** for their respective approved stages.
