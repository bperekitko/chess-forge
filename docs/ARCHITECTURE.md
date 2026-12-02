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

## Candidate Technologies — Proposed

| Area | Candidate | Intended role |
| --- | --- | --- |
| Frontend | React and TypeScript | Browser interface |
| Backend | Python and FastAPI | Local application services |
| Storage | SQLite | Local persistent data |
| Chess tooling | python-chess | Chess-related processing |
| Analysis engine | Stockfish | Game and position analysis |
| External game source | Public Chess.com API | Import games from Chess.com |

These are candidates supplied in the brief, not approved dependencies. Availability, compatibility, API behavior, and suitability have not been evaluated in this documentation task.

## Data and Analysis Boundaries — Approved Principles

- Keep real user data separate from demonstration data.
- Do not hardcode a specific account, rating, training schedule, tournament goal, or campaign.
- Preserve the distinction between engine analysis, heuristic interpretation, and hypotheses about mistakes.
- Never fabricate missing data or unsupported position evaluations.
- Keep consistency rewards and gamification levels separate from rating and competence assessment.
- Apply approved event/reward rules in [Gamification Design](GAMIFICATION.md). Historical corrections trigger XP recalculation; prevent duplicate rewards for the same event. Keep lifetime XP, levels, and achievements across campaigns; streak loss does not reset them.

## Open Architecture Questions — TBD

- Final frontend, backend, storage, and chess-tooling choices.
- Supported operating systems, local startup, packaging, and process lifecycle.
- Storage and use of the approved initial setup fields; detailed validation and persistence rules.
- Technical mechanisms for localhost-only access, automatic settings saving, history preservation, and future localization.
- Technical data model for the approved training hierarchy, template/execution separation, original-plan preservation, and session recovery; remaining module boundaries.
- Technical mechanisms for local mission generation, resource-availability checks, and book/course progress tracking.
- Technical mechanisms for reward deduplication, correction-triggered XP recalculation, and lifetime progression; exact correction/overlap rules and progression formulas remain TBD.
- Offline data availability and handling of unavailable external resources.
- Chess.com and PGN import behavior, including repeated imports and error handling.
- Training-plan import format, validation, and handling of invalid input.
- Data export format and backup/restore strategy.
- Stockfish integration, analysis settings, execution model, and result storage.

Record significant approved architecture choices in [Decisions](DECISIONS.md). No architecture choice here authorizes implementation.
