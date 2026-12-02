# Architecture

## Status

This document records approved technical constraints and proposed implementation candidates. No stack, framework, schema, API contract, or deployment mechanism has been selected. Do not install dependencies or initialize an application during the current documentation stage.

## Technical Direction — Approved

- A local web application accessed through a browser.
- Single-user, localhost-only access without registration or authentication.
- Local data storage.
- Automatically saved configuration changes must preserve training history.
- Each user supplies their own information during initial setup. Supported operating systems are TBD.
- Local-first operation, with basic functions available offline.
- No mandatory cloud services or paid APIs.
- Support for data import/export, backups, and structured training-plan imports from ChatGPT.
- Simple, maintainable, modular architecture with clear responsibilities.

The exact offline baseline and operational details remain **TBD**. External game retrieval and online learning resources need an explicit distinction from offline functionality.

The approved **Own Your Data** principle requires locally stored training data under the user's control. The other overarching principles are defined in [Vision](VISION.md#overarching-product-principles--approved). Stage 02 is completed; [UX/UI Design](UX_UI.md) records approved interaction and access constraints, including an English-first interface with future localization support. The [Roadmap](ROADMAP.md) retains Proposed future release scopes; neither document selects a stack or approves implementation contracts.

## Training Responsibilities and Data Boundaries — Approved

[Training Planner Design](TRAINING_PLANNER.md) separates program management, scheduling, and session execution (Training Planner) from generation and personalization (Training Engine). The engine must operate locally without mandatory AI APIs. These responsibilities do not select services, processes, frameworks, or a stack.

Initially support structured ChatGPT plan imports and manual configuration. Separate reusable exercise templates from individual executions and store execution results independently. Preserve training history, original plans, and actual execution when plans or sessions change. Campaigns are optional; general improvement must work without one.

Technical schemas, import validation, detailed generation/adaptation algorithms, and release assignments remain TBD or Proposed as documented in the planner design.

## Game Analysis Boundaries and Integration — Approved

[Game Analyzer Design](GAME_ANALYZER.md) defines Game Importer, Game Database, Analysis Engine, Performance Analyzer, Time Analyzer, Weakness Detector, and Training Extractor as functional boundaries, not deployment units. Keep the chess Analysis Engine distinct from the program-generating Training Engine.

Use local Stockfish via UCI. Detect an existing installation, allow downloads from an official source if unavailable, support updates in settings, configure CPU threads/memory, and respect engine licensing. Analysis works offline after installation without mandatory external analysis services or paid APIs. Exact installation/update and technical integration mechanisms remain TBD; do not install Stockfish during this stage.

Approved game sources are the Chess.com public API, Lichess integration, and PGN files including over-the-board games. Separate import/synchronization from analysis; preserve existing data on failed imports and detect duplicates. Separate statistics by time control and online/over-the-board play.

Provide background analysis without blocking training, a persistent pause/resume queue, explicit reanalysis, and avoidance of redundant analysis under equivalent settings. Record engine versions/parameters, normalize player perspective, handle mate scores, and compare comparable analysis settings. Initially require user verification of diagnostic recommendations; later pass validated priorities to the Training Engine.

Quick/Standard/Deep depths of 14/18/24 and a 0–100 priority scale are Proposed. Exact thresholds, analytical formulas, priority/confidence rules, persistence/queue mechanisms, and export schemas remain TBD. This approved integration concept does not finalize the frontend/backend/storage stack.

## Competency Definitions and Evidence — Approved

[Skill Tree Design](SKILL_TREE.md) defines Branch → Category → Competency, stable identifiers, an extensible built-in/user-defined catalogue, cross-branch/prerequisite relationships without hard access locks, and many-to-many exercise/competency relationships. Keep competency definitions separate from user-specific mastery records, assessment evidence, and review histories; preserve historical progress across catalogue changes.

The six mastery levels and Knowledge/Practical/Retention Tests plus Game Evidence are functional concepts. Support direct qualification and justified evidence-based reductions, but never lower mastery automatically from diagnostic weakness alone. Material difficulty, mastery, priority, rating, and XP remain separate.

Maintain separate position/competency review schedules integrated with Daily Missions, preserve review history, respect rest and available training time, and avoid mandatory review debt. Initial review days and the 25% budget allocation remain Proposed. Technical schemas/persistence, exact assessment/review algorithms and thresholds, and advanced automated planning weights remain TBD. This does not select technology or change the initial structured import/manual approach.

## Candidate Technologies — Proposed

| Area | Candidate | Intended role |
| --- | --- | --- |
| Frontend | React and TypeScript | Browser interface |
| Backend | Python and FastAPI | Local application services |
| Storage | SQLite | Local persistent data |
| Chess tooling | python-chess | Chess-related processing |

These remain candidates supplied in the brief, not approved dependencies. Stockfish/UCI and the game-source integration concepts are Approved separately above; their technical integration remains TBD. Availability, compatibility, API behavior, and suitability have not been evaluated in this documentation task.

## Data and Analysis Boundaries — Approved Principles

- Keep real user data separate from demonstration data.
- Do not hardcode a specific account, rating, training schedule, tournament goal, or campaign.
- Preserve the distinction between engine analysis, heuristic interpretation, and hypotheses about mistakes.
- Never fabricate missing data or unsupported position evaluations.
- Keep consistency rewards and gamification levels separate from rating and competence assessment.
- Apply approved event/reward rules in [Gamification Design](GAMIFICATION.md). Historical corrections trigger XP recalculation; prevent duplicate rewards for the same event. Keep lifetime XP, levels, and achievements across campaigns; streak loss does not reset them.

## Open Architecture Questions — TBD

- Final frontend, backend, storage, and supporting chess-library choices. Stockfish/UCI is the Approved analysis integration concept.
- Supported operating systems, local startup, packaging, and process lifecycle.
- Storage and use of the approved initial setup fields; detailed validation and persistence rules.
- Technical mechanisms for localhost-only access, automatic settings saving, history preservation, and future localization.
- Technical data model for the approved training hierarchy, template/execution separation, original-plan preservation, and session recovery; remaining module boundaries.
- Competency catalogue/identifier persistence, many-to-many exercise relationships, separate mastery/evidence/review records, and preservation of history across catalogue changes.
- Exact assessment thresholds, evidence weighting/downgrade rules, review/forgetting-risk algorithms, interval calculations, and review-budget adaptation.
- Technical mechanisms for local mission generation, resource-availability checks, and book/course progress tracking.
- Technical mechanisms for reward deduplication, correction-triggered XP recalculation, and lifetime progression; exact correction/overlap rules and progression formulas remain TBD.
- Offline data availability and handling of unavailable external resources.
- Detailed Chess.com/Lichess/PGN synchronization, duplicate detection, and error-handling mechanisms within the Approved importer behavior.
- Training-plan import format, validation, and handling of invalid input.
- Analytical export schemas, remaining/full-data export formats, and backup/restore strategy; Markdown/JSON/CSV/PGN analytical formats are Approved.
- Exact Stockfish installation/update and UCI integration mechanisms, analysis queue persistence, result storage, and equivalent-setting detection. Depth profiles remain Proposed.
- Detailed metric/threshold formulas, analytical export schemas, and traceability from reports/exercises to source games and positions.

Record significant approved architecture choices in [Decisions](DECISIONS.md). No architecture choice here authorizes implementation.
