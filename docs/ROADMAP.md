# Roadmap

## Current Stage — Approved

Design stages **02–07** are completed and Approved. Stage **07 — Technical Architecture** approves the stack, modular-monolith architecture, data direction, backup strategy, quality strategy, and **MVP 0.1 — Training Foundation** scope.

The user accepted the MVP application for daily training, including the Application Shell and all D1–D4.4 UI/UX work. D5 closed by explicit manual acceptance. Prior code reviews and successful CI support that decision. The user waived the additional comprehensive D5 automated audit. Stage **08.9 — Final Acceptance & MVP Release** delivers the Ubuntu-validated **v0.1.0** tagged source release. The user approved release under the repository's existing licensing terms.

See the [acceptance and verification record](UI_UX_AUDIT.md#d5--final-uiux-acceptance--approved), [release changes](../CHANGELOG.md), and [installation and update instructions](../README.md#install-and-launch-on-ubuntu).

The user accepted **09.0 — Scope & Specification** and completed **09.1 — Game Database & Import** by accepting Stage 09.1.6. The user accepted **09.2.3 — Resource Configuration** after reviewing `586e9555d3c1f40bdd4bd59f899ad88f9ce4cc36` and [Quality #53](https://github.com/bperekitko/chess-forge/actions/runs/48763685224). Stage **09.2.4 — Engine UI/UX** was accepted after review of `bdee09ddcc21917806c95f8f74ec60044775e0a5` and successful CI Quality #55. Engine Foundation (09.2) is fully accepted, including manual acceptance of `f386d5ed712535b631ab8b8fbe740becacfc6dc4` after [CI Quality #58](https://github.com/bperekitko/chess-forge/actions/runs/48792585593). Stage 09.3.1 was accepted after review of `68347acffd713e7e20b4e94c569b9105dfbb19d0` and successful [CI Quality #60](https://github.com/bperekitko/chess-forge/actions/runs/48827032205). Stage 09.3.2 was accepted at `7fb2f00` after CI Quality #62 passed. See the [acceptance report](ENGINE_FOUNDATION_ACCEPTANCE.md).

The user accepted and closed **09.5 — Performance & Time Analytics**. The user accepted **09.6.1 — Methodology Specification** and closed **09.6.2 — Empirical Validation** after [Quality #107](https://github.com/bperekitko/chess-forge/actions/runs/50259609114) passed. Operational rules are **Approved** for observation, descriptive reporting and review-candidate selection in 09.6.3b. The authorized [09.6.2b tactical classifier PoC](LICHESS_CLASSIFIER_POC.md) is complete. ChessForge prioritizes training orchestration, consistency, progress tracking and integration of external chess resources over rebuilding existing chess tools.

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
| 09 | Game Intelligence | Specify and deliver v0.2.0 in the approved sequence. | 09.0 and 09.1 accepted. 09.2.1 accepted. 09.2.2 accepted. 09.2.3 accepted. 09.2.4 implemented and awaiting code review and user acceptance. |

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

The release order and names are **Approved**. [MVP](MVP.md) defines v0.1.0, and [Game Intelligence](GAME_INTELLIGENCE.md) defines the approved boundaries and proposed acceptance criteria for v0.2.0. Beyond the explicit v0.3.0 deferrals, detailed scopes and acceptance criteria for subsequent releases are **TBD**.

| Version | Name | Focus | Delivery status |
| --- | --- | --- | --- |
| v0.1.0 | Training Foundation | Daily training/planning, onboarding/settings, JSON plan import, timers/recovery, basic library, calendar/history/corrections, streaks, offline local persistence, scripts, and basic data protection. | Released. Scope and acceptance criteria recorded in MVP.md. |
| v0.2.0 | Game Intelligence | Game import, synchronization and local storage, Stockfish, game analysis and exploration, performance and time analytics, weakness detection, verified position extraction, and diagnostic reports. | Scope **Approved**. Acceptance criteria **Proposed**. |
| v0.3.0 | Personal Practice | Personal Puzzle Bank, interactive position training, spaced repetition, and automatic training position assignment deferred from v0.2.0. | Deferrals **Approved**. Detailed scope and acceptance criteria **TBD**. |
| v0.4.0 | Gamification | XP, levels, achievements, and challenges. | Release order **Approved**. Detailed scope and acceptance criteria **TBD**. |
| v0.5.0 | Skill Mastery | Skill Tree, competency tests, and mastery verification. | Release order **Approved**. Detailed scope and acceptance criteria **TBD**. |
| v1.0.0 | Adaptive Training | Automated personalization and module integration. | Release order **Approved**. Detailed scope and acceptance criteria **TBD**. |

The future [Competencies module](SKILL_TREE.md#competencies-module--approved-product-requirement) has an **Approved** interactive radar requirement with initial/current comparison and access to history, evidence and training recommendations. Its assessment methodology and detailed delivery scope remain **TBD**.

The basic library, streaks, and structured plan import are part of the released Training Foundation. The extended library remains future work with delivery **TBD**.

## Current priority — Coach-assisted training

**Approved** — Complete the training feedback loop by sharing local training outcomes and aggregate game analysis with a coach, then bringing an agreed plan back through the existing plan import. ChessForge organizes training and tracks its execution.

[Guided Training Stage 1](TRAINING_PLANNER.md#guided-training-stage-1) is authorized for the core execution framework. Later Guided Training stages require separate authorization. The compact [Training Context Export v2](TRAINING_PLAN_IMPORT.md#context-contract) awaits acceptance. Further Weaknesses work is suspended, and Evidence Export is deferred pending demonstrated coaching needs.

## Stage 09 Implementation Breakdown — Approved Sequence

| Stage | Focus | Status |
| --- | --- | --- |
| 09.0 | Scope & Specification | Accepted by the user. See [Game Intelligence](GAME_INTELLIGENCE.md#090--scope--specification). |
| 09.1 | Game Database & Import | Complete and accepted by the user. |
| 09.2 | Engine Foundation | Fully accepted, including manual acceptance after Quality #58. |
| 09.3 | Analysis Pipeline | Accepted, including 09.3.7. |
| 09.4 | Game Explorer | Fully accepted, including 09.4.6 and successful [Quality #88](https://github.com/bperekitko/chess-forge/actions/runs/49606457572). |
| 09.5 | Performance & Time Analytics | **Approved** and closed. See the [acceptance report](PERFORMANCE_ACCEPTANCE_REPORT.md). |
| 09.6 | Weakness Detection | Further development suspended. Previously accepted deliverables and existing functionality remain available. |
| 09.7 | Training Position Extraction | Awaiting implementation authorization. |
| 09.8 | Diagnostic Reports | Awaiting implementation authorization. |
| 09.9 | Stabilization & Release | Awaiting implementation authorization. |

### Stage 09.1 Breakdown — Approved

| Stage | Focus | Status |
| --- | --- | --- |
| 09.1.1 | Data Foundation | Accepted by the user after code review, manual regression testing and CI Quality #36. |
| 09.1.2 | PGN Import | Accepted by the user after code review and CI Quality #38. |
| 09.1.3 | Chess.com Integration | Accepted by the user after code review and CI Quality #40. |
| 09.1.4 | Lichess Integration | Accepted by the user after code review and CI Quality #42. |
| 09.1.5 | Import UI/UX | Accepted after code review, successful manual verification and [CI Quality #45](https://github.com/bperekitko/chess-forge/actions/runs/48538751873). |
| 09.1.6 | Acceptance & Integration | Accepted by the user after [Quality #46](https://github.com/bperekitko/chess-forge/actions/runs/48541036778). Stage 09.1 complete. See the [integration audit](TESTING.md#stage-0916-acceptance-and-integration). |

### Stage 09.2 Breakdown — Approved

| Stage | Focus | Status |
| --- | --- | --- |
| 09.2.1 | Engine Discovery & Installation | Accepted after review of `f7be6025` and Quality #48. Full manual installation acceptance is deferred to 09.2.5. |
| 09.2.2 | UCI Engine Service | Accepted after review of `cd95d4077fe81c483edfbfd26c38101c67a0d945` and Quality #50. Full manual engine acceptance is deferred to 09.2.5. |
| 09.2.3 | Resource Configuration | Accepted after review of `586e9555d3c1f40bdd4bd59f899ad88f9ce4cc36` and [Quality #53](https://github.com/bperekitko/chess-forge/actions/runs/48763685224). Recommendation thresholds remain Proposed. Full manual engine acceptance is deferred to 09.2.5. |
| 09.2.4 | Engine UI/UX | Accepted after review of `bdee09ddcc21917806c95f8f74ec60044775e0a5` and successful CI Quality #55. See the [UI audit](UI_UX_AUDIT.md#stage-0924-engine-uiux). |
| 09.2.5 | Acceptance & Integration | Fully accepted after manual verification and Quality #58 for `f386d5ed7`. See the [acceptance report](ENGINE_FOUNDATION_ACCEPTANCE.md). |

### Stage 09.3 Breakdown — Approved

| Stage | Deliverable | Status |
| --- | --- | --- |
| 09.3.1 | Analysis Specification | Accepted after review and Quality #60. Policy v1 is an experimental baseline. See the [specification](ANALYSIS_SPECIFICATION.md) and [calibration](ANALYSIS_CALIBRATION_REPORT.md). |
| 09.3.2 | Analysis Data Foundation | Implemented in `0015_analysis_data`, with review fixes in `0016_analysis_verification`. Accepted at `7fb2f00` with CI Quality #62. |
| 09.3.3 | Analysis Job Queue | Accepted at `2176aef` after CI Quality #65. |
| 09.3.4 | Standard Game Analysis | Accepted at `67831b7` after [CI Quality #69](https://github.com/bperekitko/chess-forge/actions/runs/48963026097). Policy v1 remains experimental. |
| 09.3.5 | Critical Position Analysis | Accepted at `ca6b914` after CI Quality #73. Implemented with experimental policy v1. See [targeted checks and native measurements](TESTING.md#stage-0935-critical-position-analysis). |
| 09.3.6 | Analysis Optimization | Complete. All four substages accepted. |
| 09.3.7 | Acceptance & Integration | Accepted by the user. See the [integration acceptance report](ANALYSIS_INTEGRATION_ACCEPTANCE.md). |

### Stage 09.3.6 Breakdown — Approved

| Stage | Deliverable | Status |
| --- | --- | --- |
| 09.3.6.1 | Resource Optimization | Accepted at `543b630` after CI Quality #75. See the [experiment report](ANALYSIS_RESOURCE_REPORT.md). |
| 09.3.6.2 | Analysis Policy Optimization | Accepted at `644c670` after CI Quality #76. Retain experimental policy v1. See the [experiment report](ANALYSIS_POLICY_REPORT.md). |
| 09.3.6.3 | Evidence Reuse | **Approved**. Accepted at `c875cac` after CI #77 passed. See the [measurement report](ANALYSIS_REUSE_REPORT.md). |
| 09.3.6.4 | ETA & Performance Integration | **Approved**. Accepted at `b25a55e` after CI #78 passed. See the [measurement report](ANALYSIS_PERFORMANCE_REPORT.md). |

### Stage 09.4 Breakdown — Approved

| Stage | Scope | Status |
| --- | --- | --- |
| 09.4.1 | UX Design & Interactive Mockup | **Approved** by the user. `GameExplorerPrototype_v3.html` in the sibling mockups repository governs the Explorer layout. Chessnut by Alexis Luengas (Apache 2.0) is approved for the subsequent board. |
| 09.4.2 | Analysis Overview | **Approved** by the user. Includes corpus coverage, paginated persistent queue controls, phase progress, forecast ranges and engine status. See the [API contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-explorer-backend-contract) and [verification](TESTING.md#stage-0942-analysis-overview). |
| 09.4.3 | Game Library | **Approved** by the user. See the [API contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-explorer-backend-contract) and [verification](TESTING.md#stage-0943-game-library). |
| 09.4.4 | Game Viewer | **Approved** subject to 09.4.5 refinements. See [routing and evaluation](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-viewer-routing-and-evaluation) and [verification](TESTING.md#stage-0944-game-viewer). |
| 09.4.5 | Evidence Inspector & Viewer Refinement | **Approved** by the user. See [viewer contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-viewer-routing-and-evaluation) and [verification](TESTING.md#stage-0945-evidence-inspector-and-viewer-refinement). |
| 09.4.6 | Game Explorer Simplification & Final Integration | Accepted by the user after successful [Quality #88](https://github.com/bperekitko/chess-forge/actions/runs/49606457572) on `af09520`. See [viewer contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-viewer-routing-and-evaluation), [verification](TESTING.md#stage-0946-game-explorer-simplification-and-final-integration) and [09.9 follow-ups](GAME_INTELLIGENCE.md#game-explorer-follow-ups-for-099). |

### Stage 09.5 Breakdown — Approved Sequence

| Stage | Scope | Status |
| --- | --- | --- |
| 09.5.1 | Metric Methodology | **Approved** and complete through 09.5.1.3. |
| 09.5.1.1 | Performance Metric Specification | **Approved** at `06eb5ac` after [Quality #89](https://github.com/bperekitko/chess-forge/actions/runs/49628720914). Methodology subsequently approved in 09.5.1.3. |
| 09.5.1.2 | Empirical Validation | Executed on stored evidence and disposable fixtures. See the [validation report](PERFORMANCE_VALIDATION_REPORT.md) for original results, evidence gaps and candidate definitions. |
| 09.5.1.2b | Chess.com Clock Validation | Archived-clock audit documented in the [Clock Validation Report](CLOCK_VALIDATION_REPORT.md). The archive 10+0 gate is **Approved** in 09.5.1.3. Live validation remains **TBD**. |
| 09.5.1.2c | Empirical Revalidation | **Approved** at `657152b`. See the [revalidation report](PERFORMANCE_REVALIDATION_REPORT.md) and [follow-up refresh](PERFORMANCE_REFRESH_REPORT.md). |
| 09.5.1.3 | Methodology Acceptance | **Approved** and closed. The user accepted the [refresh results and all eight decisions](PERFORMANCE_REFRESH_REPORT.md#decisions-proposed-for-09513). |
| 09.5.2 | Performance Analytics | Implemented and optimized on the frozen validation corpus. The user accepted `d725d19` and closed optimization after [selective invalidation and restore validation](PERFORMANCE_API.md#active-queue-benchmark-after-selective-invalidation). |
| 09.5.3 | Phase Analytics | **Approved** after [Quality #100](https://github.com/bperekitko/chess-forge/actions/runs/50050707430) passed on `666dcd3`. See the [API contract and benchmark](PERFORMANCE_API.md#phase-analytics). |
| 09.5.4 | Time Analytics | **Approved**. See the [archive validation and benchmark](PERFORMANCE_API.md#time-analytics). |
| 09.5.5 | UX Mockup | **Approved**. See the [dashboard UX decisions](PERFORMANCE_SPECIFICATION.md#dashboard-ux--approved-at-0955). |
| 09.5.6 | Dashboard Implementation | **Approved** at `216c52e` with the v3 layout and Understand & Improve dialogs. See the [acceptance report](PERFORMANCE_ACCEPTANCE_REPORT.md). |
| 09.5.7 | Final Acceptance | **Approved** and closed by explicit user acceptance. See the [acceptance report](PERFORMANCE_ACCEPTANCE_REPORT.md). |

### Stage 09.6 Breakdown — Approved Sequence

| Item | Scope | Status |
| --- | --- | --- |
| 09.6.1 | Methodology Specification | Accepted by the user. See the [Weakness Detection specification](WEAKNESS_SPECIFICATION.md). |
| 09.6.2 | Empirical Validation | **Approved** after [Quality #107](https://github.com/bperekitko/chess-forge/actions/runs/50259609114) passed on `37a70d2`. See the [validation report](WEAKNESS_VALIDATION_REPORT.md). Operational rules are **Approved** for observation, descriptive reporting and review-candidate selection in 09.6.3b. |
| 09.6.2b | Lichess Tactical Classifier PoC | [Completed on 100 stored positions](LICHESS_CLASSIFIER_POC.md). Adaptation for review is **Proposed**. |
| 09.6.2c | Aimchess Integration PoC | **Approved** and closed by user acceptance. User-operated live authentication and sync, offline validation of Full Report, Statistics and Home using real provider responses, and period mappings (7, 14, 30, 90, 180, 365 and 0) passed. Local tests and [Quality #112](https://github.com/bperekitko/chess-forge/actions/runs/50469665623) passed. The [acceptance record](AIMCHESS_INTEGRATION_POC.md#acceptance-and-limitations) documents the sandbox read denial, limits on field validation and date alignment, and **TBD** provider methodology and production automation permission. Direct Full Report links are **Proposed** for a future integration. |
| 09.6.3 | Evidence-Based Training Hypotheses | 09.6.3a methodology is **Approved** and passed [Quality #114](https://github.com/bperekitko/chess-forge/actions/runs/50480646740). 09.6.3b is **Approved** after user acceptance and passing CI Quality on `7f728c2`. 09.6.3c is **Approved** after user acceptance and [CI Quality](https://github.com/bperekitko/chess-forge/actions/runs/50484924894) passed on `0f86ceb`. 09.6.3d is **Approved** after user acceptance and [CI Quality](https://github.com/bperekitko/chess-forge/actions/runs/50489995846) passed on `ef36b11`. 09.6.3e is **Approved** after user acceptance at `de8615c`. |
| 09.6.4 | UX Mockup | Completed. All five UX references are **Approved**. See the [UX review](WEAKNESSES_UX.md). |
| 09.6.5 | Dashboard Implementation | **Approved** scope. The structured diagnostic and review workflows were implemented. The user rejected the previous Overview and approved adapting it in 09.6.6. See the [historical implementation notes](WEAKNESSES_UX.md#stage-0965-dashboard-implementation). |
| 09.6.6 | Adaptive UX and Final Acceptance | Implemented adaptive v3 UX rejected by the user. Final acceptance is withheld and further Weaknesses development is suspended. See the [adaptive UX contract](WEAKNESSES_UX.md#stage-0966--adaptive-weaknesses-ux). |

### Stage 09.6.3 Proposed Implementation Sequence

The [09.6.3a methodology](WEAKNESS_SPECIFICATION.md#evidence-based-training-hypotheses--approved-methodology) governs the four implementation stages. 09.6.3b through 09.6.3e are accepted. The user authorized 09.6.4 separately. Detailed practice scheduling belongs to v0.3.

| Item | Scope | Exit evidence |
| --- | --- | --- |
| 09.6.3b | **Approved** scope. Evidence & Observation Engine over existing committed local inputs. | [Contract and replay results](WEAKNESS_SPECIFICATION.md#evidence--observation-engine--0963b). Accepted by the user after CI Quality passed on `7f728c2`. |
| 09.6.3c | **Approved** scope. Local hypothesis persistence with stable identity, competing explanations, evidence links, history and review provenance. See the [decision record](DECISIONS.md#stage-0963c--hypothesis-persistence). | Accepted by the user after CI Quality passed on `0f86ceb`. Fixtures cover idempotency, alternatives, history, interrupted writes, backup and restore. |
| 09.6.3d | **Approved** scope. Persist diagnostic protocols, independent samples and user reviews, experimental interventions, and separate real-game transfer. See the [validation and intervention contract](WEAKNESS_SPECIFICATION.md#stage-0963d--diagnostic-validation-and-intervention-review). | Accepted by the user after CI Quality passed on `ef36b11`. Fixtures cover confidence, outcomes, evidence integrity and recovery. |
| 09.6.3e | **Approved** scope. Continuous local [evidence refresh and priority proposals](WEAKNESS_SPECIFICATION.md#stage-0963e--continuous-evidence-updates-and-priority-proposals) with explicit approval of zero to three active priorities. | Accepted by the user at `de8615c`. Fixtures cover ledger triggers, retries, contradictions, stale validation, approval races, rejection, rollback, migration and restore. |

## Remaining Proposed and TBD Decisions

- Dependency and licensing reviews for future changes or bundled distributions.
- Detailed release-specific schemas/cardinalities/constraints and migrations, rather than a full future database schema.
- Future interchange versions.
- Remaining packaging, graphical installation and application updater details.
- Stage 08.8 implements the approved local backup and restore workflow for MVP. Later data types will require archive-format review when their storage is implemented.
- Future feature boundaries/dates/acceptance criteria, advanced planning algorithms/weights, formulas outside approved methodologies, and competency thresholds remain TBD or Proposed.
- Engine depths 14/18/24, review days 1/3/7/14/30/90, 25% review allocation, and initial catalogue examples remain Proposed and require validation.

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
