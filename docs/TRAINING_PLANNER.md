# Training Planner Design

## Status and Scope — Approved

Stage **03 — Training Planner Design** is completed. This document records approved functional concepts and constraints. Stage **04 — Gamification Design** is also completed; see [Gamification Design](GAMIFICATION.md). Stage **05 — Game Analyzer Design** is completed; see [Game Analyzer Design](GAME_ANALYZER.md). Stage **06 — Skill Tree Design** is completed; see [Skill Tree Design](SKILL_TREE.md). Stage **07 — Technical Architecture** is completed. The next stage is **08 — MVP Implementation**, requiring a separate explicit instruction. Approved stack and release boundaries are in [Architecture](ARCHITECTURE.md) and [MVP](MVP.md).

This functional approval does not authorize implementation. Stage 07 approves the stack and relevant MVP 0.1 planner/session scope in ARCHITECTURE.md and MVP.md. Later detailed release assignments remain **Proposed**; detailed domain algorithms and release-specific technical schemas remain **TBD**. Preserve the approved [UX/UI design](UX_UI.md).

## Training Architecture — Approved

| Component | Responsibility |
| --- | --- |
| Training Planner | Program management, scheduling, and session execution. |
| Training Engine | Generation and personalization of training programs. |

The Training Engine must operate locally without mandatory AI APIs. These are functional responsibilities, not selected technologies or deployment units.

Campaigns are optional and user-defined. Support general chess improvement without a specific campaign. Respect each user's availability, training priorities, and goals.

## Training Plan Hierarchy — Approved

1. Campaign (optional).
2. Training Phase.
3. Weekly Plan.
4. Daily Mission.
5. Exercise.

Do not automatically increase the training budget or accumulate missed sessions. Plan updates must preserve training history.

## Personalization

### Inputs and Initial Approach — Approved

Personalization inputs are:

- Player rating and skill level.
- Training goals.
- Available training time.
- Target date.
- Competency profile and identified weaknesses.

Initially use structured training-plan import from ChatGPT and manual configuration. Stage 07 approves versioned JSON file interchange in MVP 0.1: validate structure, references, resource availability and training constraints, then show a preview for user approval before creating schedules. Invalid imports must not damage existing data. The exact JSON schema/version handling remains TBD. Execute imported or manually defined programs before introducing advanced selection and adaptation. ChatGPT-prepared imports do not require a runtime AI API integration.

These inputs do not make optional onboarding fields mandatory or add skill diagnostics to onboarding. Detailed handling of unavailable personalization inputs remains **TBD**; do not fabricate missing data.

### Planning Modes — Proposed

| Mode | Proposed approach |
| --- | --- |
| Manual | Manually defined or imported training programs. |
| Guided | Rule-based personalization using training templates. |
| Adaptive | Adjustments based on game analysis and competency assessments. |

The three-mode model and release assignments remain **Proposed**. Detailed personalization algorithms remain **TBD**. The approved initial import/manual approach does not approve the full mode model or its delivery schedule.

## Exercise System — Approved

Separate reusable exercise templates from individual exercise executions. Support built-in and user-defined templates. Store execution results independently from templates.

Exercise properties:

- Name.
- Category.
- Target competency.
- Difficulty.
- Planned duration.
- Tool.
- Training resource.
- Instructions.
- Completion criteria.
- Result metrics.
- Repetition rules.

Supported exercise types:

- Time-based.
- Quantity-based.
- Mastery-based.
- Study-based.
- Analysis-based.
- Review-based.
- Assessment-based.

Assessment methods and mastery-level meanings are Approved in [Skill Tree Design](SKILL_TREE.md); exact thresholds, evidence weighting, and competency-specific algorithms remain **TBD**, as do technical schemas. Exercises and competencies have many-to-many relationships. Completing an exercise does not by itself establish demonstrated mastery.

## Training Library — Approved

Supported resource types:

- Training platforms.
- Books.
- Courses.
- Personal materials.
- Training positions.
- Local tools.
- Videos.

Resource properties:

- Category.
- Related competencies.
- Recommended skill level.
- Resource link or reference.
- Availability.
- Free or paid access.
- User ownership or access status.

Support built-in recommended resources, user-defined resources, and progress tracking for books and courses. Provide a baseline library of free training resources. Never assign exercises requiring resources unavailable to the user.

Tracking an optionally available paid resource does not introduce mandatory paid APIs or services. The exact resource catalogue and progress-tracking mechanisms remain **TBD**.

## Daily Mission Generator — Approved Functional Concept

Generation inputs:

- Available training time.
- Current training phase.
- Training priorities.
- Scheduled reviews.
- Available resources.
- Training history.
- Competency level.

Generation rules:

- Automatically prepare missions for scheduled training days.
- Respect the user's training budget.
- Allow shortening, rescheduling, and manual modification.
- Do not automatically accumulate missed sessions.
- Avoid unjustified random exercise selection.
- Provide a brief explanation of exercise assignment.
- Preserve historical sessions when plans change.

Initially execute imported or manually defined programs. Advanced exercise selection and adaptation belong to subsequent development stages; their approaches and release assignments remain **Proposed**. Priority weights, review algorithms, and adaptation rules remain **TBD**. [Game Analyzer Design](GAME_ANALYZER.md) approves evidence-backed exercise extraction and initially user-verified diagnostic recommendations, with later validated priorities supplied to the Training Engine. This does not change the initial import/manual approach or approve adaptive planning algorithms.

## Competency and Review Integration — Approved

[Skill Tree Design](SKILL_TREE.md) defines the feedback loop from Game Analyzer and Assessment System through Skill Tree and Training Engine to Daily Mission and performance feedback. Selection considers weakness priority, competency level, retention risk, campaign relevance, prerequisites, available resources, and training budget. Allow manual priority adjustments; initially use ChatGPT-interpreted reports and structured imported/manual plans, with later local integration of validated priorities, competency evidence, and review schedules.

Automatically include reviews within Daily Missions, with separate position and competency schedules. Reschedule rest-day reviews, preserve review history, stay within the training budget, and create no mandatory accumulated review debt. Use novel positions for transferable understanding and periodic reassessment for mastered competencies. Review-result adaptation directions are Approved; initial days 1/3/7/14/30/90 and a 25% review allocation are Proposed and require validation. Exact scheduling, forgetting-risk, interval, budget-adaptation, and advanced planning algorithms/weights remain TBD.

## Session Management — Approved

- One-click start from the dashboard.
- An individual timer for each exercise.
- Exclude paused time from training duration.
- Allow overtime without automatic termination.
- Require user confirmation or satisfaction of defined completion criteria to complete an exercise.
- Automatically save progress when interrupted.
- Resume from the last exercise.
- Allow skipping exercises and record skips.
- Allow session modification during training.
- Allow optional difficulty assessment and notes.
- Preserve both the original plan and actual execution.

Respecting the planned budget does not automatically terminate a session when the user chooses to continue into overtime.

### Session Statuses — Approved

- Planned.
- In progress.
- Completed.
- Partial.
- Missed.
- Rescheduled.

These are session statuses. The approved calendar activity states remain **completed**, **partial**, **missed**, **planned**, and **rest**. Detailed mapping between session statuses and calendar activity states remains **TBD**; a rest day is not an additional session status.

The [approved gamification rules](GAMIFICATION.md) now define streak effects: completed sessions add one training day; partial completion of at least 50% preserves the streak without incrementing; partial completion below 50% and missed training break it. Scheduled rest/vacation preserves the streak, additional completed training on rest days adds one training day, and same-week rescheduling preserves the streak upon completion. Daily XP is proportional to plan completion; ordinary competitive games and rest earn 0 XP. Completion-percentage calculation, daily aggregation, detailed rescheduling edge cases, and reward interactions remain **TBD**.

## Constraints and Open Details

- **Approved:** apply all five principles in [Vision](VISION.md#overarching-product-principles--approved): Zero Decision Fatigue, Consistency Over Intensity, Evidence-Based Training, Mastery Over XP, and Own Your Data.
- **Approved:** preserve approved UX/UI behavior and generalize the application for different users.
- **Approved:** separate training activity from demonstrated mastery.
- **Approved:** no mandatory cloud services, paid APIs, or runtime AI APIs.
- **Approved:** preserve training history, original plans, and actual execution when configuration or sessions change.
- **Proposed:** the three planning modes, advanced selection/adaptation approaches, and release assignments in the [Roadmap](ROADMAP.md#release-plan--approved-direction).
- **Approved:** evidence-backed extraction into the personal Puzzle Bank and subsequent assignment through the Training Engine, as specified in GAME_ANALYZER.md; extraction categories complement existing exercise types.
- **Approved:** competency structure, mastery-level meanings, assessment methods, review constraints/adaptation directions, and integration factors in SKILL_TREE.md.
- **Proposed:** initial review schedule and review-budget allocation; advanced automated planning and release assignments.
- **TBD:** exact personalization/factor weights, review/forgetting-risk/interval algorithms, assessment thresholds/evidence weighting, and downgrade criteria.
- **Approved:** versioned JSON plan import with validation/preview/approval, and incremental SQLite/SQLAlchemy/Alembic persistence direction.
- **TBD:** exact JSON schema/reference/validation rules, detailed technical schemas, resource catalogue, and book/course progress mechanisms.
- **Approved:** streak event effects, proportional daily XP, weekly/achievement/challenge reward values, and lifetime progression concepts in GAMIFICATION.md. No rewards for artificially extended sessions or duplicate rewards for the same event; historical corrections trigger XP recalculation.
- **TBD:** detailed session-state transitions/calendar mapping, completion-percentage calculation, daily aggregation, rescheduling edge cases, XP progression formula, reward deduplication, historical correction details, and overlapping rewards.
- **Approved:** MVP 0.1 and stack in MVP.md and ARCHITECTURE.md. Basic planner/manual/JSON import/timer/recovery/library are included; automated reviews, analysis, mastery testing, and advanced adaptation are excluded. Later detailed delivery scopes and exact versions remain TBD.
