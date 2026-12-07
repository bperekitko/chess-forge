# ChessForge v0.2.0 — Game Intelligence

## Status and Scope

**Approved** records explicit user direction or existing approved requirements. **Proposed** marks candidate deliverables or acceptance criteria that require approval. **TBD** marks an unresolved decision. Stage 09.0 authorizes specification work. The approved stage sequence does not authorize implementation of 09.1–09.9 or constitute acceptance of the release. See [D-047](DECISIONS.md#d-047--game-intelligence-release-boundaries-and-sequence) and the [roadmap](ROADMAP.md#stage-09-implementation-breakdown--approved-sequence).

### Release objectives — Approved

Use the player's own completed games to show how they play, where they repeatedly lose opportunities, and which positions are worth reviewing. Provide evidence from the original games so the user can verify recommendations before acting on them.

- Import games from local PGN files, including over-the-board games, and synchronize public Chess.com and Lichess games. Store imported games locally.
- Analyze games with local Stockfish over UCI and make the source moves, evaluations and relevant variations explorable.
- Provide performance and time analytics, evidence-backed weakness detection, verified training position extraction and diagnostic reports.
- Defer the Personal Puzzle Bank, interactive position training, spaced repetition and automatic training position assignment to **v0.3.0**. v0.2.0 extraction ends at verified positions with source evidence available for inspection and diagnostic export. The board used to inspect game evidence belongs to Game Intelligence. Solving, scoring and scheduling practice belong to Personal Practice.
- Preserve the released [Training Foundation](MVP.md). XP progression, achievements, challenges, competency assessment, Skill Tree, adaptive planning, and expanded library functionality are outside the approved v0.2.0 scope.

### Product and system constraints — Approved

| Product principle | Application in Game Intelligence |
| --- | --- |
| Zero Decision Fatigue | Keep the current daily training flow available while games are imported or analyzed. Diagnostics stay outside onboarding. Use each user's own setup and retain the optional campaign. |
| Consistency Over Intensity | Game time stays separate from training time. Analysis creates no new training obligation, changes no duration budget and does not alter rest-day or streak rules. |
| Evidence-Based Training | Trace aggregate findings, priorities and extracted positions to the source move, game and relevant analysis. Distinguish engine output, heuristics and hypotheses. Represent missing data explicitly and qualify findings when evidence is insufficient. |
| Mastery Over XP | Keep diagnostic priority, rating, demonstrated competence and XP independent. Game analysis neither awards training credit nor changes mastery. |
| Own Your Data | Store records locally and keep local PGN import, analysis with an installed engine, browsing, reporting, and backup/restore available offline. Use the network for public-source synchronization, engine acquisition or update, and other existing online operations. Sharing a diagnostic export is the user's choice. |

Preserve single-user loopback access, local SQLite and incremental migrations in the approved modular monolith. Preserve plans and exercise snapshots, training history, active and interrupted sessions, calendar, streaks, the Library, and versioned JSON plan import with explicit approval. Updates and restores retain the existing backup and verification safeguards. Select exact dependency versions only after compatibility and licensing review. Use the [approved architecture](ARCHITECTURE.md), [conceptual data model](DATA_MODEL.md), [backup procedures](BACKUP_RECOVERY.md), and [testing strategy](TESTING.md).

### Design references and interpretation

[Game Analyzer Design](GAME_ANALYZER.md) and [GA-01–GA-11](REQUIREMENTS.md#game-analyzer-requirements--approved) define the approved functional and analytical behavior. Their end-to-end extraction and practice design spans releases as specified above. The existing [Skill Tree](SKILL_TREE.md) and [Training Planner](TRAINING_PLANNER.md) describe future integration concepts. Diagnostic export may support the existing user-mediated ChatGPT workflow. Reports and positions do not alter plans, schedule practice, or bypass the existing plan approval process.

Use the Analysis navigation entry and its Overview, Games, Performance, Weaknesses and Reports areas specified in [UX/UI Design](UX_UI.md#analysis-workspace--approved). Keep existing training workspaces available, hide unavailable modules and metrics, and follow [Dark Forge](DESIGN_SYSTEM.md) and its WCAG 2.2 AA requirements. Inspect approved mockups before any UI implementation stage. Routes, placement alongside the delivered Calendar entry, detailed layouts, and mockup approval are TBD.

## Implementation stages

The order and stage names are **Approved**. Dependencies below identify prerequisite outputs and applicable designs within that sequence. Deliverables describe the proposed stage allocation for the approved release capabilities. Acceptance criteria are **Proposed** and should be confirmed before implementing the affected behavior. No product defaults, analytical thresholds, formats beyond the approved format list, or physical schemas are selected here.

### 09.0 — Scope & Specification

- **Objective** — Translate the approved release boundaries and stage order into a release-specific specification.
- **Dependencies** — Released v0.1.0, the user's Stage 09.0 brief and the approved product, Game Analyzer, UX, architecture and test designs.
- **Proposed deliverables** — This specification, updated roadmap and decision register, and an inventory of decisions for later approval.
- **Exclusions** — Application code, dependency changes, engine installation, schema changes, implementation approval and release acceptance.
- **Proposed acceptance** — The three records agree on release order and scope, every stage has dependencies and an acceptance proposal, references resolve, and criteria and unresolved decisions are distinguishable from approved requirements.

### 09.1 — Game Database & Import

- **Objective** — Establish an offline-readable local corpus with reliable source identity and repeatable imports.
- **Dependencies** — 09.0 and approved import identity, synchronization and migration behavior. Verify current public integration contracts before implementation.
- **Proposed deliverables** — PGN import including over-the-board games, public Chess.com and Lichess adapters, incremental startup/manual synchronization, configurable initial sample with the approved default of the latest 100 rated Rapid games, duplicate handling, and diagnostics inclusion state. Preserve original PGN, complete moves, available clocks, ratings, time control/increment, result/termination, date, opening/ECO, source identity and user notes. Provide the data and filters needed by Game Explorer.
- **Exclusions** — Engine analysis during import, private-source authentication, and inferred ratings, clocks or game classifications when inputs are missing.
- **Proposed acceptance** — Import representative public-source and offline PGN fixtures. Repeating an import or synchronization preserves a single logical game under the approved identity rules. Network errors, rate limits, malformed files and interrupted retries preserve committed games. An upgrade from representative v0.1.0 data preserves existing records.

### 09.2 — Engine Foundation

- **Objective** — Make local Stockfish available through the approved UCI integration.
- **Dependencies** — 09.1 in the approved sequence, the approved stack, and decisions on supported builds, engine discovery, distribution and resource controls.
- **Proposed deliverables** — Existing-engine detection, official-source acquisition when absent, update controls in Settings, CPU and memory configuration, and engine identification and diagnostics for use by 09.3.
- **Exclusions** — Remote analysis services, game-analysis queue, scoring thresholds, and any unapproved engine version, packaging mechanism or platform support claim.
- **Proposed acceptance** — Exercise detection, configuration and UCI communication with controlled fixtures and a supported real Stockfish build. Check offline analysis of a known position, unavailable and incompatible engine states, failed acquisition/update and resource limits. Confirm basic training remains usable without an engine.

### 09.3 — Analysis Pipeline

- **Objective** — Produce recoverable, versioned move and position analysis that downstream stages can interpret and reproduce.
- **Dependencies** — 09.1 corpus and move/clock provenance, 09.2 engine interface, and approved analytical and job-state rules.
- **Proposed deliverables** — Persistent background queue with pause/resume, equivalent-setting reuse and explicit reanalysis. Run standard analysis, identify critical positions, verify with deeper MultiPV and retain validated results. Track engine version and parameters, player perspective, before/after scores, best move/PV, selected MultiPV, centipawn loss, WDL, move classification, phase and available clock-derived time. WDL remains an engine-model estimate.
- **Exclusions** — Game Explorer UI, aggregate diagnostic formulas, weakness ranking, and adopting candidate profile depths as validated defaults.
- **Proposed acceptance** — Fixtures verify both playing colors, mate handling, WDL and missing values, restart and pause/resume behavior, and reuse versus explicit reanalysis. Failed, partial and incompatible runs have explicit states and cannot appear as completed comparable evidence. Background work leaves training usable.

### 09.4 — Game Explorer

- **Objective** — Let users find their games and inspect move-level evidence within Analysis.
- **Dependencies** — 09.1 local corpus and filters, 09.3 versioned results and job status, and approved Analysis mockups and interaction design.
- **Proposed deliverables** — Analysis Overview and Games views with imported/analyzed counts, queue progress and engine profile, filters for time control, rating, color, period, result and source, and per-game diagnostic exclusion. Provide a keyboard-accessible board and move list, analysis details, and stable references used by downstream evidence links.
- **Exclusions** — A practice or puzzle-solving board, other new primary workspaces, and redesign of existing training workspaces.
- **Proposed acceptance** — Users can filter games, replay moves, switch between relevant analysis states, and return from a shared evidence reference to the correct game and position. Verify empty, imported-only, queued, failed, and analyzed states as well as offline browsing, keyboard operation and responsive layouts.

### 09.5 — Performance & Time Analytics

- **Objective** — Explain competitive performance, move quality and clock use with comparable cohorts and traceable evidence.
- **Dependencies** — 09.1 metadata and eligibility, 09.3 analysis and clocks, 09.4 evidence navigation, and approved metric definitions and grouping rules.
- **Proposed deliverables** — Performance views covering centipawn loss, WDL changes, major errors, opening snapshots/errors, middlegame/endgame quality, conversion, defensive recovery, opponent-relative results and trends. Include move, phase and critical-position time, time pressure, rapid/prolonged decisions, time-quality relationships and forfeits. Visualize move-by-move clocks with significant errors marked.
- **Exclusions** — Mixing incompatible cohorts, treating final game result as move quality, and causal or psychological diagnoses based on clock or evaluation alone.
- **Proposed acceptance** — Known-game fixtures reproduce the agreed numerators, denominators and moves. Compare compatible time controls and settings, distinguish online and over-the-board games, classify phases using position/material features, and account for increments and relevant position complexity. Missing or unreliable clocks are excluded from affected calculations. Show samples and limitations, with drill-down from trends to supporting games and positions.

### 09.6 — Weakness Detection

- **Objective** — Turn repeated, evidence-backed patterns into training priorities that users can verify.
- **Dependencies** — 09.3 verified analysis, 09.4 evidence drill-down, 09.5 metrics and samples, and approved weakness, confidence and verification rules.
- **Proposed deliverables** — Weaknesses view with ranked priorities across the approved diagnostic categories, explanations, sample sizes, confidence, trend and evidence links. Provide user verification of initial recommendations.
- **Exclusions** — Inferring specific cognitive causes from engine values, automatic changes to mastery or XP, and automatic changes to training plans.
- **Proposed acceptance** — Fixtures cover recurring and isolated errors, contradictory evidence, excluded games and insufficient samples. The same eligible evidence gives reproducible priorities under the agreed method. Users can inspect the supporting positions and distinguish an unverified recommendation from a reviewed one.

### 09.7 — Training Position Extraction

- **Objective** — Surface reliable positions from the user's own games for inspection and diagnostic export.
- **Dependencies** — 09.3 deeper analysis/MultiPV and provenance, 09.4 evidence display, 09.6 weakness links, and approved verification, equivalence and ambiguity rules.
- **Proposed deliverables** — Evidence-linked extraction in approved exercise categories. Preserve original position FEN, source game and move, verified variations/evaluations and available clock data. Inspect equivalent solutions and track when human verification is required for a strategic explanation. Prioritize weakness-related evidence where supported.
- **Exclusions** — Personal Puzzle Bank, interactive exercise solving, practice attempts, scoring, spaced repetition and automatic assignment. The dedicated practice authoring and editing workflow is outside this release.
- **Proposed acceptance** — Fixtures verify legal positions and variations, more than one equivalent correct line where supported, rejection of ambiguous automatic tactics, and an explicit human-review state where strategic explanations cannot be validated. Each verified extraction opens the source evidence and is available to 09.8. Unverified candidates never appear as verified positions.

### 09.8 — Diagnostic Reports

- **Objective** — Produce reproducible, shareable reports whose findings can be traced to methods, samples and source evidence.
- **Dependencies** — 09.4 evidence navigation, 09.5 metrics, 09.6 verified recommendations, 09.7 extracted positions and approved report and interchange contracts.
- **Proposed deliverables** — Reports area for Initial Audit, Monthly Review, Campaign Review, Tournament Review and Custom Report. Include methodology, cohort and sample size, engine version/settings, limitations, historical comparisons, evidence and recommendation review. Export Markdown for optional ChatGPT sharing, JSON for structured analytical data, CSV for statistics, and PGN for games or verified positions with variations.
- **Exclusions** — Automatic external sharing, direct AI API integration, automatic scheduling, and replacement of full-data backups or the existing JSON plan import contract.
- **Proposed acceptance** — Generate a report offline from a known corpus and trace exported findings to source evidence. Check each format against its agreed contract, identify incompatible historical comparisons, handle sparse data and optional campaigns, and retain initial user review of recommendations.

### 09.9 — Stabilization & Release

- **Objective** — Verify the complete v0.2.0 workflow and protect existing installations before release.
- **Dependencies** — Delivered and reviewed 09.1–09.8, agreed platform/distribution and compatibility policies, and release authorization.
- **Proposed deliverables** — Migration, offline, engine, import, restore, accessibility and performance verification, accepted UI review, operational documentation, known limitations, and v0.2.0 release preparation.
- **Exclusions** — Personal Practice or subsequent scope, unsupported platform claims and destructive testing on the user's actual data.
- **Proposed acceptance** — Standard quality gates and relevant engine, unit, integration, component, browser and regression tests pass. Use controlled service fixtures and separate explicit public API checks. Verify upgrade and recovery with disposable v0.1.0 and v0.2.0 data, including games/evidence and previously existing plans, history and interrupted sessions. Verify offline use and that analysis does not block training under agreed resource budgets. Record verification and obtain user acceptance under the [Definition of Done](TESTING.md#testing--quality-assurance--approved).

## Decisions for approval

| Area and stage | Status | Decision |
| --- | --- | --- |
| Source and account setup (09.1) | **TBD** | How to select, confirm and change source identities, including use of the optional existing Chess.com username and how to identify the player in PGN. Decide user-visible import summaries, configuration and how much history to retrieve beyond the approved configurable initial default. Startup and manual sync remain approved. |
| Synchronization and game identity (09.1) | **TBD** | Verify API contracts, pagination, cache and rate limits. Decide cursors, retries, overlap, partial failures, provider updates, cross-source/PGN deduplication and conflicting metadata. Define the handling of unsupported variants, malformed inputs and incomplete metadata. |
| Game storage and data ownership (09.1–09.9) | **TBD** | Tables and cardinalities, source and move IDs, canonical identity/constraints, provenance and nullability, retention and intentional deletion, and effects of corrections/exclusions on derived results. Decide managed files versus database storage, full-data export coverage, migration, backward restore compatibility and archive size limits within the approved backup strategy. |
| Engine integration and distribution (09.2, 09.9) | **TBD** | Exact pinned dependencies and compatible Stockfish versions/builds, discovery and acquisition/update verification, trust and licensing requirements, supported platforms, installation method, and resource defaults/limits. |
| Engine profile depths (09.3) | **Proposed** | Quick 14, Standard 18 and Deep 24 are candidates from the approved design document's proposal. Benchmark reliability and resource use before selecting defaults. The separate diagnostic CLI's settings and thresholds do not establish production defaults. |
| Analysis and job semantics (09.3) | **TBD** | Critical positions, move classifications, WDL/centipawn handling at decision boundaries, mate transitions, comparable and equivalent analysis settings, engine fingerprints, queue and result versioning, cancellation, resumable checkpoints and retry/reanalysis policies. |
| Analysis UX (09.2, 09.4–09.8) | **TBD** | Approve navigation placement, board orientation and controls, accessible move and chart alternatives, narrow layouts, focus and status behavior, evidence links, and mockups. Decide where to show engine, sync and report states and how user verification is presented. |
| Performance and time methods (09.5) | **TBD** | Cohorts, baselines, phase classifier, metric and opportunity definitions, minimum samples, aggregation, historical comparability, increment/clock normalization, unreliable-clock handling, complexity, and thresholds for time pressure and thinking-time categories. |
| Weakness priority and review (09.6) | **Proposed / TBD** | The 0–100 priority scale is Proposed. Severity, frequency, trend, trainability and confidence formulas, sufficiency thresholds, and how verification, rejection and later reanalysis affect review state are TBD. |
| Extraction verification and handoff (09.7) | **TBD** | Define acceptable quality and line equivalence, ambiguity rules, human verification for strategic candidates, prioritization, duplicate positions, durable evidence references, and the format of a future handoff to Personal Practice. |
| Reports and evidence lifecycle (09.8) | **TBD** | Period and cohort defaults, snapshots versus regeneration, stale evidence after exclusions or reanalysis, comparisons, schema/format versions, and which identifiers and PGN details appear in user-shared exports. Four export formats are approved. |
| Release validation (09.9) | **TBD** | Acceptance fixtures and manual checks, target platform matrix, performance and storage budgets, long-running job and backup behavior under load, and upgrade/restore support policy. |

Approve the stage-relevant decisions and acceptance criteria before implementation. Record significant decisions in the [decision register](DECISIONS.md). Preserve explicit missing evidence throughout and leave proposed values unselected until validated and approved.
