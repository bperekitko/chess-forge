# Requirements

Status definitions are maintained in the [README](../README.md#status-conventions). This document separates approved direction from the proposed target feature set. Stage 07 approves the stack and MVP 0.1 in [Architecture](ARCHITECTURE.md) and [MVP](MVP.md). The functional concepts below remain subject to those release boundaries; future detailed delivery scopes remain Proposed/TBD.

## Current Work Scope — Approved

- Stage 08.1 Project Foundation and stage 08.3 Onboarding & Profile were accepted by the user. Stage 08.2 passed code review and awaits visual acceptance.
- The user accepted stage 08.4.1 Training Library after code review and nine manual checks. Stage 08.4.2 Training Planner passed all 11 manual acceptance tests and was accepted by the user. Stages 08.4.3 and 08.5 were accepted. Stage 08.6 Calendar & History was accepted after code review, CI and all nine manual checks. Stage 08.7 Dashboard & Streak, including Bonus Mission, passed code review, CI and all 12 manual checks and was accepted. Stage 08.8 Backup & Recovery is implemented and awaits code review and user acceptance. Stage 08.9 and later require separate authorization.

The [manual planner](TRAINING_PLANNER.md#stage-0842-manual-planner--implemented) implements program scheduling, reusable exercise snapshots, Library access checks, recurring and date-specific budgets, and Overview's read-only current mission. Acceptance for future import and execution remains with their respective stages.

## Product Constraints — Approved

| ID | Requirement |
| --- | --- |
| R-01 | Provide a local web application for personal chess training, accessible through a browser. Target Linux, Windows, and macOS; Ubuntu is the initial development/test environment and official support requires validation on each platform. |
| R-02 | Follow a local-first approach: basic functions must work without internet access. The offline/online boundary is Approved in ARCHITECTURE.md, with feature availability limited by release scope. |
| R-03 | Do not require cloud services or paid APIs. |
| R-04 | Support the daily flow: view what to train, for how long, and with which tool or material; open the resource, complete training, record results, and update progress. |
| R-05 | Use the training availability supplied by each user rather than a fixed training duration or weekday schedule. Keep training time separate from time spent playing games. |
| R-06 | Minimize actions needed to start and finish training. |
| R-07 | Support data import and export. Game import sources and analytical export formats are Approved in GAME_ANALYZER.md; exact schemas, remaining formats, and full-data interchange scope are TBD. |
| R-08 | Support SQLite Backup API snapshots in portable ZIP archives with managed files/version manifest; apply the configurable backup policy and integrity/pre-restore protection in ARCHITECTURE.md. Basic backup/restore is included in 0.1; exact procedures remain TBD. |
| R-09 | Import ChatGPT-prepared plans through versioned JSON files in 0.1. Validate structure, references, resource access and budget; preview and require user approval before scheduling. Invalid imports must preserve data. Exact schemas and validation details remain TBD. |
| R-10 | Do not prescribe a shared first campaign. Campaign setup is optional and covers the user's goal, target date, and preferred time control. Detailed campaign behavior is TBD. |
| R-11 | Use the approved four-step onboarding: player profile, configurable training schedule, optional campaign, and summary. Target under two minutes; keep all configuration editable and exclude skill diagnostics. Local profile validation is implemented in CONFIGURATION.md. Training personalization remains TBD. |
| R-12 | Keep training data stored locally and under the user's control. |
| R-13 | Provide single-user, localhost-only access, without registration or authentication. |
| R-14 | Run the Training Engine locally without mandatory AI APIs. |
| R-15 | Respect user-defined training availability, priorities, and goals. Do not automatically increase the training budget or accumulate missed sessions; preserve history when plans change. |

These constraints describe the intended product. MVP 0.1 delivery is Approved in MVP.md; later detailed boundaries remain Proposed/TBD.

## UX/UI Requirements — Approved

Stage **02 — UX/UI Design** is completed. [UX/UI Design](UX_UI.md) is the detailed specification for the following approved requirements. Approval of UX behavior does not approve MVP inclusion or a delivery version.

| ID | Area | Approved requirement |
| --- | --- | --- |
| UX-01 | Visual design and navigation | Desktop-first; default dark theme with gold accents; minimalist, professional presentation with subtle RPG elements. English initially, with future localization support. Persistent sidebar: Overview, Training, Analysis, Skills, Library, Settings. Hide modules outside the current approved release scope. |
| UX-02 | Dashboard | Prioritize today's training with instructions, planned duration, resources, and one-click start. Show the active campaign, available current rating, streak, weekly goal, and annual GitHub-style heatmap. |
| UX-03 | Active session | Sequential exercises; timer with pause, resume, and early completion; external resource links; automatic duration/exercise recording; optional notes and subjective difficulty; partial completion; minimal manual input. |
| UX-04 | Onboarding | Display name, optional Chess.com username and optional rating; configurable training days and session duration; optional campaign with goal, target date, and preferred time control; configuration summary. No hardcoded profile or schedule. |
| UX-05 | Calendar and history | Weekly/monthly views, annual heatmap, detailed history, clickable days with details and corrections, and completed/partial/missed/planned/rest states. Show current/longest streaks and consistency metrics; planned rest does not break streaks. |
| UX-06 | Progress | Separate consistency, competitive performance/game quality, and demonstrated competencies. Include rating history, baseline comparisons, period filters, and report export. Automatically update statistics when data becomes available; hide unavailable metrics. |
| UX-07 | Settings | Profile, schedule/planned breaks, campaign, appearance/language, engine/integrations, and data management including import/export/backup/restore. Save automatically and preserve history when configuration changes. |

## Training Planner Requirements — Approved

Stage **03 — Training Planner Design** is completed. [Training Planner Design](TRAINING_PLANNER.md) is the detailed specification. These functional approvals do not approve MVP inclusion, release assignments, algorithms, or technology choices.

| ID | Area | Approved requirement |
| --- | --- | --- |
| TP-01 | Responsibilities and hierarchy | Planner manages programs, schedules, and execution; Engine generates/personalizes programs locally. Hierarchy: optional Campaign, Training Phase, Weekly Plan, Daily Mission, Exercise. Support general improvement without a campaign. |
| TP-02 | Personalization inputs and initial approach | Inputs: rating/skill level, goals, available time, target date, competency profile, and weaknesses. Initially use structured ChatGPT plan imports and manual configuration. Missing-data handling and detailed personalization algorithms are TBD; optional onboarding fields remain optional. |
| TP-03 | Exercise system | Separate reusable built-in/user-defined templates from executions and store results independently. Support the approved properties and time-, quantity-, mastery-, study-, analysis-, review-, and assessment-based types. Exercises and competencies have many-to-many relationships. Assessment methods/level meanings are Approved in SKILL_TREE.md; technical schemas and exact assessment algorithms remain TBD. |
| TP-04 | Training Library | Support platforms, books, courses, personal materials, positions, local tools, and videos with category, competencies, skill level, link/reference, availability, free/paid status, and ownership/access data. Support built-in/user resources and book/course progress. Provide a free baseline library; never assign unavailable resources. The basic catalogue and local management are implemented in [Training Library](TRAINING_LIBRARY.md). Catalogue expansion and progress mechanisms are TBD. |
| TP-05 | Daily missions | Use available time, phase, priorities, scheduled reviews, resources, history, and competency level. Prepare missions on scheduled days within budget; allow shortening, rescheduling, and manual changes. Explain assignments, avoid unjustified random selection, preserve history, and do not accumulate missed sessions. Initially execute imported/manual programs; advanced selection and adaptation are later-stage proposals. |
| TP-06 | Session execution | One-click start; per-exercise timers excluding pauses; overtime without automatic termination; completion by user confirmation or defined criteria. Save on interruption, resume from the last exercise, record skips, allow in-session modification and optional difficulty/notes, and preserve original plans and actual execution. |
| TP-07 | Session statuses | Planned, In progress, Completed, Partial, Missed, Rescheduled. Calendar activity states remain separately defined in UX-05. Streak event effects and proportional daily XP are Approved in GAMIFICATION.md; detailed mapping, daily aggregation, and rescheduling edge cases remain TBD. |

## Gamification Requirements — Approved

Stage **04 — Gamification Design** is completed. [Gamification Design](GAMIFICATION.md) is the detailed specification. These rules and concepts do not approve delivery versions or MVP scope. Example achievements are **Proposed**; exact formulas, catalogue details, and edge cases remain **TBD**.

| ID | Area | Approved requirement |
| --- | --- | --- |
| GM-01 | Principles | Reward meaningful consistency without mandatory additional training time. Keep XP and gamification levels independent of chess rating and demonstrated competence; preserve all five product principles. |
| GM-02 | Streaks | Completed session: +1 training day. Partial completion at least 50%: preserve without incrementing; below 50% or missed training: break. Scheduled rest/vacation: preserve. Additional completed training on rest: +1 day. Same-week rescheduling: preserve upon completion. No purchasable/unlockable freezes; streak loss does not reset XP, levels, or achievements. |
| GM-03 | Consistency metrics | Current Streak, Longest Streak, Weekly Completion, Monthly Consistency, Perfect Weeks, Total Training Time, Lifetime Sessions. Monthly Consistency measures completed scheduled sessions relative to scheduled sessions. Detailed aggregation remains TBD. |
| GM-04 | XP | Daily XP proportional to completion: 100/75/50/25 XP for 100/75/50/25%. Full weekly plan: +100; achievement/milestone: +50–500. Ordinary competitive games and rest: 0. Persist across campaigns; no extra XP for artificially extended sessions or XP loss from streak loss. Recalculate after historical corrections and prevent duplicate rewards for the same event. Detailed correction/deduplication/overlap rules remain TBD. |
| GM-05 | Levels | Lifetime XP determines levels with progressively increasing requirements and no campaign resets. Display level, lifetime XP, and next-level progress. Levels are not competence or official titles; formula and rank names remain TBD. |
| GM-06 | Achievements | Consistency, Dedication, Chess Mastery, Campaign. Evidence-based automatic unlocking; one-time/multi-tier awards; additional XP; cross-campaign persistence; personalized milestones; extensible catalogue. Mastery requires verified competence under the Approved Skill Tree assessment model. Exact achievement catalogue/thresholds/rewards and competency-specific verification thresholds remain TBD. |
| GM-07 | Challenges | Optional/personalized; at most three active; automatic progress; no failure penalties; prefer existing training budget and require no extra time. Do not reward excessive games or artificially easy exercises. Initial XP: Weekly 100, Skill 150, Focus 200, Monthly 300, Boss Battle 500. Tournaments may be campaign Boss Battles. Definitions, eligibility, completion criteria, and overlapping rewards remain TBD. |
| GM-08 | Exclusions | No virtual currencies, virtual shops, social leaderboards, randomized rewards, or paid streak protection. |

## Game Analyzer Requirements — Approved

Stage **05 — Game Analyzer Design** is completed. [Game Analyzer Design](GAME_ANALYZER.md) is the detailed specification. Functional approval does not approve delivery versions or MVP scope. Depth profiles and a 0–100 priority scale are **Proposed**; exact metrics, thresholds, schemas, and installation mechanisms remain **TBD**.

| ID | Area | Approved requirement |
| --- | --- | --- |
| GA-01 | Functional boundaries | Game Importer, Game Database, Analysis Engine, Performance Analyzer, Time Analyzer, Weakness Detector, Training Extractor. These are responsibilities, not deployment decisions. |
| GA-02 | Import and storage | Chess.com public API, Lichess, and PGN including over-the-board games. Configurable initial sample, default latest 100 rated Rapid games; incremental startup/manual synchronization; duplicates, filters, and per-game diagnostic exclusions. Store original PGN/moves and available metadata/clock/notes. Separate import from analysis, preserve data on failure, and separate statistics by time control and online/over-the-board play. |
| GA-03 | Local engine | Stockfish via UCI; detect existing installation, allow official-source download if absent, updates in settings, CPU/memory controls, offline analysis after installation, licensing compliance, no mandatory external analysis services or paid APIs. Exact installation/integration mechanisms TBD. |
| GA-04 | Analysis workflow | Standard analysis, critical-position detection, deeper MultiPV verification, validated results. Record evaluations, best move/PV, selected MultiPV, centipawn loss, WDL, classification, phase, available clocks/thinking time. Background processing, persistent pause/resume queue, explicit reanalysis, equivalent-setting reuse, engine version/parameters, player-perspective normalization, mate handling, and comparable-setting comparisons. Prefer WDL-change classification supplemented by centipawns; WDL is an engine-model estimate. |
| GA-05 | Performance | Measure centipawn loss, WDL deterioration, errors, opening snapshots/errors, middlegame/endgame quality, conversion, recovery, opponent-relative results, and trends. Phase classification uses position/material rather than move number alone. Compare compatible controls/settings, account for sample size/error opportunities, distinguish quality from results, avoid unsupported conclusions, and expose supporting evidence. Exact metrics/formulas TBD. |
| GA-06 | Time management | Analyze move/phase/critical-position time, pressure/prolonged/rapid-decision errors, time-quality relationships, and forfeits. Account for increments, time control, complexity, WDL/evaluation; exclude missing/unreliable clocks. Provide move-by-move clock visualization with significant errors. Separate observations from cognitive/psychological hypotheses; thresholds/classifications TBD. |
| GA-07 | Weaknesses | Evaluate tactical awareness, calculation, openings, strategy, endgames, time management, conversion, and defense using frequency, severity, confidence, trainability, trend, and evidence. Rank priorities with explanations, samples, confidence, and position links. No cognitive diagnosis from engine evaluations alone; initially require user verification, later supply validated priorities to Training Engine. Priority scores are not competency levels. |
| GA-08 | Training extraction | Verify critical positions with deeper analysis, generate exercises, store in personal Puzzle Bank, assign through Training Engine, record performance/reviews. Preserve FEN/game/original move/variations/evaluations/available clocks. Accept equivalent solutions, reject ambiguous automatic tactics, hide mistakes/solutions during training, prioritize weaknesses, record accuracy/time/reviews, and support manual creation/editing/approval. Require human verification for unreliable strategic explanations. Apply Approved review/assessment concepts in SKILL_TREE.md; exact algorithms and competency-specific criteria remain TBD. |
| GA-09 | Analysis UI | Within Analysis: Overview, Games, Performance, Weaknesses, Reports. Counts, queue/progress, profile, priorities, filterable games, interactive board, move analysis, evidence drill-down, historical comparisons, report generation/export. Hide unavailable statistics. |
| GA-10 | Reports | Initial Audit, Monthly Review, Campaign Review, Tournament Review, Custom Report. Export Markdown for ChatGPT, JSON analytical data, CSV statistics, PGN games/positions with variations. Include methodology, samples, engine version/settings, and limitations; compare historical reports and initially require approval of recommendations. Exact schemas TBD. |
| GA-11 | Integrity | Distinguish engine results, heuristics, and hypotheses; trace evidence to source games/positions; never fabricate data/evaluations; correlation is not causation. Keep diagnostic priority, competence, and XP distinct and preserve earlier design constraints. |

## Skill Tree Requirements — Approved

Stage **06 — Skill Tree Design** is completed. [Skill Tree Design](SKILL_TREE.md) is the detailed specification. Functional approval does not approve MVP boundaries, final releases, or technical schemas. Initial catalogue examples, review days 1/3/7/14/30/90, and a default 25% review allocation are **Proposed**, requiring validation; exact algorithms and assessment thresholds remain **TBD**.

| ID | Area | Approved requirement |
| --- | --- | --- |
| SK-01 | Purpose and structure | Represent demonstrated competencies, knowledge gaps, and evidence for training. Eight branches: Tactics, Calculation, Openings, Strategy, Endgames, Time Management, Advantage Conversion, Defensive Play. Branch → Category → Competency; cross-branch/prerequisite relationships guide learning without hard-locking advanced material. Keep mastery, priority, rating, and XP independent. |
| SK-02 | Mastery levels | 0 Unassessed, 1 Introduced, 2 Understanding, 3 Practiced, 4 Proficient, 5 Mastered, with meanings in SKILL_TREE.md. Allow direct higher qualification and justified reductions after reliable negative reassessment. Never assign levels solely from duration, sessions, or XP. |
| SK-03 | Assessment | Knowledge Test, Practical Test, Retention Test, Game Evidence, selected appropriately. Direct assessment for experienced users; reliable engine/manual interpretative verification; preserve history/evidence; allow reassessment and justified reductions. Rare game positions need not occur in actual games for mastery. Distinguish missing evidence from low proficiency; diagnostic weaknesses can suggest assessments but cannot automatically reduce mastery. Exact thresholds, samples, intervals, weights, and downgrade criteria TBD. |
| SK-04 | Reviews | Automatically schedule position and competency reviews separately within Daily Missions. Use novel positions; prioritize forgetting risk/relevance, reschedule rest days, respect budget, preserve history, and create no mandatory review debt. Periodically reassess mastered skills. Incorrect shortens intervals; assistance prompts early review; difficult success moderately increases intervals; independent success increases them; repeated mastery prompts occasional control assessments. Exact algorithms/default validation TBD. |
| SK-05 | Integration | Game Analyzer + Assessment System → Skill Tree → Training Engine → Daily Mission → Performance Feedback. Factors: Weakness Priority, Competency Level, Retention Risk, Campaign Relevance, Prerequisites, Available Resources, Training Budget. Prioritize meaningful weaknesses, allow manual priorities, and respect resources/time. Initially use ChatGPT-interpreted reports and structured plans; later integrate validated priorities/evidence/reviews locally. Advanced algorithms, weights, and releases TBD or Proposed. |
| SK-06 | Skills UI | Skills Overview: hierarchy, eight branches, assessment coverage, mastery/priority/review filters, unassessed/proficiency distinction. Competency Details: description, mastery, priority, assessment/review dates, history/metrics, game positions, exercises, resources, direct assessment/exercise access. Review Queue: reviews/assessments, type/date/duration and Daily Mission integration without mandatory manual management. No aggregate percentage as overall chess strength; hide missing statistics. |
| SK-07 | Catalogue | Built-in and user-defined competencies, stable identifiers, extensible hierarchy, historical progress preservation, personalized opening repertoire, many-to-many exercise links, and material difficulty separate from mastery. Initial examples are Proposed; final catalogue TBD. |
| SK-08 | Conceptual model | Unique ID, Name, Description, Category, Difficulty, Prerequisites, Assessment Criteria, Learning Resources, Exercise Pool, Diagnostic Tags. Separate definitions from user mastery, evidence, and review histories. Technical schemas/persistence TBD. |

## Technical and MVP Requirements — Approved

Stage **07 — Technical Architecture** is completed. Architecture, Data Model, MVP, and Testing contain the detailed approved specifications.

| ID | Area | Approved requirement |
| --- | --- | --- |
| AR-01 | Stack and reproducibility | Use the stack in ARCHITECTURE.md, pinned versions and reproducible installations. Verify exact versions/compatibility before implementation and licensing before distribution. |
| AR-02 | Application structure | One repository; separate React frontend/FastAPI backend via REST in a modular monolith, five conceptual layers, explicit module/data ownership, isolated integration adapters. No Docker, Redis, or microservices for MVP. Conceptual directories are not instructions to create empty scaffolding. |
| AR-03 | Persistence | Embedded SQLite, SQLAlchemy, Alembic, WAL, foreign keys/uniqueness, primary domain UUIDs, appropriate indexes/transactions, UTC timestamps and appropriate local calendar dates. Preserve authoritative histories, original plans, PGN/FEN, genuinely missing data, traceable XP and versioned analysis. Keep user data outside repo/install directory. Incremental schemas only; see DATA_MODEL.md. |
| AR-04 | Integrations and offline operation | File-based versioned JSON ChatGPT plan import; no direct OpenAI API dependency. Public username/game-source adapters, external links and retained offline data; no automatic private-data transmission. Verify API contracts before implementing each integration. Stockfish and live game synchronization are excluded from 0.1. |
| AR-05 | Lifecycle and security | Loopback backend, cross-site request protection, request validation, instance control, interruption recovery, logs and safe shutdown. Installation/launch scripts and initial Ubuntu validation for MVP. Explicitly approved updates from GitHub Releases, pre-update/migration backup, preserved settings/history, compatible rollback; exact mechanisms TBD. |
| AR-06 | Backup and recovery | SQLite Backup API consistent snapshots including WAL, portable ZIP/database/managed files/version manifest, validation, pre-restore backup, configurable location and retention. Include all available user data; exclude code/engine binaries. No mandatory cloud sync; distinguish backups from open exports. Basic 0.1 backup/restore mandatory; full UI/automation incremental. |
| AR-07 | Quality | Approved testing/tooling and GitHub Actions in TESTING.md. Prioritize recoverability and critical rules, use fixtures/mocks for normal API tests, and require applicable tests/lint/types/regressions, documentation, verified integrity and user acceptance. No arbitrary coverage target. |
| AR-08 | MVP 0.1 | Training Foundation scope, exclusions and acceptance criteria in MVP.md are Approved. Basic library, JSON import/manual editing, timers/recovery, calendars/history/streaks, persistence and backup/restore are included. Analysis/synchronization/diagnostic reports, XP/levels/achievements/challenges, Puzzle Bank/reviews/Skill Tree, advanced adaptation, full installers/updater are excluded. |

## Module Catalogue — Release Scope

The table retains the target module catalogue. Training Planner and Training Library concepts are Approved in TP-01–TP-07; UX behavior in UX-01–UX-07; gamification in GM-01–GM-08; Game Analyzer concepts in GA-01–GA-11; Skill Tree/review concepts in SK-01–SK-08. Approved 0.1 delivery is defined exclusively in MVP.md; later detailed boundaries remain Proposed/TBD.

| Module | Intended responsibility |
| --- | --- |
| Dashboard | Today's training, progress, calendar, and key statistics |
| Training Planner | Approved hierarchy: optional campaign, training phase, weekly plan, daily mission, exercise; annual/monthly planning views remain Proposed |
| Habit Tracker | Activity calendar, training streaks, and consistency |
| Gamification | Approved streaks, consistency metrics, XP, levels, achievements, optional challenges, and milestones; exact catalogues and progression formulas remain TBD |
| Game Analyzer | Approved Chess.com/Lichess/PGN import, Stockfish/UCI analysis, performance/time diagnostics, weakness priorities, exercise extraction, and reports |
| Skill Tree | Approved eight-branch competency hierarchy, mastery levels, assessment system, Skills views, and extensible catalogue/model; exact thresholds and schemas TBD |
| Training Library | Books, courses, tools, materials, and links |
| Puzzle Bank | Training positions, including positions generated from the user's own games |
| Spaced Repetition | Approved separate position/competency reviews within Daily Missions, budget/rest constraints, and performance-based adaptation directions; defaults Proposed and algorithms TBD |
| Progress Tracker | Rating, training, and analytical statistics |
| Campaigns | Long-term goals, tournament preparation, and periodic reviews |

The [Roadmap](ROADMAP.md#release-plan--approved-direction) proposes release assignments for selected capabilities and prioritizes analysis before expanded gamification. MVP 0.1 inclusion/exclusions and acceptance criteria are Approved in MVP.md. Exact later delivery boundaries remain **TBD** pending approval; the long-term module list does not expand 0.1.

## Additional Roadmap Capabilities — Proposed

An adaptive training program and the three planning modes (Manual, Guided, Adaptive) remain **Proposed**; the initial import/manual approach is **Approved**. Initial Audit, analysis diagnostics, reports, and exercise extraction are now Approved functional concepts in GA-01–GA-11. Quick/Standard/Deep depths of 14/18/24 and a 0–100 priority scale are **Proposed**. Detailed algorithms, analytical thresholds, acceptance criteria, and final delivery scope remain **TBD**. Session controls and time accounting are Approved in TP-06 and included in 0.1 as specified in MVP.md. Basic library and JSON import are also included; extended library and automated diagnostics are later work.

## Product Integrity — Approved

Apply the five overarching principles in [Vision](VISION.md#overarching-product-principles--approved).

- Prefer regular, sustainable training according to the user's availability over occasional intense sessions.
- Base training priorities on objective game analysis, identified weaknesses, and periodic progress verification. Apply Approved analytical integrity and initially user-verified recommendations in GAME_ANALYZER.md; detailed formulas and delivery stages remain TBD or Proposed.
- Reward training value; keep mastery, diagnostic priority, rating, and XP independent. Weakness detection may suggest assessment but must not automatically reduce mastery.
- Preserve assessment/review evidence and distinguish insufficient evidence from low proficiency. Keep reviews within available time without mandatory accumulated review debt.
- Do not infer skill mastery from training time alone.
- Do not penalize planned rest or require weekend activity.
- Weekends and planned rest days must not break training streaks; see the [approved streak aggregation rules](GAMIFICATION.md#streak-aggregation-and-rescheduling--approved).
- Base position evaluations on reliable analysis.
- Clearly distinguish engine outputs, heuristics, and hypotheses about mistake causes.
- Do not hide errors or substitute fictitious values for missing data.
- Separate demonstration data from actual user data.

## Open Requirements — TBD

- Exact dependency versions/compatibility and remaining implementation details within the Approved MVP scope. Relevant unresolved acceptance-critical rules must be clarified before implementation.
- Detailed validation of approved onboarding fields and how user information affects training.
- Platform-specific validation and exact packaging/launcher/update/rollback mechanisms for the Approved OS targets.
- Final training/resource/competency catalogues, personalization algorithms, factor weights, exact review scheduling/interval/forgetting-risk/budget-adaptation algorithms, and advanced exercise-selection/adaptation rules. Review constraints and adaptation directions are Approved.
- Exercise-specific completion criteria/result metrics; exact assessment passing thresholds, sample sizes, intervals, evidence weighting, and downgrade criteria; technical template/execution and competency/evidence/review schemas.
- Calendar mapping, daily aggregation, and rescheduling edge cases within the Approved streak event rules.
- Exact XP progression formula and rank names; final achievement catalogue/thresholds/rewards; detailed challenge definitions, eligibility, completion criteria, and reward overlap.
- Reward deduplication and historical correction rules; recalculation on correction and no duplicate rewards remain Approved obligations.
- Competency-specific verification details within the Approved four-method assessment system, plus remaining consistency/progress metric definitions and aggregation. Monthly Consistency retains the approved completed-scheduled-sessions measure.
- Book/course progress-tracking mechanisms, exact diagnostic/audit criteria, analytical formulas, and detailed persistence/recovery mechanisms for approved session behavior.
- Campaign planning, milestone behavior, and success criteria; actual goals, dates, and preferred time controls are user-provided configuration.
- Baseline definitions, exact analytical metrics/thresholds/aggregation, priority/confidence formulas, time-pressure classifications, and analytical export schemas. Markdown/JSON/CSV/PGN analytical export formats are Approved.
- Technical failure/retry handling within the Approved offline/online boundary and exact API contracts verified before each integration.
- Exact versioned JSON plan schemas/reference/validation rules, remaining open-format exports, and detailed backup restore/archive compatibility procedures. The JSON interchange format and SQLite Backup API/ZIP strategy are Approved.
- Technical Stockfish detection/download/update/integration mechanisms, import synchronization/deduplication, persistent analysis queues, and equivalent-setting detection.
- Validation of Proposed depth profiles, the priority scale, initial review days, and review-time allocation; exact spaced repetition algorithms and competency-specific criteria remain TBD after stage 06.

## Current Limitations

The shell displays live backend health. Onboarding and Settings use persisted local configuration as described in CONFIGURATION.md. Functional delivery follows the MVP implementation breakdown. UX/UI, Training Planner, Gamification, Game Analyzer, and Skill Tree behavior are Approved as specified in their design documents. The stage 07 stack, conceptual data direction, backup strategy and MVP scope are Approved. Remaining domain algorithms, detailed schemas/versions/procedures, catalogue details, and later delivery boundaries remain unresolved. Proposed engine depths and review defaults have not been validated. No specific user profile, schedule, or campaign is established as a product default.
