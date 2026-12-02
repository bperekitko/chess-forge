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
- Do not independently expand the scope of a task.
- Do not implement functionality intended for later stages without instruction.
- Update documentation if implementation changes approved assumptions.
- Record significant architectural decisions in [docs/DECISIONS.md](docs/DECISIONS.md).
- The current stage is product design, documentation, and collaboration rules only. Do not implement application code, install dependencies, or initialize frameworks without a subsequent instruction authorizing that work.
- The technology stack and MVP scope are not approved.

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

- Test changes.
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
- Weekends and planned rest days must not break training streaks. Apply Approved event effects and XP rules in [docs/GAMIFICATION.md](docs/GAMIFICATION.md); completion-percentage calculation, daily aggregation, and rescheduling edge cases remain TBD.
- Do not require daily use on weekends.
- Do not generate chess position evaluations without a reliable analytical basis.
- Distinguish engine results, heuristics, and hypotheses about the causes of mistakes.
- Base training priorities on objective game analysis, identified weaknesses, and periodic progress verification. Apply Approved integrity rules in [docs/GAME_ANALYZER.md](docs/GAME_ANALYZER.md), including traceability, initial user verification of recommendations, and separation of diagnostic priority, competence, and XP; exact formulas and release assignments remain TBD or Proposed.
- Keep training data local and under the user's control, with export and backup capabilities. Basic functions must work offline without mandatory cloud services or paid APIs.
