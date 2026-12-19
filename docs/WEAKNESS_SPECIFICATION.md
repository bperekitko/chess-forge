# Weakness Detection Methodology — 09.6.1 and 09.6.3a

## Scope and status

**Approved** — The user accepted the 09.6.1 methodology specification and authorized 09.6.2. The [09.6 delivery sequence](ROADMAP.md#stage-096-breakdown--approved-sequence), eight diagnostic categories and methodology principles below extend the [Game Analyzer functional concept](GAME_ANALYZER.md#weakness-detector--approved-functional-concept). The [Performance specification](PERFORMANCE_SPECIFICATION.md) governs reuse of its existing measurements and evidence gates.

**Approved** — Apply the [09.6.2 operational rules](WEAKNESS_VALIDATION_REPORT.md#decisions-for-approval-before-0963) to 09.6.3b observation, descriptive reporting and qualitative review-candidate selection. Diagnostic ranking thresholds remain experimental.

**TBD** — Calibrated classification and priority boundaries, supported automation by category, physical persistence and deduplication rules, and the detailed lifecycle of reviews after reanalysis or rule changes. The [roadmap](ROADMAP.md#stage-0963-proposed-implementation-sequence) records the proposed follow-on work.

## Diagnostic interpretation — Approved

Record what happened at the board or on the clock, the engine measurement or heuristic that supports the observation, and any inferred cause separately. A verified engine error establishes an analytical finding at a position. A cognitive explanation requires additional evidence, and calculation and strategy diagnoses always require qualitative verification. Keep diagnostic recommendations independent of competency, rating and XP. Missing evidence does not establish competence.

| State | Meaning |
| --- | --- |
| Confirmed | The user verifies an adequately supported diagnosis after inspecting the relevant evidence. Confirmation requires a supported independent validation. For calculation and strategy, review must substantiate the specific proposed explanation. |
| Probable | Repeated compatible observations support a diagnosis with reasonable confidence, pending user verification. |
| Suspected | An interpretable signal supports a hypothesis, with limited corroboration, plausible alternatives or unresolved contradictions. |
| Insufficient evidence | Eligibility, support or evidence quality is inadequate to assess the proposed pattern. Report the reason and any available descriptive counts. |

A review records agreement, disagreement or uncertainty with its supporting positions and rationale. Keep disconfirming examples visible. User agreement alone cannot supply absent evidence. Bind confirmation to the reviewed diagnosis, scope, methodology and evidence revision. Preserve prior decisions when source evidence changes and require independent validation and user verification for a revised confirmation.

## Evidence-Based Training Hypotheses — Approved methodology

The diagnostic progression is **Observation → Pattern → Training Hypothesis → Validated Training Need**. These stages describe the type of conclusion. The four diagnostic confidence states above apply independently of priority and intervention effectiveness.

| Stage | Meaning |
| --- | --- |
| Observation | A traceable board, clock, game outcome, review or provider finding with its measurement basis and scope. |
| Pattern | Recurring compatible observations with eligible successes, counterexamples and coverage identified. Overlapping observations contribute once to the same inference. |
| Training Hypothesis | A testable explanation or skill gap for a pattern, with competing explanations and an actionable training target where supported. |
| Validated Training Need | A specific training need supported by the documented diagnostic criteria and user verification. Calculation and strategy still require qualitative verification. |

### Evidence and persistent records

Preserve source identity and provenance, methodology and version where known, units and denominators, cohort and period, sample sizes, and limitations. Keep observations, heuristics and inferred explanations distinguishable. Record contradictory evidence and known gaps with reasons, including unknown outcomes or unavailable definitions. Preserve source-specific results and count shared evidence only once toward the same inference. When independence or comparability is unknown, withhold pooled estimates and independent corroboration credit.

Each persisted hypothesis has a stable identity, category, statement, supporting evidence, counterevidence, alternatives, confidence, priority, diagnostic validation, intervention, intervention effectiveness and history. Evidence links and history must let a reviewer recover which findings and criteria informed a decision. A pattern may support competing hypotheses that share evidence. Deduplicate equivalent hypotheses and repeated evidence without erasing distinct explanations, contradictory findings or earlier decisions. Stage 09.6.3c defines these persistence rules in the [decision record](DECISIONS.md#stage-0963c--hypothesis-persistence).

### Diagnostic validation and intervention review

Define measurable diagnostic criteria, including the target behavior, eligible opportunities, expected result and evidence required for review. Test on independent positions held out from hypothesis formation and practice, guarding against repeated positions and overlap through the same games. Compare samples with compatible opportunity definitions, units, cohorts and analysis settings. Record sample size, uncertainty, contrary results and limited coverage. Preserve user review and reasoning. Category-specific criteria, independent-sample protocols and thresholds remain **TBD**.

A probable hypothesis may support a user-approved experimental intervention while its diagnostic validation is pending. Record the intervention objective, method, resource, dose, success criteria and review. Dose describes the practice amount and conditions. Detailed scheduling is deferred to v0.3. Keep the diagnostic decision separate from the effectiveness review. Evaluate effectiveness against comparable baseline and follow-up evidence, including performance on unfamiliar positions. Improvement on practice tasks is an intermediate outcome. Transfer to comparable real games is the ultimate outcome, and lack of comparable real-game evidence leaves transfer unverified.

### Stage 09.6.3d — Diagnostic Validation and Intervention Review

**Approved** scope. `DiagnosticReviewStore` implements the local review workflow.

1. For a diagnostic protocol, record the target behavior, eligible opportunity,
   measurement unit, required evidence, sampling method, limitations and practice
   exposure. Freeze the test roster before submitting results. A cohort comparison
   requires the same declared population, opportunity, unit, analysis settings and
   matching rules on both arms. Record evidence or an unknown reason for each
   reported sample. Unsubmitted measurements also contribute to missingness.
2. Choose a direction and separate support and rejection boundaries for the test
   mean or the test-minus-reference mean. Declare a minimum known count and
   fraction and, where needed, a minimum number of distinct contributing games
   per arm. Coverage failure produces an inconclusive result. Record each arm's
   eligible, known and distinct-game counts, mean and the resulting difference
   where available. The interval between the boundaries is inconclusive.
3. Review the measurements, formative counterevidence and competing explanations
   against their pinned revisions. A result becomes supported when it meets the
   criterion and the user agrees, or rejected when the rejection criterion is
   met and the user disagrees. Conflicting signals and uncertainty are
   inconclusive. Calculation and strategy require a qualitative conclusion with
   independent test-position citations and a rationale. A new review must use a
   new protocol record. Confirmation remains an explicit hypothesis write.
4. A probable hypothesis with no current decisive validation can have a
   user-approved experimental intervention. Record objective, method, resource
   reference, dose, success criteria, conditions and baseline rosters. Capture
   delivered dose, follow-up measurements on unfamiliar positions and the
   separate real-game baseline and transfer measurements. Use dated local games
   in strictly ordered transfer cohorts. Effectiveness requires comparable,
   sufficient practice and real-game evidence and satisfied review conditions.
   The real-game result and user review establish effective, ineffective or
   inconclusive. Practice gains remain visible when transfer is unverified.
   Reviews leave hypothesis confidence and priority unchanged.

Integrity checks compare canonical pre-move positions, ignoring move counters,
and track canonical game IDs and available game-content identities. They flag
repeated positions, shared games across arms, links to formative evidence or
declared practice, and sources that have changed, disappeared or been excluded.
Known formative positions from earlier revisions remain in the leakage check.
Observation-backed evidence carries the full contributing window roster and its
source revisions. Those games are ineligible as holdouts even when only one game
was linked directly to the hypothesis. Position matching uses the directly
linked formative positions and the declared practice inventory.
Unrecoverable formative or practice positions withhold independent credit.
Historical outcomes remain stored after source changes. The
[data model](DATA_MODEL.md#stage-0963d--diagnostic-validation-and-intervention-review)
defines persistence.

**TBD** — Category-specific metrics, defensible thresholds and coverage floors,
sample representativeness, inter-reviewer agreement, causal attribution and
uncertainty estimates for clustered game data. The implementation uses explicitly
configured descriptive means and coverage checks. It relies on authored
provenance, exposure disclosures, declared cohort matching and claimed review
conditions. It detects exact board overlap and known game overlap. Near-duplicate
positions, undeclared prior exposure, differences in cohort composition and
concurrent practice still require reviewer judgment. Multiple samples from one
game contribute to opportunity counts with a separate distinct-game count.
Retrospective selection of intervention follow-up or transfer games can bias
findings. Scheduling remains deferred to v0.3.

### Stage 09.6.3e — Continuous Evidence Updates and Priority Proposals

**Approved** scope. The local refresh worker starts with the app and checks the
committed analytics revision ledger every five seconds. Analysis completion,
reanalysis, changes to diagnostic eligibility and game deletion use the same
ledger. It groups eligible games by compatible Performance cohort and retains
any explicitly tracked cohort and period filters. Changed scope signatures
enqueue recomputation on the next pass. Results from a conflicting source
transaction are retried. The worker remains recoverable from the latest stored
scope signatures after a restart or restore.

Each refresh snapshot preserves scope provenance, versioned metrics and factual
observations, plus support, counterexamples and exact board witnesses for the two
objective mate rules. Snapshot differences show added, changed, contradictory,
stale and unavailable facts. The comparison treats a reversal at the same board
and decision as contradictory. Earlier snapshots, authored hypothesis revisions,
reviews and validation outcomes remain available. Arbitrary authored hypotheses
can look up factual observations by linked game and ply. The authored evidence
role and the currently observed measurement remain distinct.

Only missed mate in one and allowing avoidable mate in one qualify for automatic
objective creation or revision candidates in this stage. Their stable identities
use tactical awareness, canonical observation filters and the exact rule.
Candidate evidence can be supplied to an explicit hypothesis write. Lack of
coverage leaves a review item. Calculation, strategy and other causal
interpretations require separate authored evidence. Refresh leaves all existing
diagnostic confidence and approval decisions intact.

Priority review uses the exact hypothesis revision and, when matched by identity,
an observation snapshot. It carries frequency, severity, diagnostic confidence
and its current confirmation basis, trainability, counterevidence, shared support
and limitations. Descriptive trend requires comparable explicit periods,
supported denominators, disjoint game rosters and a directional separation of
the existing missing-outcome bounds. These bounds cannot establish statistical
significance. Frequency and severity retain their own units. Shared game/ply
support and ambiguous game-level overlap receive no independent corroboration
credit. No pooled rank is calculated.

Active priorities start empty. A reviewer can propose activation, modification
or retirement with a rationale. Levels remain unassigned for automatic review
candidates. Manual proposals record a requested level and can proceed with
disclosed limitations only after an affirmative review. Disagreement records
rejection, including for stale proposals. The approval transaction checks the
global approval generation, hypothesis revision, current validation and overlap
state, analytics revision and linked snapshot. Three global slots allow an empty
set and prevent a fourth activation. Reviews leave intervention effectiveness
independent.

**TBD** — Category-specific priority boundaries and attribution precedence,
equivalence beyond exact game/ply or ambiguous game-level overlaps, matching
cohort composition across periods, and calibrated uncertainty. Explicitly
tracked periods are fixed until another scope is supplied. Analytics changes in
another cohort can conservatively stale a pending priority proposal.

## Measurement and prioritization

**Approved** — Evaluate frequency (how often the error occurs per eligible opportunity), severity (impact when it occurs), confidence (support, consistency and evidence quality), trainability (whether an actionable exercise or practice target follows), and trend (change across comparable supported samples). Use high, medium and low training priorities. Allow zero to three active priorities across categories, each requiring user approval. Keep the reasons and evidence visible, with unresolved trade-offs available for review. Arbitrary composite scores, forced quotas and unvalidated cross-category rankings are excluded.

**Approved** — Diagnostic cost = error frequency per eligible opportunity × mean error severity. For a single defined metric, let N be eligible opportunities with known outcomes and M the counted errors among them. Frequency is M/N, and mean severity is the sum of severity over those M errors divided by M. Both factors refer to the same attributed error set. For N > 0 and M = 0, cost is zero and mean error severity is unavailable. For N = 0, cost is unavailable. Report known opportunities with unknown outcomes separately.

**Proposed** — For move metrics, begin with player-relative standard expected-score loss in percentage points on eligible errors. Keep same-root loss in a separate verification view. For game-based metrics, validate binary failure severity as a descriptive baseline. Its cost is a failure rate per opportunity game. Withhold cost when a defensible severity definition or complete severity observations for counted errors are unavailable. A per-decision expectation loss and a per-game failure rate have different units and denominators. Compare costs only within equivalent definitions, opportunity units, severity scales and compatible cohorts until a common basis is validated.

**Proposed** — Start with the [Performance support floors](PERFORMANCE_SPECIFICATION.md#uncertainty-and-historical-interpretation) of 20 distinct contributing games and 100 eligible decisions for move-based metrics, and 20 distinct opportunity games with known outcomes for game-based metrics. Apply the relevant floor per metric, stratum, trend window and contrasted band. Floors establish minimum quantitative support, with recurrence, missingness and corroboration evaluated separately. Compare adjacent nonoverlapping equal-length windows with compatible evidence and comparable composition. Use game-cluster uncertainty and session-block sensitivity. Report uncertain direction where support or stability is inadequate.

**Proposed** — Consider supported probable or confirmed patterns with a specific training action for primary priorities. Reserve high priority for recurring, consequential and actionable patterns with strong evidence. Use medium for supported actionable patterns with less impact or weaker corroboration, and low for supported patterns with limited current training value. Keep suspected items as review candidates and show insufficient evidence as a coverage state. Use trend as context and cost as input only where comparable. Test priority boundaries, tie handling and selection stability in 09.6.2. Leave unresolved cross-category ordering for user review during validation.

## Evidence and overlapping errors

**Approved** — Count shared errors once in combined evidence and priority selection. Preserve secondary labels and related observations so the user can inspect overlapping patterns.

**Proposed** — Reuse diagnostic inclusion, confirmed player color, legal replay, canonical game deduplication, compatible completed-run selection and evidence eligibility from [Performance](PERFORMANCE_SPECIFICATION.md#population-and-evidence). Keep preliminary standard measurements and selectively verified evidence separate. Unknown triggers, missing outcomes and unresolved verification have explicit counts and reasons. Retain cohort filters, scope, cutoff, versions, game/run IDs, ply or episode anchor, contributing observations and line ranks, raw clock or result references, and review provenance. Link findings to the selected run and position in the Game Viewer.

Identify each move event by canonical game and player ply with the selected run as provenance. Identify each game outcome by canonical game and episode type. Link episode outcomes to contributing move events only when evidence supports the connection. Preserve category-specific descriptive rates and original opportunity denominators. For cross-category priority selection, group linked evidence from the same error and credit it once to a primary training target. For example, an opening move that hangs material can illustrate opening context and tactical awareness while contributing one actionable error. A failed conversion linked to that move remains a descriptive episode outcome and supplies no additional independent weight for the same loss. Unresolved attribution retains its evidence with shared weight withheld. Specific attribution precedence is **TBD** pending validation.

## External diagnostic evidence — Proposed

Aimchess Full Report and Statistics may provide supplementary context for reviewing training priorities. Retain the source, requested period, returned metadata, and capture time for each observation. The sources can disagree even for the same requested period. Calculation methods and historical windows are **TBD**, so provider values cannot establish equivalent ChessForge measurements, independent evidence from overlapping windows, or mastery changes. Home completion, exercise counts and weekly goals describe training activity only. They provide no basis for inferring duration, accuracy or diagnostic priority. [Aimchess PoC](AIMCHESS_INTEGRATION_POC.md)

Lichess continuation tags may help locate review evidence or training resources. A tag alone supplies no decision-level error or opportunity denominator. Keep solver, root, motif location, consequence and unavailable coverage explicit in any proposed reuse. The licensing and production authorization gates remain open. [Lichess classifier PoC](LICHESS_CLASSIFIER_POC.md#recommendation)

## Category definitions and validation — Proposed

A decision is eligible when its opportunity can be established and the relevant outcome can be assessed under the stated evidence gate. Count assessable successes as well as errors. Use the existing Performance significant loss screen (L ≥ 0.10) and versioned Mistake/Blunder labels as separate candidate screens for move quality where applicable. These screens measure impact and are not category labels.

| Category | Observable pattern and eligible opportunities | Required evidence and proposed validation |
| --- | --- | --- |
| Tactical awareness | Missed immediately available tactics or moves allowing a concrete short refutation. Count player decisions with a demonstrable tactical opportunity or threat, discoverable from the pre-move position independently of whether the player erred. Keep missed tactics and allowed threats as separate strata. | Use legal replay, a stored PV or same-root lines and a concrete material or mate consequence. Review sampled played and unplayed responses, including decisive moves without a tactic and eligible opportunities handled correctly. Partial PV coverage can substantiate individual motifs while leaving prevalence and opportunity recall unknown. Reliable automated motif and opportunity coverage remain unvalidated. |
| Calculation | A concrete continuation warrants review when candidate lines diverge at a consequential reply. Candidate opportunities are decisions in a declared, eligible stored alternative-search tier with distinct legal roots and reviewable continuations, including accurately played decisions. | Compare stored lines and played continuation. Require qualitative review of the player's considered moves, replies and evaluation through recall or a user-verified replay exercise. Review misleading single-line examples and cases of overlooked threats or mistaken evaluation. MultiPV is targeted, and stored analysis alone cannot reliably automate a calculation diagnosis or measure its population frequency. |
| Openings | Repeated early deterioration in a recurring opening position or branch. Count eligible player decisions within the initial contiguous Opening phase of standard-start games, stratified by color and replayed position or branch. Separately count opportunity games with known first-error status using the Performance prefix rule. | Use the Before phase, legal move order, compatible loss and eligible first-error evidence. Check transpositions, phase transitions, truncated coverage and tactical overlap. Quality and recurrence can be measured descriptively. Preparation gaps and opening knowledge require review and have no stored ground truth. |
| Strategy | Repeated decisions that worsen a reviewable positional feature or pursue an ineffective plan in comparable positions. Candidate opportunities are reviewed middlegame decisions where a named positional feature is present and plausible alternatives can be assessed, including decisions that handle the feature well. | Use board and legal line evidence, review the feature, plausible plans and subsequent play, and ask the user to verify the interpretation. Compare independent annotations and include tactical counterexamples. Stored evaluations and short lines supply review leads. Reliable automation of strategic opportunities or causes remains unsupported. |
| Endgames | Recurring deterioration in a material configuration during the Endgame phase. Count eligible player decisions grouped by the Before material tuple or the approved descriptive grouping. | Use phase, material, compatible standard pairs and board-proven outcomes where available. Hand-check phase crossings, mate and rule draws, group sensitivity and overlap with conversion or tactics. Sparse exact strata and absent endgame technique labels limit specific diagnoses. |
| Time management | Repeated recorded clock-use patterns associated with errors, or confirmed losses on time. Count eligible archive 10+0 decisions with usable clocks and evaluation pairs in comparable clock bands, matched by phase and Before state. Use the separate eligible completed-game denominator for time forfeits. | Use archived raw and canonical clocks, lexical envelopes, loss and source termination. Audit band ambiguity, common support and missing clocks. Compare rapid and intermediate first and keep pressure or prolonged comparisons gated. Test forfeits separately. Associations do not establish rushing, indecision or decision quality attributable to clock use. |
| Advantage conversion | Repeated nonconversion after a winning advantage. Count one game at the first qualifying player Before position B ≥ 0.80 with a proven prefix and known final outcome. Draws and losses are nonconversions. | Use the anchor, result, termination and traceable post-anchor loss examples. Review missing prefixes and terminal versus administrative or time outcomes. Check sensitivity to excluding documented non-board results and to attribution of linked errors. Result alone does not identify a conversion technique deficit. |
| Defensive play | Repeated costly defensive decisions in clearly worse positions. Count eligible player decisions with B ≤ 0.20 and known move quality. Separately describe first-episode recovery (later E ≥ 0.50) among triggered games with known recovery status. | Use compatible Before/After pairs, recovery crossings and the mover at each crossing. Review whether a meaningful defense existed, using eligible stored alternatives when available. Check gaps, irretrievable positions, limited WDL headroom and opponent-driven recoveries. Reliable automation of missed practical defenses depends on better opportunity evidence. |

## Validation plan for 09.6.2 — Proposed

1. Freeze read-only manifests from existing stored analysis. Inventory imported, included, analyzed, eligible, unknown and excluded games and opportunities, with gaps by category, phase, profile, color, setting and clock support. Freeze development and later game-level holdout samples before tuning. Hold out players where available. Restrict conclusions from single-player data to that corpus. Keep targeted verification examples separate from prevalence samples.
2. Independently audit fixtures and sample eligible successes, errors, borderline decisions, contradictions and unresolved cases within each category. Check exact opportunity and error counts, severity and cost within declared rounding, evidence links and deterministic replay. Include duplicates, stale or incomplete runs, missing evaluations or clocks, an isolated severe error, overlapping categories and shared episode anchors. Review calculation and strategy with qualitative player evidence when available. Record reviewer agreement and disagreements, and defer category claims where reference judgments or user verification are unavailable.
3. On development data, vary loss and opportunity thresholds, support floors, groupings, attribution and candidate ranking. Compare move-weighted and game-weighted estimates, game-cluster and session-block uncertainty, and missing-outcome sensitivity. Report coverage, agreement with adjudicated examples, changes in priority and top-three stability. Test severity scales within equivalent units before proposing any cross-category comparison. Freeze candidate rules for the holdout and report failures and unsupported categories alongside successes.
4. Deliver a report with reproducible manifests, coverage and exclusions, category-level agreement and limitations, overlap audits, sensitivity and holdout results, and decisions proposed for approval before detection implementation. Use stored evidence and controlled fixtures. Record any need for additional analysis or review evidence for separate authorization.

Known starting gaps include sparse exact endgame strata and historical windows, targeted same-root verification, partial-root MultiPV, and archive clock and control restrictions. The [Performance refresh](PERFORMANCE_REFRESH_REPORT.md) documents the measured coverage. Tactical opportunity recall, practical defensive alternatives and the player's reasoning are not established by those records. Calculation and strategy require qualitative verification even where the stored lines support a review candidate.


## Evidence & Observation Engine — 09.6.3b

`backend.modules.weakness.engine.observation_report(database, filters)` returns a local read-only report. Call it with `PerformanceFilters`, selecting a cohort and analysis profile when the input is ambiguous. A time-only profile requires its compatible attained-depth tier. The read uses a single SQLite snapshot. The report carries the contract version, filter and half-open period, selected cohort and profile identity, source and run provenance, methodology, units and exclusions. Compare mode returns separate periods.

Each window contains these records.

- `evidence[game_id].moves[ply]` is the canonical player decision. Its labels preserve each metric outcome, including a known success or a missing measurement. The move links to the viewer and carries legal board witnesses, analysis position references, standard loss and separate same-root verification where available. Root and continuation ranks resolve to the selected run. The game record retains source result and termination, clock source and per-move raw/canonical clock endpoints, and the compatible position trace. The trace uses board position indexes, so a decision at ply N has its Before board at index N−1.
- `observations[metric]` references decisions by game and ply or records a game outcome with an episode anchor where available. Conversion starts at the first proven qualifying Before position, including wins, draws and losses, and reports ending sensitivity separately. Post-anchor crossings are chronology links. Recovery retains the first observed crossing, mover and intervening gaps. A missing earlier Before can leave the trigger unknown, separately from a triggered episode with an unknown outcome.
- `metrics` and `strata` retain successes, errors, known denominators, unknown outcomes and distinct contributing and error games. Rates, comparable severity and cost require 20 contributing games and 100 assessed decisions, or 20 known opportunity games for game metrics. Smaller strata remain inspectable. Opening strata use color and the legal Before position. Endgame strata retain the exact material tuple and descriptive grouping.
- `rapid_intermediate` and its phase breakdown reuse the archive clock eligibility and common phase × Before-state support with per-band floors. Recorded forfeits have a separate game denominator. Adjusted differences are observational and may reflect move difficulty, familiarity and selection.
- `review_candidates` includes failed conversion episodes and calculation and strategy positions for qualitative review. Calculation uses compatible depth-22 three-root searches with reviewable replies, retaining partial-root coverage. Strategy uses middlegame positions with eligible pairs, including counterexamples to the loss screen. The player's considered moves, replies or plan and competing explanations require review.

The 10 pp standard screen describes loss of expected score. An exact missed mate can carry zero standard loss, and exact board observations are available for legal games without a completed run. Board-only errors with unavailable standard loss leave severity incomplete. Move percentages and game outcomes have separate denominators and are incomparable as priority scores.

See the [archive comparison](WEAKNESS_VALIDATION_REPORT.md#0963b-comparison) for empirical coverage and limitations. Practical defensive opportunities, broad tactic recall, opening preparation, specific endgame technique, cognitive causes and training transfer remain unvalidated. Lichess production reuse still requires the licensing and authorization gates, and Aimchess production automation still requires permission. The user accepted this stage after CI Quality passed on `7f728c2`.
