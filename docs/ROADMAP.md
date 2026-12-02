# Roadmap

## Current Stage — Approved

Work is limited to product design, documentation, and collaboration rules. Application implementation, dependency installation, and framework initialization are outside this stage. The technology stack and MVP scope remain unapproved.

Stages **02 — UX/UI Design** and **03 — Training Planner Design** are **completed and Approved**, as recorded in [UX/UI Design](UX_UI.md) and [Training Planner Design](TRAINING_PLANNER.md). The next stage is **04 — Gamification Design**, including the unresolved effects of partial, missed, and rescheduled sessions on streaks and XP. Work remains limited to design and documentation.

This roadmap incorporates the supplied CHESSFORGE_ROADMAP.md and the principles in [Vision](VISION.md#overarching-product-principles--approved). The source's specific account context, tournament goal, and fixed training schedule are not product requirements. Each user supplies their own information during initial setup.

**Approved** identifies established direction. **Proposed** identifies a working plan awaiting approval. **TBD** identifies unresolved details. Listing a stage or release does not authorize implementation or approve its features as MVP requirements.

## Design and Delivery Stages

The numbering follows the supplied roadmap. Design order does not determine implementation order. Stages 02 and 03 are completed with Approved UX/UI and Training Planner functional decisions. Stage 04 is the agreed next design stage; detailed gamification rules remain TBD. Remaining future stage scopes and the release plan are **Proposed**; final delivery acceptance criteria remain **TBD**.

| Stage | Focus | Scope and intended outcome | Status |
| --- | --- | --- | --- |
| 00 | Product identity and vision | Establish ChessForge's name, purpose, audience, and overarching principles. Users supply their own context and goals. | Approved: name and product direction established; detailed success criteria TBD. |
| 01 | Project documentation | Maintain AGENTS.md, README.md, vision, requirements, architecture, roadmap, and decision register. Keep approved direction distinct from proposals and open questions. | Approved: documentation exists; this task updates it. |
| 02 | UX/UI Design | Approved visual design, navigation, dashboard, active session, onboarding, local access, calendar/history, progress overview, and settings; see UX_UI.md. | Approved; completed. UX approval does not approve MVP scope. |
| 03 | Training Planner Design | Approved Planner/Engine responsibilities, training hierarchy, initial import/manual approach, exercise templates/executions, resource library, mission rules, and session management; see TRAINING_PLANNER.md. | Approved; completed. Planning modes and release assignments Proposed; algorithms and schemas TBD. |
| 04 | Gamification Design | Next: define detailed calendar/streak calculations, XP, levels, and achievements; determine effects of partial, missed, and rescheduled sessions. Preserve approved UX, planned rest, and the separation of activity from mastery. | Approved as the next stage; detailed rules TBD and remaining scope Proposed. |
| 05 | Game Analyzer design | Define Chess.com API and PGN imports, Stockfish analysis, diagnostics, reports, and training positions from the user's own games. Distinguish analytical evidence from interpretation. | Proposed; integration and analysis behavior TBD. |
| 06 | Skill Tree design | Define competencies, tests, mastery criteria, and reviews. Specify how competence is verified independently of XP. | Proposed; assessment and review rules TBD. |
| 07 | Technical architecture design | Evaluate the stack, data model, integrations, and backup/restore approach against the agreed product scope and local-first constraints. | Proposed; technology choices TBD. |
| 08 | MVP implementation | Build a working application for daily training after agreeing on MVP scope and receiving an explicit implementation instruction. | Proposed future stage; not started or authorized. |
| 09 | Further development | Expand and integrate modules, test the agreed behavior, and optimize where justified. | Proposed future stage; scope and timing TBD. |

## Working Release Plan — Proposed

The version scopes below reproduce the supplied working plan in generalized form. They are planning proposals, not approved commitments. Acceptance criteria, delivery dates, and the relationship between version 0.1 and the eventual MVP are **TBD**.

| Version | Proposed scope | Open details — TBD |
| --- | --- | --- |
| 0.1 | Dashboard, calendar, daily training, timer, and streaks | Delivery scope for approved onboarding/planner/session behavior; detailed calendar and streak calculations; MVP boundaries. |
| 0.2 | Game analyzer, Stockfish analysis, and a skill audit | Import scope, analysis settings, diagnostic evidence, reports, and audit criteria. |
| 0.3 | XP, achievements, and the materials library | Reward rules, achievement criteria, and library organization. |
| 0.4 | Personal position bank and spaced repetition | Position sourcing, review scheduling, and result recording. |
| 0.5 | Skill Tree and competence tests | Competency structure, tests, and mastery verification. |
| 1.0 | Adaptive training program and full module integration | Adaptation algorithms, required evidence, integration boundaries, and release criteria. |

The proposed release order prioritizes game analysis before expanded gamification so evidence for individualizing training becomes available early. The design-stage order does not imply the same implementation order. No technology is selected by this plan.

## Coverage and Open Planning Decisions

The target modules remain Dashboard, Training Planner, Habit Tracker, Gamification, Game Analyzer, Skill Tree, Training Library, Puzzle Bank, Spaced Repetition, Progress Tracker, and Campaigns. Proposed releases group related capabilities; they do not assign every target-module responsibility to a version.

- **TBD:** MVP boundaries and acceptance criteria, including the scope of initial setup.
- **TBD:** final release assignments for Progress Tracker, optional Campaigns, and the approved training hierarchy beyond daily missions. The three planning modes and advanced adaptation remain Proposed; the initial approach is structured import and manual configuration.
- **TBD:** delivery stages for data import/export, structured ChatGPT plan imports, backup/restore, and the offline baseline. These remain approved product constraints even though the working release table does not assign them to a version.
- **TBD:** supported platforms, final stack, and detailed technical contracts.
- **TBD:** dates, dependencies, and acceptance criteria for each release.

## Campaign Planning — TBD

Campaigns reflect each user's own goals and context. There is no prescribed first campaign or tournament. Optional campaign setup fields are Approved: goal, target date, and preferred time control; all remain editable. The approved training hierarchy allows a Training Phase without a campaign, supporting general chess improvement. Detailed campaign planning, milestone behavior, exact training content, validation, and review algorithms remain TBD.

## Proposed Collaboration Responsibilities

| Participant | Proposed responsibility |
| --- | --- |
| ChatGPT | Product concepts, training methodology, functional requirements, and data interpretation. |
| Codex | Code architecture, local implementation, integrations, testing, and maintenance when implementation is explicitly authorized. |
| User | Approve decisions, perform training, test the application, and provide feedback. |

This is the responsibility split proposed in the source roadmap. The active task and [AGENTS.md](../AGENTS.md) govern current work; documentation remains the only authorized stage.

## Change Management — Approved

Consult the user before significant product decisions. Update this roadmap when changes are agreed and record significant architecture decisions in [Decisions](DECISIONS.md). Approved repository documentation is the source of truth; Proposed and TBD entries are not implementation requirements.
