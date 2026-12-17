# Skill Tree Design

## Status and Scope — Approved

Stage **06 — Skill Tree Design** is completed. This document records approved functional concepts, Proposed catalogue examples and review defaults, and TBD assessment/scheduling details. See the [roadmap](ROADMAP.md) for implementation status and [MVP 0.1](MVP.md) for release scope.

Stage 07 approves the stack and MVP 0.1 in ARCHITECTURE.md and MVP.md; Skill Tree, competency testing, and automated spaced repetition are excluded from 0.1. Later detailed release assignments remain Proposed/TBD. This document does not authorize implementation. Preserve the approved [UX/UI](UX_UI.md), [Training Planner](TRAINING_PLANNER.md), [Gamification](GAMIFICATION.md), and [Game Analyzer](GAME_ANALYZER.md) specifications.

## Purpose — Approved

The Skill Tree represents demonstrated chess competencies, identifies knowledge gaps, supports systematic skill development, and provides evidence-based inputs to training planning.

Keep competency mastery, diagnostic training priority, competitive rating, and gamification XP independent. Insufficient assessment evidence is not evidence of poor proficiency.

## Competency Structure — Approved

Eight main branches:

- Tactics.
- Calculation.
- Openings.
- Strategy.
- Endgames.
- Time Management.
- Advantage Conversion.
- Defensive Play.

Hierarchy: **Branch → Category → Competency**.

Competencies may have prerequisites and cross-branch relationships. Prerequisites guide learning but do not hard-lock access to advanced material.

## Mastery Levels — Approved

| Level | Name | Meaning |
| --- | --- | --- |
| 0 | Unassessed | Insufficient assessment evidence. |
| 1 | Introduced | Exposure to learning material. |
| 2 | Understanding | Demonstrated theoretical understanding. |
| 3 | Practiced | Successful practical application. |
| 4 | Proficient | Consistent performance across different test positions. |
| 5 | Mastered | Durable mastery demonstrated through delayed verification and practical application. |

- Allow direct qualification for higher levels without completing every preceding level.
- Competency levels may decrease following reliable negative reassessment.
- Never award competency levels solely for training duration, completed sessions, or XP.

The level meanings are Approved. Exact evidence thresholds and downgrade criteria remain **TBD**.

## Competency Assessment System — Approved

| Method | Purpose |
| --- | --- |
| Knowledge Test | Theoretical knowledge and conceptual understanding. |
| Practical Test | Application in concrete chess positions. |
| Retention Test | Delayed verification of retained knowledge and skills. |
| Game Evidence | Demonstrated application in actual games. |

Requirements:

- Select assessment methods appropriate to each competency.
- Support direct assessment of experienced players.
- Use engine-based verification where reliable.
- Support manual verification of strategic and interpretative answers.
- Preserve assessment history and supporting evidence.
- Allow reassessment and justified mastery-level reductions.
- Do not require rare positions to occur in actual games as a mandatory condition for mastery.
- Distinguish insufficient evidence from demonstrated lack of proficiency.
- Diagnostic weakness detection may trigger assessment but must not automatically reduce mastery levels.

Exact passing thresholds, sample sizes, assessment intervals, evidence weighting, and downgrade criteria remain **TBD**. Game Evidence is an assessment method, not a requirement for every competency to appear in an actual game.

## Spaced Repetition System

### Functional Requirements — Approved

- Automatically schedule reviews within Daily Missions.
- Maintain separate review schedules for individual positions and competencies.
- Use novel positions to verify transferable understanding rather than memorized solutions.
- Prioritize reviews based on forgetting risk and training relevance.
- Reschedule reviews falling on rest days.
- Respect the user's training budget.
- Do not create mandatory accumulated review debt.
- Preserve review history.
- Use periodic reassessment for mastered competencies.

### Performance-Based Interval Adaptation — Approved

| Result | Interval direction |
| --- | --- |
| Incorrect | Shorten the interval. |
| Correct with assistance | Schedule an early review. |
| Correct with difficulty | Moderately increase the interval. |
| Correct independently | Increase the interval. |
| Repeated mastery | Schedule occasional control assessments. |

### Initial Review Defaults — Proposed

- Review on days **1, 3, 7, 14, 30, and 90 relative to initial learning**.
- Allocate **25% of available training time** to reviews by default, adaptable to individual needs.

These are Proposed values requiring validation, not fixed schedules or approved mandatory allocations. Exact scheduling algorithms, interval calculations, forgetting-risk models, and review-budget adaptation remain **TBD**.

## Skill Tree Integration — Approved

Functional feedback loop:

**Game Analyzer + Assessment System → Skill Tree → Training Engine → Daily Mission → Performance Feedback**.

Training selection factors:

- Weakness Priority.
- Competency Level.
- Retention Risk.
- Campaign Relevance.
- Prerequisites.
- Available Resources.
- Training Budget.

Rules:

- Prioritize meaningful weaknesses rather than uniform development of all branches.
- Maintain separate diagnostic priorities and demonstrated competency levels.
- Use identified weaknesses to suggest diagnostic assessments.
- Allow manual training-priority adjustments.
- Respect resource availability and training constraints.
- Initially use ChatGPT to interpret diagnostic reports and prepare structured training plans.
- Later integrate validated diagnostic priorities, competency evidence, and review schedules into the local Training Engine.

Preserve the initial import/manual approach and local operation without mandatory AI APIs. Campaign Relevance does not make campaigns mandatory. The advanced automated planning algorithm, factor weights, and release assignments remain **TBD** or **Proposed**.

## Competencies Module — Approved Product Requirement

Provide an interactive competency radar chart that compares the user’s initial assessed level with their current assessed level. Selecting a competency gives access to its assessment history, supporting evidence and training recommendations. Show missing assessments explicitly and preserve the distinction between unassessed and low mastery.

Competency levels are based on separately defined competency assessments. [Performance statistics](PERFORMANCE_SPECIFICATION.md) describe game outcomes, move quality and clock use. They may link to supporting evidence, while any use in competency assessment depends on the separately approved methodology. Assessment rules for baseline and current levels, radar axes and scale, and rules for producing recommendations remain **TBD**.

## Skill Tree UI — Approved

Within the existing **Skills** navigation entry, provide three views.

### Skills Overview

- Eight competency branches.
- Hierarchical navigation.
- Assessment coverage by branch.
- Filters by mastery level, training priority, and review date.
- Clear distinction between unassessed and poorly mastered competencies.

### Competency Details

- Competency name and description.
- Current mastery level.
- Training priority.
- Last assessment.
- Next scheduled review.
- Assessment history and available performance metrics.
- Supporting game positions.
- Available exercises.
- Learning resources.
- Direct access to assessments and exercises.

### Review Queue

- Upcoming reviews and assessments.
- Review type.
- Scheduled date.
- Estimated duration.
- Integration with Daily Mission.

Do not require manual review-queue management. Do not present a single aggregate percentage as overall chess strength. Hide unavailable statistics and preserve previously approved UX/UI conventions, including release-dependent module availability and diagnostics outside onboarding.

## Competency Catalogue

### Structure and Extensibility — Approved

- Built-in competency catalogue.
- Stable competency identifiers.
- Extensible hierarchy.
- Preserve historical progress when the catalogue changes.
- Personalized opening repertoire.
- Many-to-many relationships between exercises and competencies.
- User-defined competencies.
- Separate material difficulty from demonstrated mastery.

### Initial Category Examples — Proposed

These are initial examples, not an exhaustive or fixed catalogue.

| Branch | Example categories |
| --- | --- |
| Tactics | Forks, pins, skewers, discovered attacks, overloading, deflection, removal of defenders, mating patterns, threat recognition. |
| Calculation | Candidate moves, forcing moves, visualization, calculation depth, final-position evaluation, variation elimination. |
| Openings | Opening principles, White repertoire, Black repertoire, move orders, typical plans, pawn structures. |
| Strategy | Positional imbalances, pawn structures, piece activity, space, weak squares, prophylaxis, exchanges, planning. |
| Endgames | Basic checkmates, pawn endgames, rook endgames, knight endgames, bishop endgames, queen endgames, mixed-material endgames. |
| Time Management | Time allocation, critical-position recognition, decision-making pace, time-pressure management. |
| Advantage Conversion | Conversion of material and positional advantages, simplification, restriction of counterplay. |
| Defensive Play | Active defense, counterplay, king defense, inferior endgame defense, drawing mechanisms. |

Example individual endgame competencies:

- Opposition.
- Key Squares.
- Rule of the Square.
- Pawn Breakthrough.
- Triangulation.
- Lucena Position.
- Philidor Position.
- Active Rook.
- Cutting Off the King.
- Rook Behind Passed Pawn.
- Same-Colored Bishops.
- Opposite-Colored Bishops.
- Wrong-Colored Bishop.

The final catalogue and competency-specific assessment criteria remain **TBD**.

## Competency Conceptual Model — Approved

Each competency supports:

- Unique ID.
- Name.
- Description.
- Category.
- Difficulty.
- Prerequisites.
- Assessment Criteria.
- Learning Resources.
- Exercise Pool.
- Diagnostic Tags.

Keep competency definitions separate from user-specific mastery records, assessment evidence, and review histories. Technical schemas and persistence mechanisms remain **TBD**.

## Design Integrity — Approved

- Apply all five [overarching ChessForge principles](VISION.md#overarching-product-principles--approved).
- Preserve previously approved UX/UI, Training Planner, Gamification, and Game Analyzer requirements.
- Keep XP, rating, diagnostic priority, and mastery independent.
- Do not fabricate competency evidence or unsupported chess evaluations.
- Keep training personalized and compatible with the user's available time.
- Avoid administrative overhead and mandatory review debt.
- Keep the system generalized for different users.
- Distinguish Approved, Proposed, and TBD decisions.

## Open Decisions

- **Proposed:** initial review days 1/3/7/14/30/90 relative to learning and a default 25% review allocation; both require validation.
- **Proposed:** initial catalogue examples and advanced automated planning approaches/release assignments.
- **TBD:** passing thresholds, sample sizes, assessment intervals, evidence weighting, and downgrade criteria.
- **TBD:** exact scheduling algorithm, interval calculations, forgetting-risk model, and review-budget adaptation.
- **TBD:** advanced planning algorithm and factor weights, final catalogue, and competency-specific criteria.
- **Approved:** stack, conceptual SQLite/SQLAlchemy/Alembic persistence direction, and MVP 0.1 boundaries in ARCHITECTURE.md, DATA_MODEL.md, and MVP.md.
- **TBD:** release-specific schemas/persistence details, later detailed release assignments, and exact dependency versions/compatibility.
