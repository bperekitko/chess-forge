# Roadmap

## Current Stage — Approved

Design stages **02–07** are completed and Approved. Stage **07 — Technical Architecture** approves the stack, modular-monolith architecture, data direction, backup strategy, quality strategy, and **MVP 0.1 — Training Foundation** scope.

The user accepted the MVP application for daily training, including the Application Shell and all D1–D4.4 UI/UX work. D5 closed by explicit manual acceptance. Prior code reviews and successful CI support that decision. The user waived the additional comprehensive D5 automated audit. Stage **08.9 — Final Acceptance & MVP Release** delivers the Ubuntu-validated **v0.1.0** tagged source release. The user approved release under the repository's existing licensing terms.

See the [acceptance and verification record](UI_UX_AUDIT.md#d5--final-uiux-acceptance--approved), [release changes](../CHANGELOG.md), and [installation and update instructions](../README.md#install-and-launch-on-ubuntu). Further development requires separate authorization.

Approved decisions are recorded in [Architecture](ARCHITECTURE.md), [Data Model](DATA_MODEL.md), [MVP](MVP.md), [Testing](TESTING.md), and [Decisions](DECISIONS.md). Earlier user-specific examples remain excluded; users supply their own profiles, schedules, and optional campaign goals.

## Design and Delivery Stages

| Stage | Focus | Outcome or next action | Status |
| --- | --- | --- | --- |
| 00 | Product identity and vision | Name, generalized audience, purpose, and overarching principles. | Approved; direction established. |
| 01 | Documentation | Maintain collaboration rules and the complete documentation set. | Approved; ongoing maintenance. |
| 02 | UX/UI Design | Visual design, navigation, onboarding, dashboard, sessions, history, progress, and settings. | Approved; completed in UX_UI.md. |
| 03 | Training Planner Design | Planner/Engine responsibilities, hierarchy, exercises/resources, missions, and sessions. | Approved; completed in TRAINING_PLANNER.md. |
| 04 | Gamification Design | Streaks, consistency metrics, XP, levels, achievements, challenges, and exclusions. | Approved; completed in GAMIFICATION.md. |
| 05 | Game Analyzer Design | Imports, Stockfish/UCI, diagnostics, extraction, analysis UI, and reports. | Approved; completed in GAME_ANALYZER.md. |
| 06 | Skill Tree Design | Branches, mastery, assessment/reviews, integration, Skills UI, and catalogue/model. | Approved; completed in SKILL_TREE.md. |
| 07 | Technical Architecture | Stack, platforms, modular monolith/REST, conceptual data, integrations, offline operation, lifecycle, backups, testing, and MVP scope. | Approved; completed. MVP dependencies are pinned. Later implementation details remain TBD. |
| 08 | MVP Implementation | Deliver the Approved 0.1 requirements in separately authorized stages. | Complete for v0.1.0. See the acceptance breakdown below. |
| 09 | Further development | Incremental later releases, module integration, validation, and justified optimization. | Proposed; detailed boundaries and acceptance criteria require approval. |

## Stage 08 Implementation Breakdown

| Stage | Focus | Status |
| --- | --- | --- |
| 08.1 | Project Foundation | Accepted by the user after a successful local launch. |
| 08.2 | Application Shell | Code review passed. User visual acceptance confirmed during final MVP acceptance. |
| 08.3 | Onboarding & Profile | Tested and accepted by the user. |
| 08.4.1 | Training Library | Code review and nine manual checks passed. Accepted by the user. |
| 08.4.2 | Training Planner | All 11 manual tests passed. Accepted by the user. |
| 08.4.3 | Training Plan Import | Code review passed and user accepted after importing the first individualized program. |
| 08.5 | Training Session | Code review, CI and all 10 manual checks passed. Accepted by the user. |
| 08.6 | Calendar & History | Accepted after code review, CI and all nine manual checks. |
| 08.7 | Dashboard & Streak | Accepted after code review, CI and all 12 manual checks. |
| 08.8 | Backup & Recovery | Accepted after code review, CI Quality #19 and manual acceptance. |
| Pre-release | Technical Stabilization | Complete. Isolated Ubuntu lifecycle checks and standard quality gates passed. |
| 08.8.2 | Design System and UI/UX | D1–D4.4 accepted. D5 closed by explicit manual acceptance with the additional automated audit waived. |
| 08.9 | Final Acceptance & MVP Release | Accepted by the user. v0.1.0 source delivery verified on Ubuntu. |

## Release Plan — Approved Direction

Version **0.1** scope, exclusions, and acceptance criteria are **Approved** in [MVP](MVP.md). The names and focus below preserve the supplied future direction; versions **0.2–1.0** have **Proposed detailed delivery scopes**, with acceptance criteria and exact boundaries **TBD**. Do not treat future summaries as finalized implementation specifications.

| Version | Name | Focus | Delivery status |
| --- | --- | --- | --- |
| 0.1 | Training Foundation | Daily training/planning, onboarding/settings, JSON plan import, timers/recovery, basic library, calendar/history/corrections, streaks, offline local persistence, scripts, and basic data protection. | Delivered as v0.1.0. See MVP.md for the Approved scope and acceptance criteria. |
| 0.2 | Game Intelligence | Game import, Stockfish, diagnostics, and reports. | Direction retained; detailed scope Proposed and acceptance criteria TBD. |
| 0.3 | Gamification | XP, levels, achievements, challenges, and extended library. | Direction retained; detailed scope Proposed and acceptance criteria TBD. |
| 0.4 | Personal Practice | Personal Puzzle Bank and Spaced Repetition. | Direction retained; detailed scope Proposed and acceptance criteria TBD. |
| 0.5 | Skill Mastery | Skill Tree, competency tests, and mastery verification. | Direction retained; detailed scope Proposed and acceptance criteria TBD. |
| 1.0 | Adaptive Training | Automated personalization and full module integration. | Direction retained; detailed scope Proposed and acceptance criteria TBD. |

The basic library belongs to 0.1; the extended library belongs to future direction. Streaks belong to 0.1 while XP/levels/achievements/challenges are excluded. Structured plan import belongs to 0.1, while automated diagnostics/reports and Stockfish are excluded. Design order does not determine implementation order; analysis precedes expanded gamification in the release direction.

## Remaining Proposed and TBD Decisions

- Dependency and licensing reviews for future changes or bundled distributions.
- Detailed release-specific schemas/cardinalities/constraints and migrations, rather than a full future database schema.
- Future interchange versions.
- Remaining packaging, graphical installation and application updater details.
- Stage 08.8 implements the approved local backup and restore workflow for MVP. Later data types will require archive-format review when their storage is implemented.
- Future feature boundaries/dates/acceptance criteria, advanced planning algorithms/weights, metric formulas, and competency thresholds remain TBD or Proposed.
- Engine depths 14/18/24, priority scale 0–100, review days 1/3/7/14/30/90, 25% review allocation, and initial catalogue examples remain Proposed and require validation.

## Campaign Planning — TBD

Campaigns reflect each user's own goals and context. There is no prescribed first campaign or tournament. Optional campaign setup fields are Approved: goal, target date, and preferred time control; all remain editable. The approved training hierarchy allows a Training Phase without a campaign, supporting general chess improvement. Detailed campaign planning, milestone behavior, exact training content, validation, and review algorithms remain TBD.

## Proposed Collaboration Responsibilities

| Participant | Proposed responsibility |
| --- | --- |
| ChatGPT | Product concepts, training methodology, functional requirements, and data interpretation. |
| Codex | Code architecture, local implementation, integrations, testing, and maintenance when implementation is explicitly authorized. |
| User | Approve decisions, perform training, test the application, and provide feedback. |

This is the responsibility split proposed in the source roadmap. The active task and AGENTS.md govern current work. [Collaboration guidelines](../AGENTS.md)

## Change Management — Approved

Consult the user before significant product decisions. Update this roadmap when changes are agreed and record significant architecture decisions in [Decisions](DECISIONS.md). Approved repository documentation is the source of truth; Proposed and TBD entries are not implementation requirements.
