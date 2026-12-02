# Requirements

Status definitions are maintained in the [README](../README.md#status-conventions). This document separates approved direction from the proposed target feature set. No MVP feature list is approved.

## Current Work Scope — Approved

- Design the product, document the supplied brief, and establish collaboration rules.
- Do not implement application code, install dependencies, or initialize frameworks at this stage.
- Do not finalize technology choices without approval.

## Product Constraints — Approved

| ID | Requirement |
| --- | --- |
| R-01 | Provide a personal, local web application accessible through a browser on the user's Ubuntu environment. |
| R-02 | Follow a local-first approach: basic functions must work without internet access. Which functions constitute the offline baseline is TBD. |
| R-03 | Do not require cloud services or paid APIs. |
| R-04 | Support the daily flow: view training, open a tool or material, complete training, record results, and update progress. |
| R-05 | Account for 30 minutes of training per day, Monday through Friday, separately from playing games. |
| R-06 | Minimize actions needed to start and finish training. |
| R-07 | Support data import and export. Formats and scope are TBD. |
| R-08 | Support backups. The backup and restore mechanism is TBD. |
| R-09 | Support importing training plans prepared in ChatGPT in a structured format. The format and validation rules are TBD. |
| R-10 | Use Road to Championship 2027 as the first training campaign. Detailed campaign requirements are TBD. |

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

Inclusion, priority, dependencies, and delivery stage for every module are **TBD**. This list is not the MVP scope.

## Product Integrity — Approved

- Reward training value; keep consistency XP separate from actual competence.
- Do not infer skill mastery from training time alone.
- Do not penalize planned rest or require weekend activity.
- Base position evaluations on reliable analysis.
- Clearly distinguish engine outputs, heuristics, and hypotheses about mistake causes.
- Do not hide errors or substitute fictitious values for missing data.
- Separate demonstration data from actual user data.

## Open Requirements — TBD

- MVP boundaries and acceptance criteria.
- Initial training content and how daily sessions are selected.
- Completion criteria, result fields, missed-session handling, calendar rules, and streak rules.
- XP rules, competence verification, and progress metrics.
- Campaign target event, dates, milestones, and success criteria.
- Offline baseline and behavior for features that require external resources.
- Import/export formats, plan validation, and backup/restore behavior.
- Scope and analytical settings of game analysis and puzzle extraction.

## Current Limitations

There is no application to run or test. Module behavior, data formats, and quantitative success criteria are not yet specified. The reported rating and tournament result are user context, not live integrations.
