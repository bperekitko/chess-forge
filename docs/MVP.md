# MVP 0.1 — Training Foundation

## Status — Approved

Stage 07 approves this release's scope, exclusions and acceptance criteria. The user accepted the delivered MVP application, including D1–D4.4, for daily training. D5 closed by manual acceptance with the additional comprehensive automated audit waived. Stage 08.9 delivers v0.1.0 as an Ubuntu-validated source release. See the [roadmap](ROADMAP.md#stage-08-implementation-breakdown) for acceptance by stage, the [UI/UX audit](UI_UX_AUDIT.md#d5--final-uiux-acceptance--approved) for the D5 decision, and the [verification record](PRE_RELEASE_STABILIZATION.md#v010-release-verification--stage-089) for the release checks.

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
- **Approved:** v0.1.0 source installation, launch and tag-based update are documented for Ubuntu. Future packaging and updater mechanisms remain **TBD**.
- **Approved:** v0.1.0 installs pinned dependencies and ships existing third-party notices. Dependency and licensing review applies to future changes and bundled distributions.

User acceptance in the criteria above is required for delivery completion. Approval of this specification is not acceptance of an application that has not yet been built.
