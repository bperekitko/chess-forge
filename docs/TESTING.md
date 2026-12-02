# Testing and Quality Strategy

## Status — Approved

The strategy below applies incrementally to functionality included in each approved release. Stage 07 is documentation-only; no application test suite or CI configuration is created here. Stage 08 requires a separate explicit instruction.

## Testing & Quality Assurance — Approved

Testing categories:

- Unit tests.
- Integration tests.
- Component tests.
- End-to-end tests.
- Regression tests.
- Stockfish integration tests.
- Migration tests.
- Backup and recovery tests.

Prioritize:

1. Data integrity and recoverability.
2. Correctness of chess-analysis integration and interpretation.
3. XP and streak calculations.
4. Timer behavior and training history.
5. Game and plan import.
6. Competency verification.
7. UI behavior.

Use GitHub Actions for automated quality checks and tests.

Test applicable functionality without depending on live external services. Use controlled fixtures or mocks for normal automated API-integration testing, supplemented by explicit integration verification.

Implementation workflow:

1. Approved requirements and acceptance criteria.
2. Implementation.
3. Automated tests.
4. Linting, type checking and regression checks.
5. Commit and push.
6. Review against requirements.
7. User acceptance.

Definition of Done:

- Meets approved requirements.
- Relevant automated tests pass.
- No known blocking regressions.
- Applicable linting and type checks pass.
- Documentation is updated.
- Data integrity is verified.
- User acceptance is obtained.

Do not impose an arbitrary global test-coverage percentage. Prioritize critical rules and edge cases.

## Release Applicability and Current Validation

[MVP 0.1](MVP.md) requires tests of relevant onboarding, JSON plan validation/import/approval, scheduling, timer/session recovery, history corrections, streaks, persistence, migrations, backup/restore, offline behavior, and UI. Stockfish, game synchronization, XP, mastery assessment, and automated reviews are later-release functionality; their dedicated tests become applicable when those features are implemented.

Linux, Windows, and macOS are target platforms; Ubuntu is the initial development/test environment. Official support requires validation on each platform. Exact dependency versions and compatibility remain to be verified before implementation.

Use [Data Model](DATA_MODEL.md) and [Architecture](ARCHITECTURE.md) for integrity/recovery constraints. Exact fixtures, test cases, CI commands, cross-platform matrices, and performance budgets remain TBD. Do not select missing domain thresholds or scoring semantics merely to make tests pass.

For this documentation task, verify local links/anchors, status consistency, source coverage, release boundaries, and Markdown formatting. These checks do not constitute application acceptance or validate runtime integrations.
