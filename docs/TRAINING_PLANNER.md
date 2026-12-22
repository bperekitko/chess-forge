# Training Planner Design

## Status and Scope — Approved

Stage **03 — Training Planner Design** is completed. This document records approved functional concepts and constraints. Stage **04 — Gamification Design** is also completed; see [Gamification Design](GAMIFICATION.md). Stage **05 — Game Analyzer Design** is completed; see [Game Analyzer Design](GAME_ANALYZER.md). Stage **06 — Skill Tree Design** is completed; see [Skill Tree Design](SKILL_TREE.md). See the [roadmap](ROADMAP.md) for implementation status and [MVP 0.1](MVP.md) for release scope.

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

Initially use structured training-plan import from ChatGPT and manual configuration. Stage 07 approves versioned JSON file interchange in MVP 0.1: validate structure, references, resource availability and training constraints, then show a preview for user approval before creating schedules. Invalid imports must not damage existing data. The [v1 interchange contract](TRAINING_PLAN_IMPORT.md) is implemented. Future versions remain TBD. Execute imported or manually defined programs before introducing advanced selection and adaptation. ChatGPT-prepared imports do not require a runtime AI API integration.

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

Tracking an optionally available paid resource does not introduce mandatory paid APIs or services. The 0.1 baseline is implemented in [Training Library](TRAINING_LIBRARY.md). Catalogue expansion and progress-tracking mechanisms remain **TBD**.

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

The [approved gamification rules](GAMIFICATION.md) now define streak effects: completed sessions add one training day; partial completion of at least 50% preserves the streak without incrementing; partial completion below 50% and missed training break it. Scheduled rest/vacation preserves the streak, additional completed training on rest days adds one training day, and same-week rescheduling preserves the streak upon completion. Daily XP is proportional to plan completion; ordinary competitive games and rest earn 0 XP. Stage 08.5 defines the session completion percentage. Stage 08.7 applies the [approved streak aggregation and rescheduling rules](GAMIFICATION.md#streak-aggregation-and-rescheduling--approved). Reward interactions remain **TBD**.

## Constraints and Open Details

- **Approved:** apply all five principles in [Vision](VISION.md#overarching-product-principles--approved): Zero Decision Fatigue, Consistency Over Intensity, Evidence-Based Training, Mastery Over XP, and Own Your Data.
- **Approved:** preserve approved UX/UI behavior and generalize the application for different users.
- **Approved:** separate training activity from demonstrated mastery.
- **Approved:** no mandatory cloud services, paid APIs, or runtime AI APIs.
- **Approved:** preserve training history, original plans, and actual execution when configuration or sessions change.
- **Proposed:** the three planning modes, advanced selection/adaptation approaches, and release assignments in the [Roadmap](ROADMAP.md#release-plan--approved-direction).
- **Approved** — Evidence-backed extraction categories complement existing exercise types. v0.2.0 provides verified positions for inspection and diagnostic export. The Personal Puzzle Bank, interactive position training, spaced repetition and automatic assignment through the Training Engine are deferred to v0.3.0. See [Game Intelligence](GAME_INTELLIGENCE.md#release-objectives--approved).
- **Approved:** competency structure, mastery-level meanings, assessment methods, review constraints/adaptation directions, and integration factors in SKILL_TREE.md.
- **Proposed:** initial review schedule and review-budget allocation; advanced automated planning and release assignments.
- **TBD:** exact personalization/factor weights, review/forgetting-risk/interval algorithms, assessment thresholds/evidence weighting, and downgrade criteria.
- **Approved:** versioned JSON plan import with validation/preview/approval, and incremental SQLite/SQLAlchemy/Alembic persistence direction.
- **TBD:** future JSON interchange versions, detailed technical schemas, future catalogue expansion, and book/course progress mechanisms.
- **Approved:** streak event effects, proportional daily XP, weekly/achievement/challenge reward values, and lifetime progression concepts in GAMIFICATION.md. No rewards for artificially extended sessions or duplicate rewards for the same event; historical corrections trigger XP recalculation.
- **TBD:** XP progression formula, reward deduplication, and overlapping rewards.
- **Approved:** MVP 0.1 and stack in MVP.md and ARCHITECTURE.md. Basic planner/manual/JSON import/timer/recovery/library are included; automated reviews, analysis, mastery testing, and advanced adaptation are excluded. Later detailed delivery scopes and exact versions remain TBD.

## Stage 08.4.2 Manual Planner — Implemented

The Training workspace provides Programs and Exercise templates. Create an inactive program with an optional association to the current campaign. The editor starts with an editable initial phase. Dates are inclusive. Phases are chronological and non-overlapping. Weeks begin on Monday, and each scheduled mission belongs to the phase and week covering its date. Adding or moving a mission creates its weekly bucket if needed. Two phases may meet in the same week if their dates do not overlap. A single program may be active at a time for MVP. Deactivate the current program before activating another. Inactive and archived plans remain stored, and archives are read-only.

The D4.1 plan editor shows recurring, planned and available minutes for the selected week and the planned and available minutes for each day. Day cards disclose exercises, and the program card discloses phases and additional details. **Apply mission** updates the draft, and **Save training plan** writes the program revision. See the [D4.1 manual acceptance checklist](UI_UX_AUDIT.md#d41-manual-acceptance-checklist).

Missions hold an objective and one or more ordered exercise snapshots. A snapshot copies the descriptive fields of a selected template and retains its template UUID for provenance. The snapshot can be customized during planning. The two built-in templates, Tactical warm-up and Endgame practice, refer to free entries already in the Training Library. Built-in and personal templates can be edited and archived. Saved missions retain their snapshot after template changes.

The D4.2 template cards include type, planned minutes, linked resource and built-in or archived state. Exercise name, type, planned minutes, resource, instructions and completion criteria are visible in the editor. **Additional exercise details** contains category, difficulty, tool, competency labels, result definitions and repetition rules.

The recurring schedule supplies daily minutes on configured training days and zero on rest days. A mission's duration is the sum of its exercise minutes. Use the one-day adjustment to set a different maximum, including on a rest day. Weekly capacity is the sum of all seven date budgets, with adjustments replacing the recurring duration on their dates. Moving a mission clears the previous approval and revalidates the exercise assignments against the destination date. The API requires a fresh destination date in the transient `adjustment_approved_for` field if the move needs an override. Unused or missed days never add to another day's budget. When availability changes, affected existing missions remain and show warnings. Users can shorten those missions without increasing their workload while bringing them back within budget.

Use stable Library UUIDs for resources. An exercise can omit a resource. New assignments reject missing, archived, unavailable and no-access resources. Unknown availability requires explicit confirmation per scheduled assignment. A template can refer to an unconfirmed resource, with confirmation required when scheduling it. Existing references survive Library edits and archive, with current availability warnings in the weekly editor and Overview. Moving a mission clears access confirmations for resources of unknown availability. A moved exercise with unknown resource availability requires `confirm_access: true` and the transient `access_confirmed_for` field matching the destination date. Confirmations on unchanged assignments remain valid. The server validates current settings, resources and template references in the plan write transaction.

Overview requests today's local calendar date from the browser and displays the active plan's mission, exercise order, instructions, planned minutes and required resource names. With no mission it distinguishes a configured training day from a planned rest day.

### Local REST API

All endpoints are under `/api/planner` and use the existing protected loopback origin. Plan responses include the current revision, campaign name when associated, and schedule or resource warnings. Invalid changes return 422 and revision or active-program conflicts return 409.

| Method and path | Behavior |
| --- | --- |
| `GET /context` | Read recurring availability and the current campaign ID and goal. |
| `GET /plans` | List current plan revisions, including archived plans. |
| `POST /plans` | Create a plan with phases, weeks, missions and exercise snapshots. The server assigns new UUIDs. |
| `PUT /plans/{id}` | Save a complete new plan revision using the current revision number. Set status to activate, deactivate or archive. Archiving takes the already saved contents. |
| `GET /templates` | List built-in and personal templates, including archived ones. |
| `POST /templates` | Create a reusable exercise template. |
| `PUT /templates/{id}` | Update a template using its current revision. |
| `POST /templates/{id}/archive?revision={number}` | Archive a template without removing scheduled references. |
| `GET /today?day=YYYY-MM-DD` | Resolve a date against the active plan. The default is the server's local date. |

Calendar dates use strict `YYYY-MM-DD`. Exercise and adjusted-day durations are whole minutes from 1 to 1,440. Names are required. Exercise metadata is descriptive, including result-metric definitions, completion criteria, and repetition rules. The revisioned [schema](DATA_MODEL.md#stage-0842-training-planner-schema) preserves previous planned contents for later session integration.

The planner service accepts an internal aggregate independently of REST. Stage 08.4.3 maps versioned content into it and reuses structural and assignment validation at commit. See [Training Plan Import](TRAINING_PLAN_IMPORT.md) for v1 schemas, preview and reference validation. Stage 08.5 defines execution and session completion below. Stage 08.6 defines calendar aggregation, missed sessions and manual rescheduling. Stage 08.7 also uses Monday-through-Sunday weeks for streaks and consistency metrics.

## Stage 08.5 Training Session — Implemented

Overview starts the current local day's mission from the active program. The first unfinished exercise starts immediately. Completing or skipping the current exercise starts the next one automatically. The user can also skip a queued exercise without advancing the current one. Reordering changes which unfinished exercise is current and preserves active time already accrued on any item. Reordering a paused session keeps it paused. Adjustments apply only to unfinished executions. Exercise records autosave by execution ID. Browser session storage holds pending edits across refreshes in the same tab, and the client retries failed saves while the app stays open. Closing a tab before confirmation can discard a pending draft. A timer at zero announces expiration in the session view and plays a short sound once per exercise countdown if audio is enabled. A duration change creates a new countdown. The presence stream can trigger audio in a background tab while the browser keeps the page and audio context active. The timer continues into overtime until the user completes, skips, pauses, or finishes.

In progress covers both a running and a paused timer. Explicit early finish records remaining exercises as unfinished. A session closes automatically after the last completion or skip. It is Completed if every exercise was explicitly completed and Partial otherwise, including an early finish with zero completions. Planned, Missed and Rescheduled remain approved statuses for future scheduling workflows. Date-based activity mapping and daily aggregation remain TBD.

Completion is `min(100, 100 × sum(original minutes for completed exercises) / original mission budget)`. The original budget is frozen at start. Use the date-specific adjustment when present, otherwise the profile's recurring budget for that day. A retained mission whose date no longer has a recurring budget uses its original scheduled minutes. Actual duration is the sum of elapsed active milliseconds across exercises, including time spent on skipped or unfinished exercises. A completed session can have a completion percentage below 100% when exercises use only part of the budget.

A completed or partial session can be reset after explicit confirmation. Reset deletes only the selected execution and its records. Overview then reloads the active program for today. If the original mission is still scheduled, it can start again with a fresh session. If a replacement is scheduled, Overview offers that mission under the existing start rules. If no mission is scheduled, Overview shows the usual training-day or rest-day message. Reset does not restore deleted missions or edit the plan.

The protected local API under `/api/planner/sessions` exposes the unfinished session or the requested day's latest finished session via GET. POST starts today's mission by date and mission UUID or returns the existing session for that mission/date. POST to the session UUID applies a revision-checked command. PUT to the execution’s record URL updates an unfinished exercise independently of queue order and timer revision. Active time and status come from the backend. Repeated commands with an old revision return a conflict and cannot apply again. A browser refresh reads the existing state. Each configured ChessForge tab tracks the active session and renews its presence deadline through a local event stream every two seconds, even on another ChessForge screen or in the background. The timer continues while any tab renews it. After the last connection is lost, the backend pauses the session when the six-second presence deadline expires and caps active time at that deadline. Opening Overview again offers Resume after a presence timeout. A brief refresh or reconnect within the grace window can keep the timer running. An application restart restores the session paused. The backend checkpoints about once per second while running, so an abrupt interruption can lose active time accrued after the last successful checkpoint.

See [manual acceptance checklist](TESTING.md#stage-085-manual-acceptance-checklist) and [session storage](DATA_MODEL.md#stage-085-training-session-schema).

## Stage 08.6 Calendar and History — Implemented

The Calendar uses host-local dates. Weeks run Monday through Sunday. A date with a published mission is Planned on or after today until its eligible session finishes. An earlier due date without a finished eligible session is Missed. A date without a published mission or an execution is Rest. A completed eligible session produces Completed when all exercises in its original snapshot are complete, otherwise Partial. A live or paused session is listed separately in day details. Missed dates never create new obligations automatically.

Each date counts at most once. For a published mission, the last finished execution of that mission is eligible for credit. If the published mission has no finished execution, the latest finished execution on that date retains the day’s credit. This also applies when the mission was removed or replaced. Timer sessions are ordered by start timestamp and UUID, with manual recordings ordered by their original recording. Other executions remain visible and contribute actual active time, while completion credit comes from just the selected execution. Edits to a historical session recalculate effective results from the latest correction. No ordinary games or paused time enter these calculations.

Scheduled, completed, partial and missed statistics count dates in the respective categories. Scheduled includes Planned, Completed, Partial and Missed. Active time sums the effective active durations of all executions. Overall completion is `100 × sum(credited minutes) ÷ sum(budget minutes)` over Completed, Partial and Missed dates. Completed exercise minutes come from the original exercise definitions and are capped at the selected session's original budget. A missed date contributes its published budget and zero credit. A period with only Planned or Rest dates has no overall completion value.

A historical manual recording requires a published past mission without an execution for that mission. It starts an auditable history rather than a timer. A correction edits outcomes, active time and optional records per exercise. Both actions preserve the original mission and completed timer snapshot. A timer session can still be reset through Overview.

Rescheduling moves an unexecuted mission that remains on the active program to an unoccupied date from today onward, within a training phase. The planner checks capacity, resources and destination-specific approvals. Weekly capacity is the sum of the seven daily budgets, including explicit approved overrides. An explicit move withdraws the source obligation, even if it had been missed, and records the former mission and both dates. This move creates a single obligation at the destination. An exercise session prevents moving its mission. Stage 08.7 uses the ordered move log for [streak continuity](GAMIFICATION.md#streak-aggregation-and-rescheduling--approved). XP remains outside MVP 0.1.

## Stage 08.7 Bonus Mission — Approved and Implemented

Overview offers an optional bonus when today's published mission is absent or has an effective completed regular execution, and there is no unfinished session. No program or campaign is required. The default comes from the current daily schedule duration. Users can choose any whole-minute budget from one minute through that duration.

The generator considers non-archived templates whose original durations fit the remaining budget. A resource must be non-archived and effectively available. Paid and partial-access resources also require explicit ownership or access. Each step selects the least recently completed template by effective local completion date, with uniform random selection within that date. Never-completed templates rank first. Each template can appear once per preview. The generator stops when no remaining template fits, so the preview may use less than the chosen budget. A preview or regeneration writes no training data.

Starting validates the date, budget, current eligibility, template revisions and resource access again in the same transaction that creates the session. A started bonus uses the shared training timer, recovery, records and confirmation-based reset. Finished bonus sessions can be reset from Overview or their Calendar history entry. Completing an optional mission never replaces a regular obligation or changes scheduled-mission statistics.

## Guided Training Stage 1

**Approved** scope. In the exercise template or scheduled exercise editor,
choose **Guided practice** under **Guided scenario**. Adding a template to a
mission copies its scenario assignment into the scheduled exercise. The
scheduled assignment can be edited independently. **Ordinary exercise** is the
default.

Guided practice uses three steps: Prepare, Practice and Reflect. Supply the
training task in the exercise's existing instructions and link a resource as
needed. Today’s Mission opens the assigned scenario automatically when the
exercise becomes current and spans the Overview mission row. The outline and
step indicator follow the selected step. Suggested step times divide the
current exercise allocation in a 1:3:1 ratio. The exercise timer governs elapsed time, pause, resume and overtime.

Step notes are optional and autosave with step navigation. Reflect shows the
notes entered so far. **Complete exercise** becomes available on the final
step after pending edits save. Skip and early finish keep recorded notes and
the last selected step under their actual exercise outcome. Overview’s session
summary and Calendar day details show guided progress. See [storage and
recovery](DATA_MODEL.md#guided-training-stage-1-storage) and the [acceptance
checklist](TESTING.md#guided-training-stage-1-checks).

**TBD** for later stages: Self-Analysis, Silman position evaluation, Knowledge
Base access, guided JSON plan interchange and automated reviews.
