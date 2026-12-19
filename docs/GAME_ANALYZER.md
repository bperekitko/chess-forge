# Game Analyzer Design

## Status and Scope — Approved

Stage **05 — Game Analyzer Design** is completed. This document records approved functional and analytical concepts. Stage **06 — Skill Tree Design** is completed. See [Skill Tree Design](SKILL_TREE.md). For release boundaries and implementation stages, see [Game Intelligence](GAME_INTELLIGENCE.md) and the [roadmap](ROADMAP.md).

The Quick/Standard/Deep profile depths are **Proposed**. Exact metrics, thresholds, formulas, installation mechanisms, and export schemas remain **TBD**. Stage 07 approves the stack and [MVP 0.1](MVP.md), which excludes game synchronization, Stockfish installation/analysis, automated diagnostics, report generation, and Puzzle Bank. The user accepted Stage 09.0 and authorized the Stage 09.1.1 data foundation. See the [approved import requirements](GAME_INTELLIGENCE.md#091--game-database--import).

## Functional Architecture — Approved

| Component | Responsibility |
| --- | --- |
| Game Importer | External game retrieval and PGN import. |
| Game Database | Local game and analysis storage. |
| Analysis Engine | Stockfish position analysis. |
| Performance Analyzer | Game quality and competitive performance. |
| Time Analyzer | Time management diagnostics. |
| Weakness Detector | Recurring weaknesses and training priorities. |
| Training Extractor | Personalized exercises from user games. |

These are functional boundaries, not technical deployment decisions. The Analysis Engine evaluates chess positions; the Training Engine defined in [Training Planner Design](TRAINING_PLANNER.md) generates and personalizes training programs.

## Game Importer — Approved

- Integrate with the Chess.com public API and Lichess.
- Import PGN files, including over-the-board tournament games.
- Provide a configurable initial sample, defaulting to the latest **100 rated Rapid games**.
- Incrementally synchronize new games.
- Synchronize automatically on application startup and allow manual synchronization.
- Detect duplicates.
- Filter by time control, rating, color, period, result, and source.
- Allow individual games to be excluded from diagnostics.
- Separate game import from engine analysis.

Store the following data when available:

- Original PGN and complete move history.
- Clock data.
- Player and opponent ratings.
- Time control and increment.
- Result and termination reason.
- Game date.
- Opening and ECO classification.
- Source and external game identifier.
- User notes.

Never fabricate missing data. Preserve existing data when imports fail. Separate statistics by time control and online/over-the-board play. The default sample is configurable and does not prescribe a user's account or target time control. Exact synchronization and duplicate-matching mechanisms remain **TBD**.

## Analysis Engine

### Integration Concept — Approved

Use locally installed **Stockfish through the UCI protocol**.

- Automatically detect an existing Stockfish installation.
- Allow downloading the engine from an official source if unavailable.
- Support engine updates from application settings.
- Do not require external analysis services or paid APIs.
- Allow CPU thread and memory usage configuration.
- Support offline analysis after installation.
- Respect Stockfish licensing requirements.

Exact installation, update, and technical integration mechanisms remain **TBD**. The complete stack is now Approved in ARCHITECTURE.md, but exact versions and engine download/update mechanisms still require validation. These requirements do not authorize installing an engine during this task.

### Analysis Profiles — Proposed

| Profile | Depth | Purpose |
| --- | ---: | --- |
| Quick | 14 | Preliminary analysis. |
| Standard | 18 | Default diagnostic analysis. |
| Deep | 24 | Critical position verification. |

Profile depths remain **Proposed** pending performance and reliability testing. They are not validated defaults.

### Analysis Data — Approved

- Position evaluations before and after each move.
- Best move and principal variation.
- MultiPV for selected critical positions.
- Centipawn loss.
- Stockfish WDL estimates.
- Move quality classification.
- Game phase.
- Available clock data and calculated thinking time.

### Analysis Workflow — Approved

1. Standard analysis.
2. Critical position detection.
3. Deeper verification with MultiPV.
4. Validated analytical results.

The workflow is approved; the exact profile depths above remain Proposed.

### Operational and Interpretation Rules — Approved

- Run analysis in the background without blocking training.
- Persist the analysis queue and support pause/resume.
- Avoid redundant analysis under equivalent engine settings.
- Support explicit reanalysis.
- Record engine version and analysis parameters.
- Normalize evaluations to the relevant player's perspective.
- Correctly handle mate scores.
- Compare results obtained using comparable analytical settings.
- Prefer move classification based on WDL changes supplemented by centipawn evaluation.
- Treat WDL as engine-model estimates, not calibrated predictions of an individual user's results.

Exact classification thresholds and definitions of equivalent/comparable settings remain **TBD**.

## Performance Analyzer — Approved

Measure:

- Average centipawn loss.
- WDL deterioration.
- Major error frequency.
- Opening performance and evaluations after moves 10 and 15.
- First significant opening error.
- Middlegame stability and missed opportunities.
- Endgame quality by material configuration.
- Winning position conversion.
- Defensive recovery.
- Results relative to opponent strength.
- Historical trends.

Rules:

- Classify game phases using position characteristics and material, not move number alone.
- Compare compatible time controls and engine settings.
- Account for sample size and opportunities to make errors.
- Distinguish game quality from game results.
- Avoid strong conclusions from insufficient evidence.
- Allow navigation from aggregate statistics to supporting games and positions.

Move-10 and move-15 opening snapshots do not define game-phase boundaries. Exact metric definitions, thresholds, and aggregation formulas remain **TBD**.

## Time Analyzer — Approved

Measure:

- Time per move.
- Time consumption per game phase.
- Thinking time in critical positions.
- Errors under time pressure.
- Errors after prolonged thinking.
- Errors after rapid decisions.
- Relationship between thinking time and move quality.
- Time forfeits.

Rules:

- Account for increments when calculating thinking time.
- Define time pressure relative to time control.
- Combine clock information with WDL and position evaluations.
- Consider position complexity when identifying potentially inefficient thinking.
- Exclude missing or unreliable clock data from relevant calculations.
- Distinguish observable behavior from hypotheses about psychological or cognitive causes.
- Provide move-by-move clock visualization with significant errors marked.

Exact time-pressure thresholds and thinking-time classifications remain **TBD**.

## Weakness Detector — Approved Functional Concept

Diagnostic categories:

- Tactical awareness.
- Calculation.
- Openings.
- Strategy.
- Endgames.
- Time management.
- Advantage conversion.
- Defensive play.

Evaluate training hypotheses using frequency, severity, confidence, trainability, trend and supporting evidence. Explain proposed priorities with sample sizes, confidence indicators and links to supporting positions. Order comparisons only on a validated basis.

Do not infer specific cognitive weaknesses from engine evaluations alone. Initially require user verification of diagnostic recommendations. Later provide validated priorities to the Training Engine; this later integration does not approve an adaptive planning algorithm or release assignment.

The [Weakness Detection methodology](WEAKNESS_SPECIFICATION.md) defines **Approved** high, medium and low priority bands and up to three user-approved active priorities. It separates diagnostic confidence, priority and intervention effectiveness from demonstrated competency. Operational rules and cutoffs retain their **Proposed** or **TBD** status.

## Training Extractor — Approved

The workflow below describes the full design. v0.2.0 covers identifying, classifying and verifying positions and exposing their evidence for inspection and diagnostic export. Personal Puzzle Bank, interactive position training, spaced repetition and automatic assignment are deferred to v0.3.0. See the [09.7 delivery boundary](GAME_INTELLIGENCE.md#097--training-position-extraction).

Supported exercise categories:

- Tactical Recovery.
- Threat Detection.
- Calculation.
- Positional Decision.
- Opening Correction.
- Endgame Practice.
- Advantage Conversion.
- Defensive Practice.
- Time Pressure.

Workflow:

1. Detect a critical position.
2. Verify it through deeper engine analysis.
3. Classify and generate an exercise.
4. Store it in the personal Puzzle Bank.
5. Assign it through the Training Engine.
6. Record performance and schedule reviews.

Store position FEN, source game, original move, engine variations, evaluations, and available clock data.

Rules:

- Accept multiple equivalent correct solutions.
- Reject ambiguous automatically generated tactical exercises.
- Hide the original mistake and solution during training.
- Prioritize exercises related to identified weaknesses.
- Record accuracy, solving time, and review history.
- Support manual creation, editing, and approval.
- Require additional human verification when strategic explanations cannot be reliably generated.

[Skill Tree Design](SKILL_TREE.md) now approves competency mastery-level meanings, assessment methods, review constraints, and performance-based interval adaptation directions. Separate position and competency review schedules, use novel positions, respect training budgets, and create no mandatory accumulated review debt. Exact repetition algorithms, thresholds, evidence weighting, and downgrade criteria remain **TBD**; initial review days and budget allocation are Proposed. Diagnostic weaknesses may suggest assessment but must not automatically reduce mastery. Extraction categories describe exercise content; they do not replace the exercise types or template/execution separation in TRAINING_PLANNER.md.

## User Interface — Approved

Within the existing **Analysis** navigation entry, provide:

1. Overview.
2. Games.
3. Performance.
4. Weaknesses.
5. Reports.

Provide imported/analyzed game counts, analysis queue/progress, active engine profile, training priorities, a filterable game database, an interactive chessboard, move-by-move analysis, evidence drill-down, historical comparisons, and report generation/export.

Hide unavailable statistics rather than invent values. Retain the approved persistent sidebar and hide modules unavailable in the approved release scope.

## Diagnostic Reports — Approved

Report types:

- Initial Audit.
- Monthly Review.
- Campaign Review.
- Tournament Review.
- Custom Report.

| Export format | Purpose |
| --- | --- |
| Markdown | Diagnostic reports for ChatGPT. |
| JSON | Structured analytical data. |
| CSV | Detailed statistics. |
| PGN | Games and training positions with engine variations. |

Include methodology, sample size, engine version/settings, and analytical limitations. Support comparison with historical reports. Initially require user approval of training recommendations. Skill diagnostics remain outside onboarding, and campaign reports do not make campaigns mandatory.

Exact export schemas remain **TBD**. Stage 07 separately approves versioned JSON plan imports and SQLite Backup API snapshots in portable ZIP backups. Exact analytical export schemas, plan schemas, full-data export formats, and restore/compatibility procedures remain TBD.

## Analytical Integrity — Approved

- Distinguish engine results, heuristics, and hypotheses.
- Preserve traceability to source games and positions.
- Never fabricate missing data or unsupported chess evaluations.
- Do not interpret correlation as proof of causation.
- Keep diagnostic priorities, demonstrated competence, and gamification XP separate.
- Apply all five [overarching product principles](VISION.md#overarching-product-principles--approved).
- Preserve previously approved UX/UI, Training Planner, and Gamification requirements.
- Keep the system generalized for different users.

## Open Decisions

- **Proposed:** Quick/Standard/Deep depths of 14/18/24, subject to performance and reliability testing.
- **TBD:** classification thresholds, critical-position criteria, metric definitions, aggregation formulas, phase classification details, time-pressure thresholds, and thinking-time classifications.
- **Approved:** competency assessment methods, mastery-level meanings, and review constraints in SKILL_TREE.md; diagnostic scores remain separate and cannot automatically reduce mastery.
- **TBD:** priority/confidence formulas and exact competency-specific verification thresholds/evidence rules.
- **TBD:** exact engine installation/update mechanisms, technical integration, duplicate matching, queue persistence, and analytical-setting equivalence rules.
- **TBD:** analytical export schemas, exact spaced repetition/interval/forgetting-risk algorithms, and competency-specific passing/mastery/downgrade criteria.
- **Approved** — Stack and MVP 0.1 exclusions in ARCHITECTURE.md and MVP.md, plus the v0.2.0 boundaries and v0.3.0 deferrals in [Game Intelligence](GAME_INTELLIGENCE.md). Exact dependency versions and compatibility remain **TBD**.

## Standalone Diagnostic CLI

The separate [diagnostic CLI](../tools/diagnostics/README.md) provides an evidence-gathering workflow for completed games using local Stockfish. Its standalone thresholds and report format are documented with the tool. Application integration and production analytical rules remain **TBD**.
