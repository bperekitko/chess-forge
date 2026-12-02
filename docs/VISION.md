# Product Vision

## Purpose — Approved

ChessForge will be a personal, local chess training system combining planning, gamification, game analysis, and monitoring of skill development.

It should remove the need to decide every day what and how to train, support consistent practice, and enable objective monitoring of progress. Managing the application should not displace actual chess training.

## Audience and Initial Setup — Approved

ChessForge is intended for anyone who wants to organize their own chess training locally. Each user provides their own information during initial setup, and the application is designed around that user's context.

No specific account, rating, tournament result, target time control, training availability, or campaign is prescribed by the product.

The approved four-step setup covers a player profile, configurable training schedule, optional campaign, and configuration summary. All configuration remains editable. See [UX/UI Design](UX_UI.md#onboarding--approved) for fields and optionality. Detailed validation and personalization algorithms remain **TBD**; [Training Planner Design](TRAINING_PLANNER.md) approves the initial structured import/manual approach, user-defined availability, and support for improvement without a campaign. Each installation is single-user, with localhost-only access and no registration or authentication. Linux, Windows, and macOS are Approved target platforms; Ubuntu is the initial development/validation environment, with official support requiring platform-specific testing.

## Intended Daily Experience — Approved

1. Launch the application.
2. View today's training.
3. Open the appropriate tool or learning material.
4. Complete the training.
5. Record the result.
6. Update progress and statistics.

The number of actions required to start and finish a session should be kept low. The approved [UX/UI design](UX_UI.md) specifies one-click start, sequential exercises, timer controls, automatic recording, optional feedback, and partial completion. The approved [Training Planner design](TRAINING_PLANNER.md) specifies per-exercise timing excluding pauses, optional overtime, confirmation or defined completion criteria, interruption recovery, and original-plan/execution preservation. Detailed exercise-selection and assessment algorithms remain **TBD**.

## Overarching Product Principles — Approved

### 1. Zero Decision Fatigue

On launch, the user should immediately know what to train, for how long, and with which tool or material. Minimize decisions and actions needed to start and finish a session. Training should reflect the user's own setup and availability.

### 2. Consistency Over Intensity

Prioritize regular, sustainable training over occasional sessions lasting many hours. The schedule and session duration depend on each user's availability. Weekends and planned rest days should not break a training streak; weekend use must not be mandatory. Streak event effects are Approved in [Gamification Design](GAMIFICATION.md#streak-system--approved); detailed aggregation, completion-percentage calculation, and rescheduling edge cases remain **TBD**.

### 3. Evidence-Based Training

Base training priorities on objective game analysis, identified weaknesses, and periodic progress verification. Base position and variation evaluations on verified engine analysis. Distinguish engine results and other established facts from heuristics and hypotheses about the causes of mistakes. Do not fabricate evaluations or missing evidence. [Game Analyzer Design](GAME_ANALYZER.md) approves local Stockfish/UCI analysis and traceable diagnostics with initial user verification of recommendations. WDL is an engine-model estimate; correlation is not proof of causation. Diagnostic priorities remain separate from competency levels and XP.

### 4. Mastery Over XP

Gamification supports consistency; actual chess improvement remains the priority. Separate XP for regular practice from competence demonstrated through tests and quality of play. Do not reward activities without training value or equate training duration with mastery. Lifetime XP and levels remain independent of rating, official chess titles, and demonstrated competence. Mastery achievements require verified competence. [Skill Tree Design](SKILL_TREE.md) approves eight branches, mastery levels 0–5, and Knowledge/Practical/Retention Tests plus Game Evidence. Mastery, diagnostic priority, rating, and XP remain independent. Insufficient evidence differs from low proficiency; diagnostic weaknesses do not automatically lower mastery. Exact competency-specific tests, thresholds, evidence weighting, and downgrade criteria remain **TBD**.

### 5. Own Your Data

Training data stays under the user's control and is stored locally, with export and backup capabilities. Basic functions should work offline without mandatory cloud services or paid APIs. Analytical export formats are Approved in GAME_ANALYZER.md; the offline boundary and SQLite Backup API/ZIP strategy are now Approved in [Architecture](ARCHITECTURE.md). Exact schemas, remaining/full-data formats, and restore/compatibility procedures remain **TBD**.

### Applying the Principles

Evaluate each proposed feature by its contribution to real chess improvement, consistency, and simple daily use. Avoid expanding application management at the expense of training time. These principles guide product decisions; delivery scope and implementation choices still require agreement.

## Target Product Concept — Proposed

The target concept includes a dashboard, training planner, habit tracking, gamification, game analysis, a skill tree, a training library, a puzzle bank, spaced repetition, progress tracking, and campaigns.

Approved functional concepts for the Training Planner, local Training Engine, exercise system, and Training Library are recorded in TRAINING_PLANNER.md. Approved gamification rules and concepts are recorded in [Gamification Design](GAMIFICATION.md), with illustrative achievements Proposed and exact progression/catalogue details TBD. Approved import, analysis, diagnostic, extraction, and reporting concepts are recorded in GAME_ANALYZER.md; profile depths and the priority scale remain Proposed, and detailed metrics remain TBD. Approved Skill Tree and review concepts are recorded in SKILL_TREE.md; initial catalogue examples/review defaults are Proposed and exact algorithms remain TBD. The broader module list is a long-term concept; only the subset in [MVP 0.1](MVP.md) is Approved for the first release. The stack is Approved in ARCHITECTURE.md, while detailed future release boundaries remain Proposed/TBD. See [Requirements](REQUIREMENTS.md) for their intended responsibilities.

## Success Definition — TBD

The desired outcomes are easier daily training decisions, consistency, and objectively observable improvement. Specific metrics, baselines, competency-specific verification thresholds, and campaign success criteria require agreement with the user; the four assessment methods and mastery-level meanings are Approved in SKILL_TREE.md.
