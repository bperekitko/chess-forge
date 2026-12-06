# Collaboration Guidelines

## Communication

- Communicate with the user in Polish.
- Write code, file names, variable names, function names, and technical documentation in English.
- Be concrete and concise.
- Consult the user before making significant product decisions.

## Project Management

- Read the relevant documentation before starting a task.
- Treat approved documentation as the source of truth.
- Distinguish approved requirements, proposals, and open decisions. Use **Approved**, **Proposed**, and **TBD** consistently.
- Before each UI implementation stage, inspect the relevant approved mockup in the sibling directory `../chess-forge-mockups/`. Use it for layout, typography, colors, spacing and hierarchy. Follow approved documentation for functionality, preserve shared components and design tokens, and keep illustrative values, unapproved features and mockup files out of the application repository.
- Do not independently expand the scope of a task.
- Do not implement functionality intended for later stages without instruction.
- Update documentation if implementation changes approved assumptions.
- Record significant architectural decisions in [docs/DECISIONS.md](docs/DECISIONS.md).
- Stage 08.1 Project Foundation was accepted after the user launched ChessForge locally. Stage 08.2 Application Shell passed code review and awaits visual acceptance. Stage 08.3 Onboarding & Profile was accepted by the user. Stage 08.4.1 Training Library was accepted after code review and nine manual checks. Stage 08.4.2 Training Planner passed all 11 manual acceptance tests and was accepted by the user. Stage 08.4.3 Training Plan Import passed code review and was accepted by the user after the first individualized program was imported. Stage 08.5 Training Session passed code review, CI and all 10 manual acceptance tests and was accepted. Stage 08.6 Calendar & History passed code review, CI and all nine manual acceptance tests and was accepted. Stage 08.7 Dashboard & Streak, including Bonus Mission, passed code review, CI and all 12 manual acceptance tests and was accepted. Stage 08.8 Backup & Recovery passed code review, CI Quality #19 and manual acceptance and was accepted. Stage 08.8.2 D1 Design System Foundation passed code review and CI Quality #23 and was accepted by the user. Pre-release technical stabilization is in progress; MVP 0.1 and stage 08.9 remain open. Obtain separate instruction before beginning 08.9 implementation.
- Stage 07 — Technical Architecture is completed. The stack and MVP 0.1 scope are Approved in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/MVP.md](docs/MVP.md).
- Before implementation, verify exact dependency versions and compatibility, then pin versions for reproducible installations. Review licensing before distribution, especially Stockfish and python-chess.
- Read [docs/DATA_MODEL.md](docs/DATA_MODEL.md) and [docs/TESTING.md](docs/TESTING.md) for data integrity, recovery, quality gates, and Definition of Done. Implement schemas and modules incrementally within Approved release scope.
- Keep user data outside the repository and installation directory. Preserve history, back up before updates/migrations and restoration, and keep backend access on loopback with protection against unauthorized cross-site requests.
- Do not introduce Docker, Redis, microservices, mandatory cloud services, paid APIs, or direct OpenAI API integration for MVP. ChatGPT plan interchange is file-based and uses versioned JSON schemas.

## Programming

- Prefer simplicity, readability, and maintainability.
- Avoid premature optimization and excessive abstraction.
- Use modular architecture with clear responsibilities.
- Do not duplicate existing mechanisms.
- Check whether a dependency is actually necessary before adding it.
- Do not perform unrelated refactoring.
- Do not overwrite the user's changes.
- Do not perform destructive operations without explicit consent.
- Do not create commits or publish changes unless the user instructs you to do so.

## Quality

- Test changes according to docs/TESTING.md. Use the Approved pytest, Vitest/Testing Library, and Playwright tooling when applicable. Run relevant lint/type/regression checks; automated normal API tests use controlled fixtures/mocks rather than live services.
- Apply the Definition of Done: approved requirements, relevant passing tests and quality checks, no known blocking regressions, updated documentation, verified data integrity, and user acceptance. Do not impose an arbitrary global coverage percentage.
- Test calendar logic, training streaks, scoring, data imports, and chess analysis particularly carefully.
- Do not hide errors or replace missing data with fictitious values.
- Keep demonstration data separate from real data.
- Document limitations and known issues.
- After a task, provide a short summary of changes and test results. For documentation-only changes, check document consistency and links; application tests are not applicable.

## Product Principles

Apply the five approved principles in [docs/VISION.md](docs/VISION.md#overarching-product-principles--approved): **Zero Decision Fatigue**, **Consistency Over Intensity**, **Evidence-Based Training**, **Mastery Over XP**, and **Own Your Data**. Evaluate new features by their contribution to chess improvement, consistency, and simple daily use.

- Design for users who supply their own information during initial setup; do not hardcode a specific user profile, schedule, or campaign.
- Minimize the actions required to start and finish training.
- Prioritize real improvement in chess skills.
- Do not reward activities without training value.
- Separate XP and gamification levels from chess rating and actual competence levels. Do not require additional training time for rewards.
- Do not equate time spent training with mastery. Apply Approved assessment and review rules in [docs/SKILL_TREE.md](docs/SKILL_TREE.md): keep mastery, diagnostic priority, rating, and XP independent; diagnostic weaknesses may trigger assessment but must not automatically reduce mastery.
- Respect the user's training budget, reschedule rest-day reviews, and do not create mandatory accumulated review debt.
- Do not penalize planned rest days.
- Weekends and planned rest days must not break training streaks. Apply Approved event effects and XP rules in [docs/GAMIFICATION.md](docs/GAMIFICATION.md). Stage 08.5 defines session completion percentage. Stage 08.6 defines calendar aggregation and rescheduling. Stage 08.7 defines streak aggregation and the effects of rescheduling.
- Do not require daily use on weekends.
- Do not generate chess position evaluations without a reliable analytical basis.
- Distinguish engine results, heuristics, and hypotheses about the causes of mistakes.
- Base training priorities on objective game analysis, identified weaknesses, and periodic progress verification. Apply Approved integrity rules in [docs/GAME_ANALYZER.md](docs/GAME_ANALYZER.md), including traceability, initial user verification of recommendations, and separation of diagnostic priority, competence, and XP; exact formulas and release assignments remain TBD or Proposed.
- Keep training data local and under the user's control, with export and backup capabilities. Basic functions must work offline without mandatory cloud services or paid APIs.
