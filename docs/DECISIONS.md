# Decision Register

**Approved** records explicit user direction. **Proposed** records a candidate awaiting approval. **TBD** records an unresolved decision. Proposed and TBD entries must not be treated as implementation authorization.

## Approved Direction

### D-001 — Current Scope

**Status: Approved**

The project began with product design, documentation and collaboration rules. D-031–D-035 approved the stack and MVP at stage 07. D-036 records the subsequent authorization and implementation of stage 08.1.

Source: the user's project initialization brief.

### D-002 — Local Product Direction

**Status: Approved**

ChessForge is a local browser-based application for personal chess training. Linux, Windows, and macOS are now Approved targets in D-031, with Ubuntu as the initial development/test environment and support conditional on platform validation. Basic functions should work offline. Cloud services and paid APIs must not be mandatory. Data import/export, backups, and structured ChatGPT training-plan imports are part of the intended direction; stage 07 now approves the offline boundary, backup strategy, versioned JSON plan interchange, and MVP 0.1 in D-031–D-034; exact schemas, procedures, and later boundaries remain TBD.

Source: the user's project initialization brief.

### D-003 — Training and Progress Principles

**Status: Approved**

Training availability is supplied by each user rather than fixed by the product. Training time remains separate from playing games. Planned rest must not be penalized, and weekend use must not be mandatory. Consistency XP and actual competence must remain separate. Chess analysis must distinguish engine results, heuristics, and hypotheses.

Campaign goals and plans depend on each user. There is no prescribed first campaign.

Source: the user's project initialization brief, revised by the subsequent instruction to remove user-specific assumptions.

### D-014 — User-Supplied Initial Setup

**Status: Approved**

Design ChessForge so anyone can use it by supplying their own information during initial setup. Remove specific user details from product documentation and do not hardcode accounts, ratings, tournament history, time controls, training schedules, or campaigns.

Rationale: the product should adapt to each user's context. Setup fields and optionality are now Approved in D-018 and UX_UI.md; detailed validation and their effect on training remain TBD.

Source: the user's instruction to generalize the product and collect each user's information at the beginning.

### D-016 — Five Overarching Product Principles

**Status: Approved**

Adopt **Zero Decision Fatigue**, **Consistency Over Intensity**, **Evidence-Based Training**, **Mastery Over XP**, and **Own Your Data** as defined in [Vision](VISION.md#overarching-product-principles--approved).

Rationale: prioritize real chess improvement, sustainable practice, reliable evidence, and user control of data while minimizing daily management. Training duration and schedule remain user-specific. Weekends and planned rest days must not break streaks; detailed calendar behavior is TBD. Principles do not approve feature delivery dates, mastery metrics, or technology choices.

Source: the user's request to incorporate CHESSFORGE_PRINCIPLES.md while retaining a generalized application and explicit decision statuses.

### D-018 — Completed UX/UI Design

**Status: Approved**

Stage 02 is completed. Adopt the visual design, sidebar navigation, dashboard, sequential training-session flow, editable four-step onboarding, calendar/history, separated progress areas, and automatically saved settings documented in [UX/UI Design](UX_UI.md).

The interface is desktop-first, defaults to dark with gold accents, and starts in English with future localization support. Hide unavailable modules and metrics. Settings changes must preserve training history. The subsequent completion of stage 03 and next-stage status are recorded in D-020.

Rationale: prioritize Zero Decision Fatigue while separating consistency rewards from actual skill development. UX approval does not approve MVP scope, release assignments, analytical definitions, or technology choices.

Source: the user's approved stage 02 UX/UI decisions and instruction to identify stage 03 as next.

### D-019 — Application Access Boundary

**Status: Approved**

Use a local-first, single-user application with localhost-only access, local data storage, no registration or authentication, and no mandatory cloud services. Each user supplies their own configuration; no specific profile or schedule is prescribed.

Consequences: future architecture must respect this access boundary. D-031 now approves OS targets and the stack; exact technical enforcement mechanisms remain TBD.

Source: the user's approved stage 02 application-access decisions.

### D-020 — Completed Training Planner Design

**Status: Approved**

Stage **03 — Training Planner Design** is completed. Adopt the functional concepts in [Training Planner Design](TRAINING_PLANNER.md): the optional Campaign → Training Phase → Weekly Plan → Daily Mission → Exercise hierarchy, personalization inputs, reusable templates separated from executions, resource availability constraints, mission-generation rules, and session management.

Initially use structured training-plan import from ChatGPT and manual configuration. Do not automatically expand training budgets or accumulate missed sessions. Preserve history, original plans, and actual execution. Session timers are per exercise, exclude pauses, and allow overtime without automatic termination. Completion requires confirmation or defined criteria; support interruption recovery, recorded skips, and in-session modification.

Session statuses are Planned, In progress, Completed, Partial, Missed, and Rescheduled. They are distinct from calendar activity states. D-024 records approved streak event effects and XP rules. D-042 defines session completion for 08.5. Calendar mapping, daily aggregation, and rescheduling edge cases remain TBD.

The subsequent completion of stage 04 and next-stage status are recorded in D-024. Manual/Guided/Adaptive planning modes and release assignments remain Proposed; algorithms, schemas, the exact resource catalogue, and progress-tracking mechanisms remain TBD. This approval preserves the approved UX/UI and does not approve MVP scope or technology.

Source: the user's approved stage 03 Training Planner decisions.

### D-021 — Planner and Local Engine Responsibilities

**Status: Approved**

Separate Training Planner responsibilities (program management, scheduling, session execution) from Training Engine responsibilities (program generation and personalization). The engine must operate locally without mandatory AI APIs. Campaigns are optional; support general improvement without one. These functional boundaries do not select services or technologies.

Source: the user's approved stage 03 training architecture.

### D-024 — Completed Gamification Design

**Status: Approved**

Stage **04 — Gamification Design** is completed. Adopt the streak event effects, consistency metrics, proportional daily XP, weekly/achievement/challenge reward values, lifetime level and achievement concepts, optional challenges, and excluded mechanics in [Gamification Design](GAMIFICATION.md).

Completed sessions add one training day; partial completion of at least 50% preserves a streak without incrementing, while partial completion below 50% and missed training break it. Scheduled rest/vacation preserves streaks; completed extra training on rest days adds one day; same-week rescheduling preserves a streak upon completion. No purchasable or unlockable freezes. Streak loss does not reset XP, levels, or achievements.

XP is independent of rating and demonstrated competence and persists across campaigns. Historical corrections require XP recalculation; prevent duplicate rewards for the same event. No extra XP for artificially extended sessions; ordinary competitive games and rest earn 0 XP. Challenges are optional, limited to three active at once, and must not require additional training time or penalize failure. Mastery achievements require verified competence.

Exact progression formulas/rank names, final achievement catalogue/thresholds/rewards, challenge definitions and reward overlap, aggregation of session completion, daily aggregation, rescheduling edge cases, and correction/deduplication details remain TBD. D-028 now approves the assessment model; exact competency-specific verification thresholds remain TBD. Example achievements are Proposed. No MVP scope, release assignment, or technology is approved by this decision.

The subsequent completion of stage 05 and next-stage status are recorded in D-025.

Source: the user's approved stage 04 Gamification decisions.

### D-025 — Completed Game Analyzer Design

**Status: Approved**

Stage **05 — Game Analyzer Design** is completed. Adopt the seven functional boundaries, Chess.com/Lichess/PGN import, local game/analysis storage, performance/time diagnostics, evidence-backed weakness priorities, verified exercise extraction, Analysis workspace, and diagnostic reports in [Game Analyzer Design](GAME_ANALYZER.md).

The configurable initial import sample defaults to the latest 100 rated Rapid games. Keep import separate from analysis, preserve existing data on failure, separate statistics by time control and online/over-the-board play, and never fabricate missing data. Diagnostics require evidence, traceability, sample-size awareness, and initial user verification/approval of recommendations. Later supply validated priorities to Training Engine without approving adaptive planning algorithms.

Analytical exports are Markdown, JSON, CSV, and PGN; exact schemas remain TBD. Quick/Standard/Deep depths of 14/18/24 remain Proposed. The [Weakness Detection methodology](WEAKNESS_SPECIFICATION.md) records the approved priority bands. Exact analytical metrics, thresholds, aggregation/priority/confidence formulas remain TBD; competency assessment concepts are now Approved in D-028, with exact verification criteria TBD. Diagnostic priorities, competence, and XP must remain distinct.

The subsequent completion of stage 06 and next-stage status are recorded in D-028. This approval preserves earlier UX/UI, Training Planner, and Gamification decisions and does not approve MVP boundaries, final release assignments, or the complete stack.

Source: the user's approved stage 05 Game Analyzer decisions.

### D-026 — Local Stockfish/UCI Integration Concept

**Status: Approved**

Use locally installed Stockfish through UCI. Detect an existing engine, allow an official-source download if absent, support updates through settings, configure CPU/memory, work offline after installation, and respect licensing. No mandatory external analysis services or paid APIs.

Run analysis in the background without blocking training with a persistent pause/resume queue, avoid redundant analysis under equivalent settings, allow explicit reanalysis, and retain engine version/parameters. Normalize player perspective, handle mate scores, and compare comparable analysis settings. Prefer WDL-change classification supplemented by centipawns; WDL is an engine-model estimate, not a calibrated individual outcome prediction.

Exact installation/update, queue/storage, equivalence, and technical integration mechanisms remain TBD. Do not install Stockfish during this documentation task. This decision does not select frontend, backend, storage, or supporting libraries.

Source: the user's approved stage 05 engine integration and operational requirements.

### D-028 — Completed Skill Tree Design

**Status: Approved**

Stage **06 — Skill Tree Design** is completed. Adopt the eight branches, Branch → Category → Competency hierarchy, six mastery levels, four assessment methods, review constraints/adaptation directions, feedback loop and selection factors, Skills UI, and extensible catalogue/conceptual model in [Skill Tree Design](SKILL_TREE.md).

Keep mastery, diagnostic priority, competitive rating, and XP independent. Allow direct higher qualification and evidence-based reassessment reductions, but do not lower mastery automatically from diagnostic weakness alone. Distinguish insufficient evidence from low proficiency; do not require rare positions to occur in games for mastery. Prerequisites guide learning without hard-locking material.

Automatically integrate separate position and competency reviews into Daily Missions; use novel positions, respect rest/training budgets, preserve history, and avoid mandatory review debt or queue administration. Preserve stable competency IDs and historical progress across catalogue changes, many-to-many exercise relationships, and separation of definitions from mastery/evidence/review records.

Initially use ChatGPT-interpreted reports and structured imported/manual plans; later integrate validated diagnostic priorities, competency evidence, and reviews into the local Training Engine. Advanced planning algorithms and factor weights remain TBD or Proposed.

Stage 07 is completed in D-031. The limited 08.1 authorization is recorded in D-036. Exact assessment thresholds, sample sizes, intervals, evidence weighting, downgrade criteria, review algorithms, schemas, and persistence remain TBD. Initial catalogue examples and review defaults remain Proposed. This approval does not finalize MVP scope, release assignments, or technology.

Source: the user's approved stage 06 Skill Tree decisions.

### D-031 — Completed Technical Architecture and Approved Stack

**Status: Approved**

Stage **07 — Technical Architecture** is completed. Adopt the full stack and cross-platform direction in [Architecture](ARCHITECTURE.md): React/TypeScript/Vite/Tailwind, Python/FastAPI, SQLite/SQLAlchemy/Alembic, python-chess, react-chessboard, Stockfish/UCI, Recharts, pytest, Vitest/Testing Library, Playwright, Git/GitHub/GitHub Actions, Ruff, mypy, ESLint, Prettier, and TypeScript Strict Mode. Exact versions and compatibility require verification before implementation, followed by pinned/reproducible installations. Review licensing before distribution, especially Stockfish/python-chess.

Use a modular monolith with separate frontend/backend over REST, the five approved layers and functional module boundaries, shared database with explicit ownership, and integration adapters. Target Linux/Windows/macOS; Ubuntu is the initial environment, with official platform support dependent on testing. Maintain single-user/localhost/no-registration/no-authentication constraints; no Docker, Redis, microservices, mandatory cloud services or paid APIs for MVP.

Approve the documented offline/online boundary, lifecycle/security direction, public game-source integration scope, file-based ChatGPT workflow, versioned JSON validation/preview/approval, and update/rollback direction. Exact mechanisms remain TBD. Directory layout is conceptual, not authorization for scaffolding.

The stage 07 approval concluded the design phase. D-036 records the separate implementation authorization for 08.1.

Source: the user's supplied 07.md specification.

### D-032 — Embedded Data Model and Integrity

**Status: Approved conceptual direction**

Adopt the entities and data rules in [Data Model](DATA_MODEL.md): embedded SQLite without a separate server/manual SQLite installation, WAL, foreign keys/uniqueness, domain UUIDs, transactions, appropriate indexes, UTC timestamps/local calendar interpretation, explicit missing states, PGN/FEN preservation, versioned analyses and traceable XP. Preserve the existing optional-campaign/weekly hierarchy, plans versus execution, templates versus executions, competency definitions versus mastery/evidence/reviews, and histories. Store data outside repo/install directories, derive statistics from authoritative records, recalculate corrections, and support intentional deletion/export.

Detailed schemas/cardinalities/constraints/migrations are incremental by release. Do not implement the full future schema for MVP.

Source: the user's supplied 07.md specification.

### D-033 — Backup and Recovery Strategy

**Status: Approved**

Use SQLite Backup API for consistent snapshots including WAL. Create portable ZIP archives with database snapshot, managed local files, and version manifest. Include all available user data, excluding application code and Stockfish binaries. Validate integrity/compatibility and back up current data before restore; allow configurable locations including external disks/user-managed cloud folders, cross-platform portability, and no mandatory cloud sync.

Configurable defaults: daily while used retain 7; weekly 4; monthly 12; pre-update 3; manual on demand with no automatic deletion. Basic backup/restore belongs to 0.1; full management UI/advanced automation may be incremental. Exact restore, archive-validation and compatibility procedures remain TBD; see ARCHITECTURE.md.

Source: the user's supplied 07.md specification.

### D-034 — MVP 0.1 Training Foundation

**Status: Approved**

Adopt the full scope/exclusions/acceptance criteria in [MVP](MVP.md). Include onboarding/profile/settings, availability/optional basic campaign, dashboard/daily training, editable manual plans and approved JSON import, per-exercise timer with pause/resume/skips/overtime and restart recovery, basic library, calendars/history/corrections/streaks, persistent offline local data, basic backup/restore, and installation/launch scripts.

Exclude Stockfish/analysis, live game synchronization, automated diagnostics/reports, XP/levels/achievements/challenges, Puzzle Bank, automated reviews, Skill Tree/testing, advanced adaptation, full graphical installers, and full automatic updater. Hide unavailable functionality/metrics. Basic library and file-based plan import do not depend on later diagnostic reports or direct AI APIs.

D-047 records the subsequent approval of the release order and v0.2.0 boundaries. D-042 defines the session completion percentage for 08.5. D-044 records the use of effective calendar history for streak metrics. Specification approval and application acceptance are separate decisions.

Source: the user's supplied 07.md specification.

### D-035 — Testing, CI, and Definition of Done

**Status: Approved**

Adopt [Testing](TESTING.md), including unit/integration/component/end-to-end/regression, engine, migration and recovery testing as applicable by release, GitHub Actions, controlled API fixtures/mocks with explicit integration verification, lint/type/regression checks, data-integrity verification and user acceptance. Prioritize critical rules and recoverability rather than an arbitrary coverage percentage. This task performs documentation checks only; it creates no CI or test implementation.

Source: the user's supplied 07.md specification.

### D-036 — Project Foundation

**Status: Implemented and accepted by the user**

Stage 08.1 was explicitly authorized. Use same-origin serving of the built frontend through FastAPI on IPv4 loopback. Apply exact Host and Origin checks, browser Fetch Metadata checks and a per-data-directory instance lock. Store SQLite and logs in the platform user data directory. Apply the Alembic baseline at startup with foreign keys and WAL enabled. Take a consistent snapshot before upgrading an existing schema. Record compatibility and exact foundation pins in [Architecture](ARCHITECTURE.md#verified-foundation-versions).

The user successfully launched ChessForge locally and accepted 08.1. The foundation established the live health endpoint and quality checks. MVP product rules and later functionality follow their own implementation stages. JSON plan details, streak edge cases, and restore/archive procedures remain TBD.

### D-037 — Application Shell

**Status: Implemented, awaiting user acceptance**

Stage 08.2 uses browser history and native links for Overview, Training, Library and Settings. FastAPI serves the shell on those four GET/HEAD paths and serves bundled assets under `/assets`. The API retains its routes and existing request protections. React handles the active page and moves keyboard focus to its heading after navigation. The shell uses the existing dependencies and the English copy is centralized for future localization.

Stage 08.2 passed code review. User visual acceptance remains pending.

The connection indicator checks the same-origin `/api/health` endpoint at startup. Checks time out after four seconds and repeat five seconds after each result. Users can trigger a check immediately from the unavailable state. This stage uses empty workspaces pending the relevant feature stages. See [UX/UI design](UX_UI.md#application-shell--implemented).

### D-038 — Onboarding and Profile

**Status: Implemented and accepted by the user**

Stage 08.3 activates four-step onboarding and Settings for the local single-user profile. Read configuration before deciding whether to show onboarding. Persist all setup fields in one transaction and use an explicit completion flag. Settings serialize pending edits and use a revision check to reject stale writes. Deactivating a campaign retains its row. Record input limits, optional nulls and local REST behavior in [Local configuration](CONFIGURATION.md). Training methodology and future plan validation remain separate.

The user confirmed successful testing and accepted 08.3.

### D-039 — Training Library

**Status: Implemented and accepted by the user**

Stage 08.4.1 uses stable UUIDs for reference across edits, separates resource definitions from personal access settings, and archives resources without removing their records. Insert built-in resources with fixed identifiers at startup without replacing saved rows. The catalogue ships locally and supports offline management. Use the existing SQLite backup and upgrade process for revision `0003_library`. See [Training Library](TRAINING_LIBRARY.md) for verified catalogue sources, validation, and the protected API. Resource progress and plan import reference rules remain TBD.

The user split stage 08.4 into Training Library, Training Planner, and Training Plan Import. Code review and all nine manual acceptance tests passed. The user accepted 08.4.1 and separately authorized 08.4.2.

### D-040 — Manual Training Planner

**Status: Implemented and accepted by the user**

Stage 08.4.2 stores each save as an immutable version of an optional-campaign training program. Reused templates are copied into scheduled exercises with durable resource and template references. Plan saves use optimistic revisions and a write transaction. The provisional MVP policy permits one active plan, with other plans retained as inactive or archived. Use Monday-to-Sunday dates in the planning editor, the current availability for recurring budgets, and explicit per-date overrides. Changes in availability generate warnings for retained missions. D-042 defines session completion. Streak aggregation remains TBD. See the [planner's validation and API](TRAINING_PLANNER.md#stage-0842-manual-planner--implemented).

The user accepted 08.4.2 after all 11 manual acceptance tests passed.

### D-041 — Versioned Training Plan Import and Context Export

**Status: Implemented and accepted by the user after code review and the first individualized import**

Stage 08.4.3 uses v1 UTF-8 JSON files, a read-only preview tied to the document and relevant saved context, per-assignment access confirmations, and a transactional inactive program save with a retry receipt. Import v1 uses the recurring budget and the existing Planner validation. Manual mission moves revalidate assignment eligibility, require fresh destination-date access confirmation for unknown resources, and require approval for a destination-date budget override. Context exports the active plan’s saved campaign association and sanitized resource URLs and textual references. See [Training Plan Import](TRAINING_PLAN_IMPORT.md).

### D-042 — Training Session

**Requirements: Approved. Delivery: Implemented, awaiting code review and user acceptance.**

Start today's mission from Overview and start its first timer immediately. Use explicit completion, sequential progression, recorded skips, pause/resume, overtime, editable unfinished exercises, and early partial finish. Store the original version and contents separately from execution. Completion credit is 100 × the sum of original minutes for completed exercises ÷ the original mission budget, capped at 100%. The original budget comes from the approved one-day adjustment or the recurring budget at start. For a retained mission whose recurring day has since become a rest day, use the mission's original planned duration as the budget.

Persist one unfinished session globally and one execution of a mission per local date. Use transactional commands guarded by the session revision, with idempotent starts. Store active milliseconds against a monotonic timer and periodically checkpoint them. Restart restores the last checkpoint and pauses the session. Session status is In progress while paused. A terminal session is Completed when all exercises are completed and Partial when any are skipped or left unfinished. The status and budget-relative percentage are independent when the original exercises use only part of the budget.

The 08.5 audit adds automatic record saves by execution ID and same-tab draft recovery on refresh. A running timer requires a connected ChessForge tab. A renewable six-second presence window covers brief disconnects and refreshes, and the backend pauses on expiry. The training view can play a muteable audio cue once per countdown, including in an active background tab.

See [session workflow](TRAINING_PLANNER.md#stage-085-training-session--implemented) and [storage](DATA_MODEL.md#stage-085-training-session-schema).

## D-043 — Stage 08.6 Calendar and History — Approved

The user authorized the weekly and monthly calendar, annual activity heatmap, five daily states, historical recording and corrections, explicit rescheduling, and period statistics. The calendar persists per-date mission references as the active program is published. Historical corrections append effective values with timestamps to preserve the timer and plan source. Dates receive at most one completion credit, and all recorded active time is retained in period totals. Explicit moves use the planner transaction and store their provenance. The approved scope and implemented rules are detailed in [Training Planner](TRAINING_PLANNER.md#stage-086-calendar-and-history--implemented). The user accepted 08.6 after code review, CI and all nine manual checks. D-044 defines streaks.

## D-044 — Stage 08.7 Derive Dashboard Metrics from Effective Calendar History

**Approved:** Use the calendar's existing daily credit and effective history for dashboard metrics. Calculate the read model from the published schedule, effective executions and move provenance on demand. A separate persisted streak counter would duplicate state that can change after a correction, reset or reschedule. See the [approved formulas](GAMIFICATION.md#consistency-metrics--approved) and [data model](DATA_MODEL.md#stage-087-dashboard-and-streak--implemented).

## D-045 — Stage 08.7 Bonus Mission — Approved

Represent bonus training as an explicit kind of training session. Bonus sessions share execution snapshots, recovery, the single unfinished-session constraint and correction history. They have no plan version and do not create published calendar obligations. Preview generation reads the local template catalogue and effective history. Starting revalidates the preview in the transaction that creates the session. See [Bonus Mission](TRAINING_PLANNER.md#stage-087-bonus-mission--approved-and-implemented).

## D-046 — Stage 08.8 Backup & Recovery — Approved

Use verified versioned ZIP archives for restoration and a separate JSON data export. Keep the backup domain local with an atomic device preference journal. Restore through an exclusive API gate after validating an isolated migrated staging database and writing a Pre-Restore backup. SQLite's Backup API provides the transactional destination write. See [Backup & Recovery Operations](BACKUP_RECOVERY.md).

## D-047 — Game Intelligence Release Boundaries and Sequence

**Status: Approved**

Deliver releases in this order: v0.1.0 Training Foundation (released), v0.2.0 Game Intelligence, v0.3.0 Personal Practice, v0.4.0 Gamification, v0.5.0 Skill Mastery, and v1.0.0 Adaptive Training.

v0.2.0 includes game import, synchronization and local storage, Stockfish integration, game analysis and exploration, performance and time analytics, weakness detection, verified training position extraction, and diagnostic reports. Defer the Personal Puzzle Bank, interactive position training, spaced repetition, and automatic position assignment to v0.3.0. Preserve the Training Foundation and all five product principles. The separation lets the user inspect and verify evidence before positions become part of a practice workflow.

The [09.0–09.9 sequence](ROADMAP.md#stage-09-implementation-breakdown--approved-sequence) is Approved. The initial authorization covered 09.0 specification. D-048 records its acceptance and the subsequent implementation authorization. [Game Intelligence](GAME_INTELLIGENCE.md) records Proposed stage acceptance criteria and TBD decisions on product behavior, analytical rules, implementation, persistence and UI/UX. D-025 and D-026 remain the approved functional design. D-047 supersedes the earlier open release assignments for the explicitly scoped capabilities.

Source: the user's Stage 09.0 brief and approved Game Intelligence roadmap and release boundaries.

## D-048 — Game Database & Import Requirements and Stage Breakdown — Approved

The user accepted Stage 09.0 and approved Chess.com, Lichess and local multi-game PGN sources for standard chess. Configure sources under **Settings → Game Sources**. Reuse the optional Chess.com profile username after user confirmation and identify the user explicitly in each PGN import. Default the initial online import to the latest 100 rated Rapid games and allow the game count, time control and date range to be configured. Synchronize at startup and on manual request.

Use source identifiers and game content for duplicate detection. Store original PGN, structured game records and source references in SQLite. Preserve missing data, support intentional deletion and diagnostic exclusion, and cover game data in backup, restore and full export. Keep imports independent of engine analysis.

The user approved the [09.1 breakdown](ROADMAP.md#stage-091-breakdown--approved) and initially authorized 09.1.1. D-050 records the subsequent authorization. See [Game Intelligence](GAME_INTELLIGENCE.md#091--game-database--import).

## D-049 — Game Persistence and Provenance — Approved

The user accepted Stage 09.1.1 after code review, manual regression testing and CI Quality #36.

Use a local logical game UUID and a separate one-to-many set of source references. Require an owning profile, a confirmed playing color and a primary source that belongs to the same logical game. Preserve the decoded original PGN and available source metadata per reference. Store a contiguous main line in SAN and UCI with optional positions and reported clock data. Keep notes and diagnostic inclusion independent of source records. A provider identifier is unique within its source namespace. Content comparison produces candidates and does not imply a unique historical occurrence.

Use an additive Alembic revision. Whole-database ZIP backups and the existing all-table JSON export cover game records without a new archive or export version. Legal-move verification belongs to the import boundary. The data foundation requires no python-chess dependency. See the [physical schema](DATA_MODEL.md#stage-0911-game-data-foundation--implemented) and [proposed importer policies](GAME_INTELLIGENCE.md#source-contracts-and-proposed-import-policies).

## D-050 — Offline PGN Import and Private Use — Approved

The user authorized Stage 09.1.2 after accepting the data foundation and accepted PGN import after code review and CI Quality #38. Use an offline preview for multiple PGN files and require explicit playing color for every saved game or linked source. Limit the import to legal standard chess, including custom starting positions. Keep the source PGN, preserve unavailable metadata, allow partial success across malformed records, keep conflicting stored evidence unchanged and allow explicit re-import after deletion.

Reuse SQLite persistence and commit selected writes in one transaction after detecting stale previews. The byte digest and game ordinal identify an exact file occurrence. Other content matches can be retained as separate games or explicitly linked when compatible. The PGN importer applies no elapsed-time tolerance. The user subsequently rejected the proposed 60-second allowance for automatic online matching.

The 09.1.2 review confirms two import rules. Match reported results to terminal main-line outcomes while preserving reported results for non-terminal boards. Allow explicit links despite non-identity metadata differences, with the canonical record preserved and the original PGN recorded as additional evidence. Keep content, known player names, dates, start times and results as identity checks. An exact-source contradiction or incompatible playing color blocks linking.

The user approved `chess==2.0.0` for private, personal use and authorized pushing the development source to the existing repository. The GPL-3.0-or-later dependency is pinned by wheel hash. A public release or distribution of the new version requires a separate licensing review and authorization. See the [API and licensing record](GAME_INTELLIGENCE.md#0912--pgn-import).

## D-051 — Chess.com Account, Reconciliation and Review — Approved

The user approved offline-safe background synchronization using the public Chess.com API, after explicit confirmation of the provider account. Use a recoverable initial selection and incremental monthly reconciliation. Provider URL identity, compatible content and an independent exact URL in existing source evidence are required for an automatic cross-source link. A 60-second tolerance is rejected. Ambiguity and contradictions enter persistent review. Explicit, compatible links retain canonical data. Intentional deletion suppresses that provider identity until an explicit restore from the recorded archive.

Revalidate the confirmed stable player ID before every sync. A mismatched ID requires explicit reconfirmation and preserves imported records. Explicit restoration can reopen an identical resolved review. Clear suppression only in the same transaction that restores or links the game or puts its evidence into an actionable pending review.

The user accepted Stage 09.1.3 after code review and CI Quality #40. The implementation and local contracts are recorded in [Game Intelligence](GAME_INTELLIGENCE.md#0913--chesscom-integration).

## Pending Decisions

| ID | Topic | Status | Current position |
| --- | --- | --- | --- |
| D-004 | Remaining delivery boundaries | TBD | D-034 approves MVP 0.1. D-047 approves the release order, v0.2.0 boundaries and explicit v0.3.0 deferrals. v0.2.0 acceptance criteria are Proposed. The remaining later release boundaries and acceptance criteria are TBD. |
| D-005 | Dependency versions and compatibility | TBD | The complete stack is Approved in D-031. Verify exact versions/compatibility before implementation; pin reproducible installations and review licensing before distribution. |
| D-006 | Detailed training algorithms and schemas | TBD | D-020 approves initial import/manual execution, mission constraints, per-exercise timing excluding pauses, overtime, confirmation/criteria-based completion, recovery, skips, and plan preservation. Detailed selection/review algorithms, exercise-specific criteria/metrics, schemas and transitions beyond D-042 remain open. |
| D-007 | Remaining calendar and gamification details | TBD | D-024 approves streak event effects, consistency metric names and monthly measure, XP values, lifetime progression concepts, challenge reward values, and exclusions. D-044 resolves streak aggregation and rescheduling. Exact progression/rank names, final catalogue/thresholds/rewards, challenge definitions/overlap, and correction/deduplication details remain open. |
| D-008 | Exact competency assessment and progress metrics | TBD | D-028 approves six mastery levels and Knowledge/Practical/Retention Tests plus Game Evidence. Exact passing thresholds, samples, intervals, weighting, downgrade criteria, and remaining metric/baseline/aggregation definitions remain open. Diagnostic weaknesses may suggest assessment but cannot automatically reduce mastery. |
| D-009 | Detailed campaign planning | TBD | Optional editable setup with goal, target date, and preferred time control is Approved. Milestone behavior, training plans, and success criteria remain open; specific goals and dates are user-provided. |
| D-010 | Offline validation details | TBD | The offline/online boundary is Approved in ARCHITECTURE.md, applied by release. Exact failure/retry mechanisms and validation cases remain open. |
| D-011 | Interchange schemas and restore procedures | TBD | Game sources/analytical export formats, versioned JSON plan interchange/validation-preview-approval, and SQLite Backup API/ZIP strategy are Approved. The v1 training interchange is implemented in D-041. Future versions, remaining exports, restore/archive compatibility procedures and automation boundaries remain open. |
| D-012 | Remaining analytical definitions and mechanisms | TBD | Import, local engine integration concept, analysis workflow, diagnostics, extraction, reports, and integrity are Approved in D-025/D-026. Exact metrics, thresholds, formulas, installation/update mechanisms, queue persistence, online duplicate matching, technical integration, and remaining schemas remain open. Apply D-028's Approved review/assessment model; exact algorithms and competency-specific criteria remain TBD. |
| D-013 | Packaging, security, and lifecycle mechanisms | TBD | OS targets, lifecycle/security/update direction and conceptual data model are Approved in D-031–D-033. Exact launch/packaging, cross-site protections, instance control, startup sequencing, update/rollback and platform validation remain open. |
| D-015 | Detailed setup validation and personalization | TBD | D-018 approves onboarding; D-020 approves personalization inputs and the initial import/manual approach. D-038 records the implemented profile validation. Planning-specific validation, missing-input handling, and personalization algorithms remain open; diagnostics stay outside onboarding. |
| D-017 | MVP delivery and acceptance | Approved | The user accepted MVP stages 08.1–08.8.2 and closed D5 by manual acceptance, waiving the additional comprehensive automated audit. Stage 08.9 delivered v0.1.0 as a source release under the existing repository terms. D-047 records subsequent scope approval for v0.2.0 and requires separate implementation authorization. See the [roadmap](ROADMAP.md#stage-08-implementation-breakdown) and [D5 closeout](UI_UX_AUDIT.md#d5--final-uiux-acceptance--approved). |
| D-022 | Planning modes and advanced adaptation | Proposed | Manual, Guided, and Adaptive modes are a proposed planning model; the initial structured import/manual approach is Approved. Detailed personalization, priority weights, review algorithms, adaptation rules, and release assignments remain TBD. |
| D-023 | Resource catalogue and progress mechanisms | TBD | Resource types/properties, built-in/user-defined resources, free baseline resources, book/course progress tracking, and excluding unavailable resources are Approved. The basic catalogue is implemented in D-039. Future catalogue expansion and tracking mechanisms remain open. |
| D-027 | Engine depth profiles | Proposed | Quick 14, Standard 18, Deep 24 depths await performance/reliability testing. |
| D-029 | Initial review defaults | Proposed | Days 1/3/7/14/30/90 relative to initial learning and a default 25% of available training time for reviews, adaptable to individual needs. Values require validation; exact scheduling, interval, forgetting-risk, and budget-adaptation algorithms remain TBD. |
| D-030 | Initial competency catalogue examples | Proposed | Category and individual competency examples in SKILL_TREE.md illustrate the Approved eight-branch extensible structure. The final catalogue and competency-specific criteria remain TBD; historical progress must survive catalogue changes. |

The source for D-017 is the user's supplied CHESSFORGE_ROADMAP.md. Its user-specific profile, fixed schedule, and tournament target are superseded by D-014. The responsibility split is Proposed; no implementation work is authorized by the roadmap.

## Recording Future Decisions

When a significant architecture decision is approved, record its status, the agreed choice, rationale, and relevant consequences here. Consult the user before making significant product decisions and update the affected documents to remain consistent.

## D-052 — Lichess Synchronization Identity and Recovery — Approved

The user authorized anonymous Lichess synchronization after accepting Stage 09.1.3. The user accepted Stage 09.1.4 after code review and CI Quality #42. Confirm the public account explicitly, verify its ID and registration timestamp before synchronization, and use the case-sensitive eight-character game ID for source identity. Keep provider state independent and store games in the shared database. Apply conservative cross-source matching and persistent review and suppression rules. Suppress every linked online identity on deletion.

Selection uses UTC creation time, a seven-day recent overlap and one rotating historical window of up to 30 days per incremental job within the configured selection. The connector keeps last-move time as source evidence and converts verified centisecond clocks to per-ply milliseconds. Retain both source readings when aligned clocks conflict and leave the affected canonical field unavailable. Support custom standard starting positions. See the [Lichess integration contracts](GAME_INTELLIGENCE.md#0914--lichess-integration) for implemented scope, limitations and the local API.


## D-053 — Game Sources Interface — Approved

The user approved the Game Sources visual and functional design and authorized Stage 09.1.5. Use the approved interactive Game Sources prototype and the existing Dark Forge Settings workspace. Present unique game totals, independent provider accounts and synchronization, local PGN previews and confirmations, provider review queues and explicit restoration. Display backend-reported states and limits. See [Stage 09.1.5](GAME_INTELLIGENCE.md#0915--import-uiux) for the implementation and contract.

The user accepted Stage 09.1.5 after code review and successful manual verification. The final corrective commit `80bfe794` passed [Quality #45](https://github.com/bperekitko/chess-forge/actions/runs/48538751873), including backend, frontend and browser checks.

## D-054 — Game Database & Import Stabilization — Approved

The user authorized Stage 09.1.6 to verify the three import paths together, audit stored evidence and recovery, measure representative local workloads, and fix acceptance-blocking defects. The 5,000-game test exposed SQLite writer contention. Import confirmations, provider batches and training-session mutations use a shared write transaction reservation on the application engine. Readers keep their WAL snapshots. Existing database constraints, restore coordination and identity rules remain in force. See the [integration audit](TESTING.md#stage-0916-acceptance-and-integration).

The user accepted Stage 09.1.6 after successful [Quality #46](https://github.com/bperekitko/chess-forge/actions/runs/48541036778), completing Stage 09.1.

## D-055 — Stockfish Engine Foundation — Approved

The user approved five stages for Engine Foundation and authorized only 09.2.1. Support and validate Ubuntu Linux x86-64 first. Discover existing Stockfish without executing it, require explicit selection or an official stable release tag with confirmation, and preserve working installations for explicit rollback. Keep archive verification distinct from executable fingerprints and retain upstream license and source provenance. Database backup carries metadata. Restored references require explicit revalidation. The full UCI service, resource configuration, graphical Settings and integration acceptance retain their separate stages. See the [approved breakdown](ROADMAP.md#stage-092-breakdown--approved) and [implementation contracts](GAME_INTELLIGENCE.md#0921--engine-discovery--installation).

The user accepted 09.2.1 after review of `f7be6025` and CI Quality #48. Full manual installation acceptance was deferred to 09.2.5. That acceptance review confirmed that an abrupt process exit could leave a `.recovery-*` directory and make a selected installation unavailable; Stage 09.2.5 resolves recognized cases at startup under D-057.

## D-056 — Bounded Single-Position UCI Service — Approved

Stage 09.2.2 reuses one explicitly selected and validated engine process. Searches run serially with bounded inputs and deadlines. Each request starts a fresh UCI game context and may supply legal history for repetition. Results use White’s perspective and retain separate centipawn and mate fields. Cancellation and engine failures discard the process. Engine mutations and restore coordinate with active analysis. See the [API contract](GAME_INTELLIGENCE.md#0922--uci-engine-service).

The user accepted 09.2.2 after review of `cd95d4077fe81c483edfbfd26c38101c67a0d945` and successful CI Quality #50. Full manual engine acceptance is deferred to 09.2.5.

## D-057 — Interrupted Managed-Install Recovery — Approved

Stage 09.2.5 is authorized to reconcile an interrupted managed Stockfish publication at Engine service startup. Recovery names identify the exact release variant. Verify the recovery executable against SQLite and inspect directory contents before cleanup. Restore only unambiguous registered copies. Preserve and log legacy directories beside valid destinations, ambiguous matches, unknown fingerprints, unknown files and symlinks. Never execute files during reconciliation. This is filesystem recovery within the existing data directory; it adds no database migration or archive member.

The recovery finding was blocking for final Engine Foundation closure because an abrupt process exit could leave the selected engine unavailable despite retaining its previous executable. Stage 09.2.5 adds startup recovery and regression tests for both transaction boundaries. See [implementation and verification](ENGINE_FOUNDATION_ACCEPTANCE.md#managed-installation-recovery).


## 09.2.3 — Local Resource Profiles and Benchmark History

**Approved** — Persist the selected resource profile and custom values locally. Resolve Threads and Hash against effective CPU and memory availability and advertised UCI limits before each search. Use a user-initiated benchmark with dedicated Stockfish processes and retain completed evidence in SQLite. Keep benchmarking, settings changes and engine operations mutually exclusive and coordinate benchmark cancellation with backup restoration. Configuration and benchmark history use existing backup and export contracts.

**Proposed** — The initial recommendation policy prioritizes elapsed search time and NPS together and raises the bar for substantially greater CPU, memory or thermal cost. The thresholds are versioned for calibration. See the [policy and API contract](GAME_INTELLIGENCE.md#0923--resource-configuration).


### 09.2.3 Review — Thermal Guard and Elapsed Time

Benchmark methodology v2 uses counterbalanced blocks, bounded cooldowns and active thermal polling. It pairs each recognized CPU temperature with the corresponding Linux trip data when available and uses a conservative application fallback otherwise. Warning and termination are distinct states. Recommendation policy v2 compares elapsed time at equal depth, uses NPS as context, and accounts for variability and resource costs. The comparison thresholds remain **Proposed**. See the [policy and API contract](GAME_INTELLIGENCE.md#0923--resource-configuration).


## 09.2.4 — Engine Settings Workspace

The user accepted Stage 09.2.3 after reviewing `586e9555d3c1f40bdd4bd59f899ad88f9ce4cc36` and [Quality #53](https://github.com/bperekitko/chess-forge/actions/runs/48763685224). Recommendation thresholds remain **Proposed**. Full manual engine acceptance is deferred to 09.2.5.

**Approved** — Use `../chess-forge-mockups/EnginePrototype.html` for visual hierarchy and interaction patterns, keep the production sidebar and retain the existing API contracts. Add an Engine tab under Settings. Use a URL query parameter for Settings section history and direct links. Keep engine acquisition, selection, profile changes and benchmark startup user-confirmed. Use backend results for diagnostics and recommendations. See the [UI audit](UI_UX_AUDIT.md#stage-0924-engine-uiux).

## Stage 09.3.1 — Analysis Specification and Calibration

**Approved** — Engine Foundation was manually accepted for `f386d5ed712535b631ab8b8fbe740becacfc6dc4` after [CI Quality #58](https://github.com/bperekitko/chess-forge/actions/runs/48792585593). The seven-stage Analysis Pipeline breakdown is approved. Authorization currently covers specification and calibration only.

**Proposed** — Screen with depth 18 and MultiPV 1, pair adjacent positions under exact search identity, and use same-root played-move searches and deeper checks to verify critical candidates. Prefer native Stockfish WDL expectation loss and preserve mate, uncertainty, missing values and evidence provenance. See the [specification](ANALYSIS_SPECIFICATION.md) and [calibration report](ANALYSIS_CALIBRATION_REPORT.md).

**Approved** — Stage 09.3.1 was accepted after review of `68347acffd713e7e20b4e94c569b9105dfbb19d0` and successful [CI Quality #60](https://github.com/bperekitko/chess-forge/actions/runs/48827032205). Analytical policy v1 is a versioned experimental baseline.

**TBD** — Definitive production thresholds, depth and verification budgets still require broader validation. The rated holdout and full-game timing evidence describe a bounded local experiment. Provider clock interpretation remains open.

## Stage 09.3.2 — Versioned Analysis Evidence Storage

**Approved** — Add revision `0015_analysis_data` with run, position, ranked line, move and critical evidence tables. Snapshot historical engine provenance directly in each run. Keep exact search hashes searchable and nonunique. Use composite foreign keys to bind moves and flags to the right run and position, complemented by chess replay and score validation at the repository boundary. Store batches under the SQLite writer lock and use restore admission for live callers.

Finalized runs keep their evidence. Reanalysis creates an independent run. A critical decision can append another observation for the same flag, preserving the original candidate. Restore previews validate staged chess evidence after migrating the staged copy. The game ownership and backup formats remain the existing local SQLite contracts.

### Stage 09.3.2 review

`0016_analysis_verification` adds explicit unrestricted verification references and audit storage for unsupported legacy claims. Derive coverage independently of processing completion. Reuse the same compatibility and legal-root rules during repository validation and upgrade of old evidence. Keep `0015` readable through the additive migration and staged restore.

## Stage 09.3.3 — Persistent Analysis Job Queue

**Approved** scope uses one asynchronous worker and the existing restore gate, engine admission and thermal monitor. The worker holds an engine reservation during a bounded executor step or resume validation. The executor receives the reservation token for sequential calls to the existing analysis service. Search, inspection, stop and cancellation require the current token while reserved. Competing engine operations are rejected through the existing engine admission checks. The executor must await its engine work and drain it on cancellation before releasing the token. Restore drains the current step and any admitted resume validation before replacing the database. Resume commits require fresh restore admission after validation. A thermal pause requires an explicit resume with a normal sensor reading. Engine fingerprint and effective settings must match before execution or resumption with an executor.

Retry of a failed job and explicit reanalysis of a finalized job create new runs using the original request. A request with different settings can be enqueued separately. Recovery and pause/resume continue the same run from the committed checkpoint.

## Stage 09.3.4 — Standard Analysis Executor

**Approved** scope uses the experimental v1 limits of depth 18, MultiPV 1 and five seconds per position. The standard admission endpoint freezes the selected executable identity and effective search options. The executor uses embedded NNUE and disables external tablebases. Every search resets state with `ucinewgame` on the existing process. The worker releases the reservation after each position and retains the existing cancellation, thermal and restore admission rules.

The executor maps one checkpoint to one processed board position. It links adjacent evidence in the same run and marks comparisons unresolved when evidence is deficient or requires same-root corroboration. Restart reads the previous observation by UUID and continues with the next position. Worker claim and publication use run metadata without calculating aggregate coverage. Coverage is derived for API views.

## Stage 09.3.5 — Critical Position Analysis

**Approved** scope extends new standard requests with the `standard-critical-v1` methodology. Earlier jobs keep their original methodology and finalized runs stay immutable. The existing job and evidence tables hold the distinct phase checkpoint, deeper observations and append-only candidate revisions. This uses the existing JSON checkpoint and needs no database schema migration. Standard coverage retains its existing meaning.

The queue commits a five-second reservation and a lease-linked in-flight marker before each critical search. Publication settles measured active time, commits search evidence, and advances the checkpoint in one transaction. When an interruption drains the engine, it settles measured time against the same reservation even if the job lease has been revoked. Recovery charges the full allowance if that settlement was lost. The worker retries only the uncommitted search when another full reservation fits and keeps earlier observations. Preparation, pause and queue-wait time consume no active-search budget. Cancellation or failure appends unresolved outcomes for the candidates remaining in the frozen checkpoint.

The existing checkpoint stores both settled consumption and consumption plus any live reservation. Charges for completed searches link to the matching evidence. Restore reconciles these charges and independent interruption charges with the budget and verifies the candidate and evidence references. Finalized jobs from the earlier accounting retain their original recorded reservations. An active legacy checkpoint carries its previously charged allowance forward when it next claims work.

## Stage 09.3.6.3 — Evidence Reuse Ownership

**Approved** — Reuse complete eligible Stockfish observations through the SQLite search identity index. Copy the original observation into the receiving run and retain its original game, run and position identifiers. This allows source deletion while preserving every receiving run's analytical evidence and traceability. Keep original critical search charges for v1 policy decisions and account for reuse savings independently. See the [specification](ANALYSIS_SPECIFICATION.md#reuse-and-statistical-comparison).

## Stage 09.3.6.4 — Analysis Performance Aggregation

Keep analysis timing aggregates with their durable job checkpoints. Use committed measurements from up to 12 recent completed jobs with an identical engine, effective configuration, search settings, analysis policy and fresh-run flag. Keep interrupted measurements available for diagnostics and exclude them from rate estimation. This gives bounded history reads, avoids per-sample database rows and keeps offline backups self-contained.

## Stage 09.4.3 — Game Library

**Approved** — Stage 09.4.2 Analysis Overview was accepted by the user. Use [Chessnut](https://github.com/lichess-org/lila/tree/master/public/piece/chessnut) by Alexis Luengas for subsequent board implementation. The pieces are licensed under [Apache 2.0](https://github.com/lichess-org/lila/blob/master/COPYING.md).

Game Library admission is atomic per batch, with active-job and completed-run checks inside the existing queue transaction. The library stores diagnostic inclusion through the existing game flag and derives coverage at read time.

## Stage 09.4.4 — Game Viewer

**Approved** — Stage 09.4.3 Game Library was accepted by the user.

Replay uses the existing python-chess history reconstruction on the local backend. The browser renders derived board placements and combines them with recorded SAN, clocks and the selected run. This introduces no database migration or engine dependency for viewing games. See the [Game Viewer contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-viewer-routing-and-evaluation).


## Stage 09.4.5 — Evidence Inspector & Viewer Refinement

**Approved** — The user accepted 09.4.4 subject to the 09.4.5 refinements and approved the [diagnostic product boundary](GAME_INTELLIGENCE.md#0945--evidence-inspector--viewer-refinement). The read API derives legal SAN and same-root comparability from stored evidence without changing the evidence store or analytical policy.

## Stage 09.4.6 — Game Explorer Simplification & Final Integration

**Approved** — The user functionally accepted 09.4.5 and approved the [simplified review and evidence presentation](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-viewer-routing-and-evaluation). The review derives counts from the selected run and the mover recorded by replay. ChessForge prioritizes aggregate error analysis, weakness detection and individual training recommendations.

**Approved visual correction** — The approved `ChessForge_GameViewer_09.4.6_Refined.html` mockup governs the viewport-fit layout, severity filters and lifecycle cards. The Viewer uses the existing queue and read API contracts and displays essential review information. Technical evidence remains available through the analysis read API and diagnostic exports.

**Approved final acceptance** — The user accepted Stage 09.4 in full, including 09.4.6 at `af09520e9f052c9add73f35bff3162b55843432d` and successful [Quality #88](https://github.com/bperekitko/chess-forge/actions/runs/49606457572).

## Stage 09.5 — Performance & Time Analytics

**Approved** — Follow the [09.5 delivery sequence](ROADMAP.md#stage-095-breakdown--approved-sequence). Metric Methodology proceeds through specification, empirical validation and acceptance before downstream analytics implementation.

**Approved** — Performance is a player-development dashboard. Primary metrics explain the measure, current result, comparable trend, interpretation, training relevance and supporting evidence. Use deterministic factual interpretations, concise uncertainty and secondary methodology. Specific weakness diagnoses and personalized recommendations belong to later stages. The dashboard has no composite accuracy or skill score.

**Proposed** — The [Performance Metric Specification](PERFORMANCE_SPECIFICATION.md) defines candidate formulas, thresholds, evidence rules and validation. **TBD** decisions require user approval after validation.

**Approved** — The user accepted Stage 09.5.1.1 at `06eb5ac085a4dddb3bf5633ed70efeab40e02ae6` after successful [Quality #89](https://github.com/bperekitko/chess-forge/actions/runs/49628720914). Acceptance covers delivery of the specification.

### Stage 09.5.1.2 — Empirical Validation

**Proposed** — The [validation report](PERFORMANCE_VALIDATION_REPORT.md) retains compatible latest-run selection, move-weighted loss with game-weighted sensitivity, and opportunity-conditional denominators with missing-outcome bounds as candidates. Treat observed recovery separately from corroborated defensive choices. Keep grouped endgame material descriptive and time metrics gated on provider evidence.

The methodology, thresholds and support rules were subsequently approved in 09.5.1.3. Sparse development coverage, targeted verification and the absence of validated clock conventions limit the current evidence. Additional engine analysis requires separate approval.

### Stage 09.5.1.2b — Chess.com Clock Validation

**Proposed** — Use recorded clock debit for a conservative subset of matched Chess.com zero-increment PGN clock pairs. The [Clock Validation Report](CLOCK_VALIDATION_REPORT.md) records exclusion rules, coverage and unresolved export semantics. Keep increment controls separate.

**TBD** — Confirm archive quantization, earned credit at game boundaries and correction provenance through controlled live-game validation. The 10+0 archive gate was subsequently approved in 09.5.1.3. Production implementation requires separate authorization.

### Stage 09.5.1.2c — Empirical Revalidation

**Approved** — Apply the Chess.com Rapid 10+0 recorded-clock-debit rules in the archived-data revalidation with the original game membership and analytical profile. The user accepted the experiment and commit `657152b`.

**Proposed** — The [revalidation report](PERFORMANCE_REVALIDATION_REPORT.md) prioritizes descriptive WDL loss, concentration, opening and middlegame metrics, opportunity-conditional misses and supported 10+0 clock comparisons. Keep rare timing bands, grouped endgame and history effects descriptive with coverage visible.

See 09.5.1.3 below for the subsequent methodology decision.

### Pre-acceptance performance validation refresh

The [refresh report](PERFORMANCE_REFRESH_REPORT.md) records the current coverage, sample stability and recommended 09.5.1.3 decisions. Previously sparse metrics now support several descriptive uses under the existing floors. Historical direction in the sampled windows and rare-band quality comparisons remain below support. Provider extensions remain **TBD**.

### Stage 09.5.1.3 — Methodology Acceptance

**Approved** — The user accepted the validation results and all eight [methodology decisions](PERFORMANCE_REFRESH_REPORT.md#decisions-proposed-for-09513). The [metric specification](PERFORMANCE_SPECIFICATION.md) is authoritative for implementation within the approved scope, including the archive 10+0 clock gate, per-metric floors, and descriptive interpretation limits. Stage 09.5.1.3 is closed.

**Approved** — The future [Competencies module](SKILL_TREE.md#competencies-module--approved-product-requirement) requires an interactive radar chart with initial and current competency levels and access to assessment history, evidence and training recommendations. Performance statistics and assessed competency levels remain separate.

**TBD** — Live clock validation, unsupported controls/providers, validation tolerances and profile bridges require further evidence. Competency assessment methodology will be developed separately. Subsequent implementation requires separate authorization.

### Stage 09.5.2 — Performance Analytics

The [Performance API](PERFORMANCE_API.md) shares local read-only evidence eligibility and statistical primitives with diagnostics. It retains a versioned response and a reproducible manifest fingerprint for checking drill-down against an earlier report. No derived metric storage or schema migration is required. A separate profile or attained-depth slice requires explicit selection when ambiguous. This preserves current analysis exclusions and reanalysis behavior and keeps stored game and engine evidence authoritative.

### Performance Analytics optimization before 09.5.3

The [Performance API cache](PERFORMANCE_API.md#cache-and-replay) keeps bounded process-local responses and a per-game evidence index under the normalized filters, methodology version and committed SQLite generation. Drill-down validates a single selected run. The same position-evidence and aggregation foundations remain available for Phase and Time Analytics. The initial implementation treated unrelated commits as changes. Revision `0022_analytics_revision` replaces that policy with a transactional per-game ledger. Filtered scopes determine which reports can be reused. Worker snapshots validate their selected game revisions, and queue progress and unpublished evidence leave the ledger unchanged. There are no persisted report aggregates.

### Stage 09.5.7 — Final Acceptance

**Approved** — The user explicitly accepted and closed Stage 09.5. The [acceptance report](PERFORMANCE_ACCEPTANCE_REPORT.md) records verification of the delivered revision.

## Stage 09.6 — Weakness Detection

**Approved** — Follow the [approved delivery sequence](ROADMAP.md#stage-096-breakdown--approved-sequence). The [Weakness Detection methodology](WEAKNESS_SPECIFICATION.md) records the eight categories, separation of observations and inferred causes, four diagnostic states and user verification for confirmation. Evaluate frequency, severity, confidence, trainability and trend. Diagnostic cost is error frequency per eligible opportunity multiplied by mean error severity. Use high, medium and low priorities and show up to three primary priorities. Count overlapping errors once, require qualitative verification for calculation and strategy, and treat missing evidence as insufficient for establishing competence.

**Proposed** — Validate category definitions, evidence and support gates, numerical thresholds, cost comparability and ranking in 09.6.2. Start from the approved Performance support floors as candidate weakness gates. The user accepted 09.6.2 after [Quality #107](https://github.com/bperekitko/chess-forge/actions/runs/50259609114) passed. The [operational rules](WEAKNESS_VALIDATION_REPORT.md) were subsequently approved for the limited 09.6.3b scope.

### Training orchestration and external chess resources

**Approved** — ChessForge prioritizes training orchestration, consistency, progress tracking and integration of external resources over rebuilding existing chess tools. The user authorized [09.6.2b](LICHESS_CLASSIFIER_POC.md) to evaluate tactical tagging on existing stored analysis. Production integration requires separate authorization.

### Stage 09.6.2c — Aimchess Integration PoC

**Approved** — Evaluate Aimchess in an isolated user-operated CLI with offline comparison and opt-in live validation. The adapter stores projected, versioned snapshots locally and keeps external observations separate from ChessForge diagnostic measurements.

**Approved** — Extend the standalone PoC with independent Full Report and Statistics provenance, append-only historical and incremental Statistics snapshots, and Home training activity snapshots. Preserve overlapping observations and retain unmatched series in their original order. Weekly Plan and Scouting do not require recurring synchronization. See the [PoC report](AIMCHESS_INTEGRATION_POC.md) for the validated sample sizes and observed history.

**Approved** — The user accepted and closed 09.6.2c after successful user-operated live authentication and synchronization and offline validation of Full Report, Statistics and Home using real provider responses. Period mappings were confirmed for 7, 14, 30, 90, 180 and 365 days and for `0` (All Available Games). The Codex sandbox read denial for the private PoC directory was confirmed within that sandbox. Full OS isolation remains unverified. All 14 PoC tests and [Quality #112](https://github.com/bperekitko/chess-forge/actions/runs/50469665623) passed on `ea36675`. See the [acceptance record](AIMCHESS_INTEGRATION_POC.md#acceptance-and-limitations).

**Proposed** — Consider provider diagnostics as supplementary training evidence subject to review of comparability and permitted reuse. Consider direct links that open Full Report in Aimchess as a future integration option.

**TBD** — Field-level validation is partial, provider metric methodology and historical calculation windows are unknown, and Statistics daily date alignment is inferred where the series length matches the reported daily window. Production automation permission, retention terms and account entitlements remain unverified.

### Stage 09.6.3a — Evidence-Based Training Hypotheses

**Approved** — Use Observation → Pattern → Training Hypothesis → Validated Training Need. Persist traceable hypotheses, competing explanations and decision history. Keep diagnostic confidence, training priority and intervention effectiveness independent. A probable hypothesis can support a user-approved experiment. Diagnostic validation uses measurable criteria, independent test positions, comparable samples and user verification. Evaluate intervention effectiveness separately, with real-game transfer as the ultimate outcome.

**Approved** — Refresh evidence automatically while preserving provenance, overlap, contradictions and missing data. Require user approval for priority changes, with zero to three active priorities, no arbitrary scores and no unvalidated cross-category ranking. Record intervention objective, method, resource, dose, success criteria and review. Detailed scheduling is deferred to v0.3. 09.6.4 covers interactive HTML mockups. 09.6.5 implements the dashboard from those mockups after separate approval.

**Proposed** — The implementation sequence covers evidence, persistence, validation and intervention review, then refresh and priority proposals. Both PoCs retain their existing status and limits. [Methodology](WEAKNESS_SPECIFICATION.md#evidence-based-training-hypotheses--approved-methodology) · [Implementation sequence](ROADMAP.md#stage-0963-proposed-implementation-sequence)

**TBD** — Production category coverage and thresholds, hypothesis identity and review revisions, validation criteria and independent samples, refresh mechanics, and evidence attribution. External production integrations retain their existing licensing, permission and evidence gates.


### Stage 09.6.3b — Evidence & Observation Engine

**Approved** — Apply the 09.6.2 operational decisions to traceable observations, descriptive reporting and qualitative review candidates. The experiment's ranking, recurrence, missingness and diagnostic thresholds remain experimental. The local engine reads the selected Performance snapshot and returns versioned evidence in memory. Move observations share canonical game and player ply keys. Metric-specific denominators and game episode outcomes have independent units. No database migration or write is required. [Evidence contract](WEAKNESS_SPECIFICATION.md#evidence--observation-engine--0963b)

**Approved** — The user accepted 09.6.3b at `7f728c2` after CI Quality passed.

### Stage 09.6.3c — Hypothesis Persistence

**Approved** scope — Local persistence with explicit evidence and review history.

Identity uses an immutable category, scope key and explanation key. Keys are normalized for case and whitespace. The caller supplies semantic equivalence through these keys. Different explanations in the same scope remain separate even with identical evidence. Changing the scope or explanation creates a separate identity. Statement edits and changes to methodology or evidence create revisions.

A revision is a full replacement of the current proposal with optional explicit user review. Equal current content is an idempotent retry. Changed content requires the expected current revision. The original confirmation rule in 09.6.3c required explicit agreement and rationale with current supporting evidence. The 09.6.3d rule below supersedes it and retains previous confirmation in history. Priority and effectiveness are independent fields.

Evidence snapshots preserve the observation contract and local provenance. A game or game-ply is linked once per revision. References to competing hypotheses are directional and resolve to stable identities. Evidence is stale when its game input revision changes, unavailable when its game is deleted, and superseded when a later hypothesis revision replaces that slot. History retains the snapshot and review. Archive is a reversible hypothesis revision. Physical deletion and automatic merging are outside this repository contract.

**Approved** — The user accepted 09.6.3c at `0f86ceb` after [CI Quality](https://github.com/bperekitko/chess-forge/actions/runs/50484924894) passed.

### Stage 09.6.3d — Diagnostic Validation and Intervention Review

**Approved** scope — Local validation and effectiveness review with independent samples, explicit user review, historical evidence and separate diagnostic confidence, training priority and intervention effectiveness. Detailed scheduling remains deferred to v0.3.

The implementation freezes a diagnostic protocol and its roster on an exact hypothesis revision before accepting measurements. A confirmation revision must identify a supported validation of the immediately preceding revision, carry its user review, and retain the same statement, methodology, rationale, evidence IDs and alternatives. Current confirmation depends on live source revisions. Legacy and superseded confirmations remain readable as historical decisions.

Interventions freeze the definition and baseline rosters at approval. Follow-up and transfer rosters can be supplied when reviewing the intervention so that future games can be included. Preserve practice and real-game measurements and their comparisons independently. Only the real-game comparison can establish the final effectiveness result, subject to practice coverage, integrity, review conditions and explicit review.

**TBD** — Validated criteria and cutoffs by category, comparable-stratum construction and statistical uncertainty, reliable exposure inventories, controls for concurrent training and evidence attribution across scopes. See the [operational contract](WEAKNESS_SPECIFICATION.md#stage-0963d--diagnostic-validation-and-intervention-review).


**Approved** — The user accepted 09.6.3d at `ef36b11` after
[CI Quality](https://github.com/bperekitko/chess-forge/actions/runs/50489995846) passed.

### Stage 09.6.3e — Continuous Evidence Refresh and Priority Proposals

**Approved** scope. The local worker reads the existing committed analytics
ledger and recomputes changed compatible observation scopes. Reuse the board
rules for missed mate in one and allowing avoidable mate in one to propose an
objective hypothesis for review. Stable identity uses category, canonical
observation filters and objective rule. For authored hypotheses, reconcile
factual observations by canonical game and ply while retaining their authored
interpretations and roles.

Store proposed levels and approval decisions separately from active slots.
Allocate one of three database-constrained slots in the same transaction that
commits approval. A generation detects intervening approvals even after all
three slots have been retired. Snapshot and evidence provenance, current
hypothesis revision and validation state inform the approval review. Changes in
the global analytics revision conservatively stale unreviewed priority proposals.
Stale proposals retain an explicit rejection path. Refresh never writes
hypothesis confidence or approved priorities.

**TBD** — Calibrated priority-level boundaries, equivalence and attribution
across distinct observations, inference for cognitive explanations, and
controlled trend or causality estimates.
See the [operational contract](WEAKNESS_SPECIFICATION.md#stage-0963e--continuous-evidence-updates-and-priority-proposals).

**Approved** — The user accepted 09.6.3e at `de8615c`.

### Stage 09.6.4 — Weaknesses UX Mockup

**Approved** — Stage 09.6.4 is complete. The user approved the dashboard and
four detailed review mockups as the design references for 09.6.5.
See the [UX review](WEAKNESSES_UX.md).

### Stage 09.6.5 — Weaknesses Dashboard

**Approved** scope. Use the existing Analysis shell, Performance filters and
Game Viewer. Keep the scope and selected review in the URL. The local dashboard
API delegates reviews to the existing revision-bound services under the
loopback and restore middleware. Confirmation explicitly creates a new
hypothesis revision using the supported validation's reviewed basis. The
database remains the authority for priority approval and the global slot limit.

**Proposed** — Review the [interaction deviations and remaining decisions](WEAKNESSES_UX.md#stage-0965-dashboard-implementation)
before 09.6.6.

**Approved** correction scope — Use structured authoring and review forms with
local game and position selection. Evidence selection carries the displayed
source revision internally. Authored revisions retain the prior proposal and
decision history. A diagnostic preview uses the same assessment as recording
under a consistent read transaction. It creates no assessment or confirmation
record. The committed review still checks the current state in its write
transaction. Compare objective snapshot findings only within the same stored
scope and report current source availability separately.

### Stage 09.6 — Weaknesses Overview UX Review

**Approved** — The user rejected the current Weaknesses overview UX and
approved the adaptive v3 design direction. Apply the mandatory
[UX Principles](UX_PRINCIPLES.md) to the corrected overview and its review.

The initial approval covered design direction. The user subsequently authorized
implementation in [Stage 09.6.6](ROADMAP.md#stage-096-breakdown--approved-sequence).
The later acceptance decision is recorded below.

**Approved** — ChessForge organizes chess development. The adaptive design
uses Overview, Insights and an Adaptive Card to move from training focus to
evidence to a contextual next action. Use stored reviews and compatible scope
selection to prepare the experience. Retain the approved evidence, validation,
experimental intervention and explicit decision rules. See the
[adaptive UX contract](WEAKNESSES_UX.md#stage-0966--adaptive-weaknesses-ux).

## Coach-assisted training and Training Context Export v2

**Approved** — The user rejected the implemented 09.6.6 UX and suspended further Weaknesses development. Existing functionality remains available. Prioritize a file-based coach-assisted training loop in the existing Training workspace.

The version 2 context combines effective finalized training history with existing Performance and descriptive weakness observations. The analytics share one local corpus and use the established Performance dashboard selection rules. The original v2 draft included references to local games, sources, runs and positions. The compact v2 revision replaces them with cohort-level statistics and retains training history. The user deferred on-demand Evidence Export pending demonstrated coaching needs. The [interchange contract](TRAINING_PLAN_IMPORT.md#context-contract) preserves the version 1 context fields, privacy filtering and training-plan version 1 import.

## Guided Training Stage 1

**Approved** scope. Reuse the Training Planner's versioned exercise definitions
and the Training Session's execution and record endpoints. Give the guided
execution document its own version and optimistic revision so concurrent
record writes can be checked independently of timer and queue commands.
Keep guided observations on the execution snapshot so calendar corrections
can retain them while changing ordinary outcomes.

Use one backend registry for versioned scenario steps. Resolve the saved
scenario version for active sessions and history. Derive step metadata for
the frontend from that registry and persist only the execution progress.
