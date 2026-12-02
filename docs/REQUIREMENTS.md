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
| R-10 | Do not prescribe a shared first campaign. Campaign goals and plans depend on the user; configuration details are TBD. |
| R-11 | Let each user supply their own information during initial setup. Exact fields, required versus optional information, and their effect on training are TBD. |
| R-12 | Keep training data stored locally and under the user's control. |

These constraints describe the intended product; delivery stages are unresolved.

## Target Modules — Proposed

| Module | Intended responsibility |
| --- | --- |
| Dashboard | Today's training, progress, calendar, and key statistics |
| Training Planner | Annual, monthly, weekly, and daily plans |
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

The supplied roadmap also proposes a session timer, a skill audit, analysis diagnostics and reports, and an adaptive training program. Their provisional release assignments are recorded in the roadmap. Behavior, acceptance criteria, and final scope remain **TBD**; these are not additional approved MVP requirements.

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
- Initial setup fields, required versus optional information, and how user information affects training.
- Supported operating systems.
- Initial training content and how daily sessions are selected.
- Completion criteria, result fields, missed-session handling, calendar rules, and streak rules.
- XP rules, competence verification, and progress metrics.
- Timer behavior, skill-audit criteria, diagnostic reports, and adaptive training rules.
- Campaign target event, dates, milestones, and success criteria.
- Offline baseline and behavior for features that require external resources.
- Import/export formats, plan validation, and backup/restore behavior.
- Scope and analytical settings of game analysis and puzzle extraction.

## Current Limitations

There is no application to run or test. Module behavior, data formats, and quantitative success criteria are not yet specified. No specific user profile, schedule, or campaign is established as a product default.
