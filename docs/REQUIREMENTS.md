# Requirements

Status definitions are maintained in the [README](../README.md#status-conventions). This document separates approved direction from the proposed target feature set. No MVP feature list is approved.

## Current Work Scope — Approved

- Design the product, document the supplied brief, and establish collaboration rules.
- Do not implement application code, install dependencies, or initialize frameworks at this stage.
- Do not finalize technology choices without approval.

## Product Constraints — Approved

| ID | Requirement |
| --- | --- |
| R-01 | Provide a local web application for personal chess training, accessible through a browser. Supported operating systems are TBD. |
| R-02 | Follow a local-first approach: basic functions must work without internet access. Which functions constitute the offline baseline is TBD. |
| R-03 | Do not require cloud services or paid APIs. |
| R-04 | Support the daily flow: view what to train, for how long, and with which tool or material; open the resource, complete training, record results, and update progress. |
| R-05 | Use the training availability supplied by each user rather than a fixed training duration or weekday schedule. Keep training time separate from time spent playing games. |
| R-06 | Minimize actions needed to start and finish training. |
| R-07 | Support data import and export. Formats and scope are TBD. |
| R-08 | Support backups. The backup and restore mechanism is TBD. |
| R-09 | Support importing training plans prepared in ChatGPT in a structured format. The format and validation rules are TBD. |
| R-10 | Do not prescribe a shared first campaign. Campaign setup is optional and covers the user's goal, target date, and preferred time control. Detailed campaign behavior is TBD. |
| R-11 | Use the approved four-step onboarding: player profile, configurable training schedule, optional campaign, and summary. Target under two minutes; keep all configuration editable and exclude skill diagnostics. Detailed validation and training personalization are TBD. |
| R-12 | Keep training data stored locally and under the user's control. |
| R-13 | Provide single-user, localhost-only access, without registration or authentication. |
| R-14 | Run the Training Engine locally without mandatory AI APIs. |
| R-15 | Respect user-defined training availability, priorities, and goals. Do not automatically increase the training budget or accumulate missed sessions; preserve history when plans change. |

These constraints describe the intended product; delivery stages are unresolved.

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
| TP-03 | Exercise system | Separate reusable built-in/user-defined templates from executions and store results independently. Support the approved properties and time-, quantity-, mastery-, study-, analysis-, review-, and assessment-based types. Technical schemas and assessment algorithms are TBD. |
| TP-04 | Training Library | Support platforms, books, courses, personal materials, positions, local tools, and videos with category, competencies, skill level, link/reference, availability, free/paid status, and ownership/access data. Support built-in/user resources and book/course progress. Provide a free baseline library; never assign unavailable resources. Exact catalogue and tracking mechanisms are TBD. |
| TP-05 | Daily missions | Use available time, phase, priorities, scheduled reviews, resources, history, and competency level. Prepare missions on scheduled days within budget; allow shortening, rescheduling, and manual changes. Explain assignments, avoid unjustified random selection, preserve history, and do not accumulate missed sessions. Initially execute imported/manual programs; advanced selection and adaptation are later-stage proposals. |
| TP-06 | Session execution | One-click start; per-exercise timers excluding pauses; overtime without automatic termination; completion by user confirmation or defined criteria. Save on interruption, resume from the last exercise, record skips, allow in-session modification and optional difficulty/notes, and preserve original plans and actual execution. |
| TP-07 | Session statuses | Planned, In progress, Completed, Partial, Missed, Rescheduled. Calendar activity states remain separately defined in UX-05. Detailed mapping and effects of partial/missed/rescheduled sessions on streaks and XP are TBD for Gamification Design. |

## Module Catalogue — Proposed Delivery Scope

The table retains the target module catalogue. Training Planner and Training Library functional concepts are now Approved in TP-01–TP-07; approved UX behavior is recorded in UX-01–UX-07. The catalogue does not approve any module's delivery version or the MVP scope.

| Module | Intended responsibility |
| --- | --- |
| Dashboard | Today's training, progress, calendar, and key statistics |
| Training Planner | Approved hierarchy: optional campaign, training phase, weekly plan, daily mission, exercise; annual/monthly planning views remain Proposed |
| Habit Tracker | Activity calendar, training streaks, and consistency |
| Gamification | XP, levels, achievements, missions, and milestones |
| Game Analyzer | Import Chess.com games and PGN files; analyze games with Stockfish |
| Skill Tree | Develop and verify individual chess competencies |
| Training Library | Books, courses, tools, materials, and links |
| Puzzle Bank | Training positions, including positions generated from the user's own games |
| Spaced Repetition | Scheduled reviews |
| Progress Tracker | Rating, training, and analytical statistics |
| Campaigns | Long-term goals, tournament preparation, and periodic reviews |

The [Roadmap](ROADMAP.md#working-release-plan--proposed) proposes release assignments for selected capabilities and prioritizes analysis before expanded gamification. Final inclusion, priority, dependencies, and delivery stage remain **TBD** pending approval. This list is not the MVP scope.

## Additional Roadmap Capabilities — Proposed

The supplied roadmap also proposes a skill audit, analysis diagnostics and reports, and an adaptive training program. The three planning modes (Manual, Guided, Adaptive) are **Proposed**; the initial import/manual approach is **Approved**. Detailed algorithms, acceptance criteria, and final delivery scope remain **TBD**. Session controls and time accounting are now Approved in TP-06, while their delivery version remains unresolved.

## Product Integrity — Approved

Apply the five overarching principles in [Vision](VISION.md#overarching-product-principles--approved).

- Prefer regular, sustainable training according to the user's availability over occasional intense sessions.
- Base training priorities on objective game analysis, identified weaknesses, and periodic progress verification. Detailed mechanisms and delivery stages remain Proposed or TBD.
- Reward training value; keep consistency XP separate from actual competence.
- Do not infer skill mastery from training time alone.
- Do not penalize planned rest or require weekend activity.
- Weekends and planned rest days must not break training streaks; detailed calendar rules are TBD.
- Base position evaluations on reliable analysis.
- Clearly distinguish engine outputs, heuristics, and hypotheses about mistake causes.
- Do not hide errors or substitute fictitious values for missing data.
- Separate demonstration data from actual user data.

## Open Requirements — TBD

- MVP boundaries and acceptance criteria.
- Detailed validation of approved onboarding fields and how user information affects training.
- Supported operating systems.
- Exact training/resource catalogue, personalization algorithms, priority weights, scheduled-review algorithms, and advanced exercise-selection/adaptation rules within the approved mission constraints.
- Exercise-specific completion criteria and result metrics, competency assessment algorithms, and technical template/execution schemas.
- Detailed session-state transitions and mapping to calendar activity states; streak calculations and effects of partial, missed, and rescheduled sessions on XP/streaks for Gamification Design.
- XP rules, competence verification, and progress metrics.
- Book/course progress-tracking mechanisms, skill-audit criteria, diagnostic reports, and detailed persistence/recovery mechanisms for approved session behavior.
- Campaign planning, milestone behavior, and success criteria; actual goals, dates, and preferred time controls are user-provided configuration.
- Baseline definitions, analytical metrics, and report export formats.
- Offline baseline and behavior for features that require external resources.
- Import/export formats, plan validation, and backup/restore behavior.
- Scope and analytical settings of game analysis and puzzle extraction.

## Current Limitations

There is no application to run or test. UX/UI and Training Planner functional behavior are Approved in UX_UI.md and TRAINING_PLANNER.md. Detailed algorithms, technical schemas, data formats, quantitative success criteria, and release assignments remain unresolved. No specific user profile, schedule, or campaign is established as a product default.
