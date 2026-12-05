# MVP 0.1 — Training Foundation

## Status — Approved

Stage 07 approves this release's scope, exclusions, and acceptance criteria. The user accepted 08.1. Stage 08.2 passed code review and awaits visual acceptance. Stage 08.3 was accepted by the user. Stage 08.4.1 Training Library was accepted by the user after code review and nine manual checks. Stage 08.4.2 Training Planner passed all 11 manual acceptance tests and was accepted by the user. Stage 08.4.3 Training Plan Import passed code review and user acceptance. Stage 08.5 Training Session was accepted after code review, CI and 10 manual checks. Stage 08.6 Calendar & History passed code review, CI and all nine manual checks and was accepted. Stage 08.7 Dashboard & Streak, including Bonus Mission, passed code review, CI and all 12 manual checks and was accepted. Stage 08.8 Backup & Recovery passed code review, CI Quality #19 and manual acceptance and was accepted. Pre-release technical stabilization is in progress. MVP 0.1 remains open, and stage 08.9 has not started. The [roadmap](ROADMAP.md) tracks the rest of the MVP.

The functional designs remain the source of truth for included behavior. Excluded modules must remain hidden; their long-term functional approval does not include them in 0.1. See [Architecture](ARCHITECTURE.md), [Data Model](DATA_MODEL.md), and [Testing](TESTING.md).

## MVP 0.1 — Training Foundation — Approved

The MVP must be useful for actual daily training without requiring automated chess analysis.

### Included functionality

- Dashboard with today's training, campaign, current rating, streaks, weekly and monthly progress, perfect weeks, annual activity, active training time and lifetime sessions.
- Approved four-step onboarding.
- Profile and settings.
- Configurable training availability.
- Optional basic campaign configuration.
- Training Planner.
- Manual training-plan configuration and editing.
- Structured JSON training-plan import from ChatGPT.
- Daily Mission.
- Per-exercise training timer.
- Pause, resume, skips and overtime behavior.
- Recovery of interrupted training sessions after restart.
- Basic Training Library with educational resources and links.
- Weekly, monthly and annual calendar views.
- Training history and corrections.
- Approved streak behavior.
- Optional Bonus Mission generated from accessible exercise templates on rest days or after completing today's scheduled mission.
- Local manual and scheduled ZIP backups, retention, verified restore and open-format JSON export.
- Persistent local data.
- Offline operation for core functionality.
- Installation and launch scripts.

Preserve previously approved UX/UI, planner and session-management requirements relevant to this scope.

Hide unavailable modules and metrics rather than implementing misleading placeholders.

### Explicit exclusions

- Stockfish installation and analysis.
- Chess.com and Lichess game synchronization.
- Automated game diagnostics.
- Diagnostic report generation.
- XP, gamification levels, achievements and challenges.
- Personal Puzzle Bank.
- Automated spaced repetition.
- Skill Tree and competency testing.
- Advanced adaptive training.
- Full cross-platform graphical installers.
- Full automatic application updater.

### MVP acceptance criteria

- Application can be installed and launched locally.
- User can complete onboarding.
- User can configure training availability and an optional goal.
- User can import and approve a structured training plan.
- Today's mission is displayed automatically.
- User can complete training using the exercise timer.
- Interrupted training can be resumed after application restart.
- Streak calculations follow approved rules.
- User can inspect and correct training history.
- User can create and restore a backup.
- Database migrations preserve existing data.
- Core features work offline.
- Relevant automated tests and quality checks pass.
- User accepts the application for daily training.

## Delivery Boundaries and Open Details

- **Approved:** 0.1 includes basic Training Library resources/links; the later extended library does not postpone the basic library.
- **Approved:** 0.1 includes streaks but excludes XP, gamification levels, achievements, and challenges.
- **Approved:** versioned JSON plan import uses validation, user preview, and approval before schedule creation. It works without automated diagnostic report generation or direct OpenAI API integration.
- **Approved:** stage 08.8 provides local backup management, scheduled retention, verified restore and JSON export for 0.1.
- **Approved:** Linux/Windows/macOS are platform targets; initial installation/launch scripts must be validated on Ubuntu. Full graphical installers and a full automatic updater are excluded.
- **TBD:** future interchange versions and later backup formats for data types outside MVP 0.1.
- **TBD:** remaining installation, launcher and update mechanisms. Resolve implementation-critical unknowns against approved requirements before implementing them.
- **TBD:** exact dependency versions and compatibility, verified before implementation; review dependency licensing before distribution.

User acceptance in the criteria above is required for delivery completion. Approval of this specification is not acceptance of an application that has not yet been built.
