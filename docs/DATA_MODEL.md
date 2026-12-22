# Conceptual Data Model

## Status — Approved Conceptual Direction

This document records the stage 07 data decisions. It defines entities and integrity constraints, not a complete technical schema. Implement only entities and migrations required by the approved release after explicit implementation authorization. See [MVP](MVP.md), [Architecture](ARCHITECTURE.md), and [Testing](TESTING.md).

## Data Model — Approved Conceptual Direction

Use SQLite as an embedded local database. No separate database server or manual SQLite installation should be required for the end user.

Conceptual entities:

| Domain | Entities |
|---|---|
| Profile | UserProfile, Settings, TrainingAvailability |
| Campaigns | Campaign, Phase, Milestone |
| Training Planner | TrainingPlan, DailyMission, TrainingSession |
| Exercise System | ExerciseTemplate, ExerciseExecution |
| Gamification | XPEvent, Achievement, Challenge |
| Game Analyzer | Game, Move, GameSource, GameAnalysis, PositionAnalysis, DiagnosticReport, Weakness |
| Skill Tree | CompetencyBranch, CompetencyCategory, Competency, UserCompetency, Assessment |
| Puzzle Bank | Position, Puzzle, PuzzleAttempt |
| Spaced Repetition | ReviewSchedule, ReviewAttempt |
| Training Library | Resource, ResourceProgress |
| Progress Tracker | RatingSnapshot, PerformanceSnapshot |
| Background Jobs | Job, JobExecution |

Preserve the previously approved training hierarchy, including optional campaigns and weekly planning.

Data rules:

- Separate planned training from actual execution.
- Preserve original plans when sessions are modified.
- Separate reusable exercise templates from executions.
- Separate competency definitions from user-specific mastery and evidence.
- Record XP through traceable events.
- Version game analyses by engine version and analytical settings.
- Use UUIDs for primary domain entities.
- Enable foreign-key enforcement and appropriate uniqueness constraints.
- Use transactions for operations requiring atomic changes.
- Store timestamps in UTC and use local timezone/calendar dates where appropriate.
- Use Alembic migrations.
- Represent genuinely missing data with NULL or appropriate explicit unavailable states.
- Preserve original PGN and use FEN for positions.
- Use appropriate database indexes.
- Use SQLite WAL mode.
- Derive statistics from authoritative source records, optionally caching aggregates.
- Recalculate affected statistics after historical corrections.
- Preserve training and analysis history.
- Support intentional deletion and export of user data.
- Store user data outside the repository and application installation directory.

Develop detailed schemas, cardinalities, constraints and migration scripts incrementally with each release.

Do not implement the full future database schema during MVP.

## Relationships and Open Schema Details — TBD

The approved training hierarchy remains **Campaign (optional) → Training Phase → Weekly Plan → Daily Mission → Exercise**. General improvement must work without a campaign. The entity list is conceptual and does not settle whether weekly planning has its own entity or is represented within TrainingPlan.

Preserve many-to-many exercise/competency relationships and separate competency definitions from mastery records, assessment evidence, and review histories, as specified in [Skill Tree Design](SKILL_TREE.md). Diagnostic priority, demonstrated mastery, rating, and gamification XP remain independent.

Exact tables, fields, cardinalities, ownership mappings, nullability, unique/index constraints, cascade/deletion behavior, timezone/calendar interpretation, aggregate caching, and schema versions remain TBD. UUIDs are approved for primary domain entities; identifiers for subordinate records are not specified here.

Develop detailed schemas, data validation, transactions, and migrations incrementally. Stage 08.1 initializes SQLite with the Alembic baseline revision `0001_foundation`. Stage 08.3 adds the [configuration schema](#stage-083-configuration-schema) after the baseline. Stage 08.4.1 adds the [Training Library schema](#stage-0841-training-library-schema). Later stages can generate a revision template with `.venv/bin/alembic -c alembic.ini revision -m "Describe the schema change"`. The launcher applies revisions using its configured data directory and pre-migration snapshot workflow. Catalogue changes, user edits, and historical corrections must preserve the evidence/history required by existing functional specifications; intentional deletion remains supported with exact semantics TBD.


## Stage 08.3 Configuration Schema

Revision `0002_profile` follows `0001_foundation`. Startup takes the existing pre-migration SQLite snapshot before applying the new revision. The migration adds only the four tables below and preserves existing rows and revision history.

| Table | Contents and constraints |
| --- | --- |
| `user_profile` | UUID primary key, single checked/unique slot, required display name, nullable username and rating. |
| `training_availability` | UUID primary key, unique profile foreign key, weekday mask in 1–127 and session duration in 1–1440 minutes. Monday is bit zero. |
| `settings` | UUID primary key, unique profile foreign key, onboarding completion flag and positive save revision. |
| `campaign` | UUID primary key, unique profile foreign key, active flag, goal, calendar date and preferred time-control text. |

Initial creation persists the profile, availability, optional campaign and completion flag in one transaction. Updates claim the current revision in SQLite before writing the related rows. Disabling a campaign marks it inactive while retaining its ID and stored values. The [configuration API](CONFIGURATION.md#local-rest-api) exposes only an active campaign. Chess.com information remains local and optional.

## Stage 08.4.1 Training Library Schema

Revision `0003_library` follows `0002_profile` and adds two tables. On upgrade, the launcher takes a pre-migration SQLite snapshot and keeps profile, availability, settings, and campaign records intact.

| Table | Contents and constraints |
| --- | --- |
| `resource` | UUID primary key, required name and resource type, optional description/category/player level/difficulty/URL/text reference/access model, JSON array of competency labels, checked origin and archive flag. |
| `resource_access` | One row per resource. The resource UUID is both the primary key and a foreign key. Check constraints restrict availability and access or ownership values. |

Catalogue initialization and user writes update the relevant tables in SQLite transactions. Archive retains both rows and the UUID. [Training Library](TRAINING_LIBRARY.md) specifies fields, API lookup, built-in IDs, and initialization. Resource progress and the planner/import reference schema remain TBD.

## Stage 08.4.2 Training Planner Schema

Revision `0004_planner` follows `0003_library`. The launcher takes a pre-migration SQLite snapshot before upgrade. Profile, campaign, availability, settings and library records remain intact.

| Table | Contents and constraints |
| --- | --- |
| `training_plan` | Stable UUID, current revision and active/inactive/archived status. A partial unique index allows only one active plan. |
| `training_plan_version` | Immutable plan metadata by plan UUID and revision, date range and optional campaign FK. |
| `training_phase` | Version-scoped logical UUID, name, objective, inclusive date range and display position. |
| `weekly_plan` | Version-scoped logical UUID, same-version phase FK, unique Monday per phase. |
| `daily_mission` | Version-scoped logical UUID, same-version week FK, unique date per version, objective and optional date-specific minutes. |
| `exercise_template` | Stable UUID, definition JSON, optional resource FK, revision, archive state and built-in marker. |
| `scheduled_exercise` | Version-scoped logical UUID, same-version mission FK, unique position within its mission, optional resource and template FKs, and copied definition and confirmation state. |

Plan writes claim the expected head revision and append a complete immutable hierarchy in one transaction. The composite keys combine the revision UUID with each logical item's UUID, so changing a date, instructions or ordering preserves valid identity and prior content. Removed missions and exercises stay in earlier revisions. A template edit updates only its own definition and revision. Duration is derived from the scheduled snapshots. Execution records are outside this migration. Revision `0005_plan_import` adds rationale to immutable plan versions and the `plan_import_receipt` table. The receipt binds an approval token and confirmation digest to the new plan UUID. The receipt and versioned program are committed in the same transaction. See [Training Plan Import](TRAINING_PLAN_IMPORT.md) for the contracts and approval workflow.

## Stage 08.5 Training Session Schema

Migration `0006_training_session` adds `training_session` and `exercise_execution` after the existing pre-migration SQLite backup. Existing plan versions, imports, and profile rows retain their format.

| Table | Contents and constraints |
| --- | --- |
| `training_session` | UUID, original mission's composite version/mission foreign key, local mission date, original budget and original planned minutes, status, optimistic revision, UTC start and finish timestamps, and a nullable monotonic timer anchor. Uniqueness on mission/date prevents duplicate starts. A partial unique index allows one In progress session across the database. |
| `exercise_execution` | Session/exercise composite key, original and current order, original exercise definition and resource display snapshot, execution status, adjusted planned minutes, active milliseconds, optional result text and notes, and nullable difficulty constrained to 1–5. |

A command commits the timer delta, exercise updates, and status or progression together. The original mission lives in the immutable plan revision, and each execution preserves the exercise as it was at start. The checkpoint transaction only accumulates elapsed active time and updates the timer anchor. Graceful shutdown settles the current timer and pauses it. Startup discards any remaining monotonic anchor and preserves the last committed duration. It increments the revision for an interrupted running session, invalidating stale commands from an open browser tab.

Revision `0007_session_presence` adds a nullable monotonic presence deadline and an execution duration revision. Browsers use the duration revision to deduplicate audio alerts across tabs and reloads. Autosave updates only record fields on unfinished exercises in an open session and leaves timer anchors and session revisions intact. A running timer receives a six-second window, renewed by each connected ChessForge tab’s event stream every two seconds while connected. The deadline bounds both live and accumulated active time. The checkpoint loop pauses expired timers and increments the session revision. Startup clears restart-invalid anchors and presence deadlines without adding time.

Reset uses a transaction to delete the exercise executions and the selected finished session by UUID. The original plan revision and other sessions remain available. Deletion frees the existing mission/date uniqueness slot so restarting creates a fresh session from the current plan.

## Stage 08.6 Calendar and History Schema

Migration `0008_calendar_history` adds three tables after the existing SQLite backup. It leaves session executions and plan revisions intact.

- `calendar_mission` holds one obligation per local date. It references the immutable mission revision and stores its published budget. Publishing, deactivating or replacing an active program updates today and future dates in the planner transaction. Ordinary changes leave earlier dates alone.
- `calendar_move` records the source revision, old and new dates, and UTC timestamp of an explicit move. The source obligation is withdrawn in the same transaction that publishes its destination.
- `session_history_change` stores an append-only sequence of before and after snapshots, with UTC timestamps and optimistic revision checks. A manual recording begins with a null previous snapshot. Corrections preserve original live timer records. Explicitly resetting a finished timer session discards its associated corrections in the same deletion transaction.

The upgrade reconstructs known days from existing sessions and the active plan. Earlier releases did not store when historical revisions were active. The migration cannot reconstruct unrecorded past obligations that have already disappeared from the active plan.

## Stage 08.7 Dashboard and Streak — Implemented

`GET /api/planner/calendar/dashboard` derives a dashboard snapshot from the published calendar, ordered move provenance, stored sessions and their latest effective corrections. SQLite provides a consistent read across these sources. No schema migration, streak counters or metric cache are introduced. Resetting a timer session removes its effects from the next dashboard snapshot. Manual sessions and corrections enter through the existing history log. See [Gamification Design](GAMIFICATION.md#consistency-metrics--approved) for formulas.

### Bonus Mission persistence

Migration 0009 adds a checked session kind and allows a null plan-version reference for bonus sessions. The existing mission identifier stores a bonus preview identifier for retry safety, scoped to the date. Exercise definitions, access references and results are stored in the shared execution snapshots. The single unfinished-session index covers both kinds. The migration preserves regular sessions, exercises and correction logs in the same transaction. Old correction snapshots default to regular. Downgrading is refused while bonus history exists.

## Stage 08.8 Backup and Recovery — Implemented

No application schema migration is required. Backup location, policy, last successful creation and period markers are stored in an atomically replaced `backup-settings.json` beside the live database. These are per-installation choices. ZIP snapshots include the complete user database and a manifest that records the format, type, schema revision and checksum. The JSON export serializes the application tables as data. See [Backup & Recovery Operations](BACKUP_RECOVERY.md).

## Stage 09.1.1 Game Data Foundation — Implemented

Revision `0010_game_foundation` follows the v0.1.0 head `0009_bonus_sessions`. It creates three tables and their indexes in one migration transaction. Startup takes the existing verified Pre-Update ZIP before upgrading an existing database. Existing tables require no rewrite or backfill. Verified with Python 3.12.3, SQLite 3.45.1, SQLAlchemy 2.1.9 and Alembic 1.20.1. Downgrade is available only when the game corpus is empty.

| Table | Identity and relationships | Data |
| --- | --- | --- |
| `game` | UUID, required local profile FK and required primary source. A deferred composite FK binds the primary source to this same game. | Standard variant, explicitly selected user color, player names and ratings by color, date and known start/end instants, rated state, time class/control, base clock and increment, result, termination, opening/ECO, starting FEN, derived content key, user notes and diagnostic inclusion. |
| `game_move` | Primary key `(game_id, ply)`. Ply counts from 1 even when a supplied starting position has Black to move. A generated predecessor and deferred self-FK enforce uninterrupted numbering. | Canonical SAN and UCI for every recorded main-line half-move, optional FEN after the move, the mover's remaining clock after that move and explicitly supplied elapsed time. |
| `game_source` | UUID and owning game FK. Unique `(provider, external_id)` when the external ID is available. The composite owner key lets a game reference its own primary source only. | Provider, opaque identifier, optional public URL/account or local filename/game number, original PGN text, optional source metadata object and recording timestamp. |

The primary source establishes the provenance of the structured game and moves. Additional sources preserve their own evidence. The repository exposes no overwrite of source evidence or main-line history. It stores each original single-game PGN as supplied decoded text, including line endings, comments and variations. The structured rows cover the main line. Source-specific metadata such as rating timing, additional clock observations and unrecognized tags can remain in the original PGN or source JSON. This stage does not infer unavailable fields. A zero clock is distinct from SQL `NULL`, and an unknown result is `NULL`. Game timestamps are UTC Unix milliseconds. `played_on` is a calendar date with day precision and carries no assumed time zone. Clock quantities are integer milliseconds. A missing initial FEN leaves the content key unavailable.

The caller supplies the complete legal standard-chess main line and any canonical positions. The storage boundary enforces supported variant, identifiers, contiguous ply order, UCI shape, field ranges, valid calendar dates, boolean values and referential integrity. Import parsers verify chess legality, SAN/FEN agreement and completeness against the source. Stage 09.1.2 implements that validation for local PGN. Normalized notation and optional replayed FENs are derivations of source moves. The content key is SHA-256 of compact JSON containing the supplied canonical starting FEN and ordered UCI list. A profile/content index supports non-unique match candidates. The profile/date index supports dated lookups. Source uniqueness, source ownership, move primary key and predecessor all have indexes.

`GameStore` writes the game, sources and moves atomically. It reads these records in one explicit transaction on the application SQLite engine, which disables DBAPI autocommit and uses WAL. The first game query pins the read snapshot until all three queries finish. The repository supports provider identity lookup, content candidate lookup and explicit attachment of additional evidence. It changes notes and diagnostic inclusion independently. Explicit internal deletion cascades to that game's moves and source references. Diagnostic exclusion leaves those records intact. Stage 09.1.2 implements local PGN matching, conflict reporting and explicit re-import after deletion. Online matching policy awaits approval. See [Stage 09.1.1 policies](GAME_INTELLIGENCE.md#source-contracts-and-proposed-import-policies).

The existing SQLite ZIP backup and JSON full-data export include all three tables. Restoring a v0.1.0 ZIP upgrades its staged copy and initializes an empty corpus before replacing live data. See [Backup & Recovery](BACKUP_RECOVERY.md#game-data-compatibility).

## Stage 09.1.2 PGN Import — Implemented

PGN imports use schema revision `0010_game_foundation`. Each source uses the exact input file SHA-256 and one-based game ordinal for its provider identifier. UTF-8 BOM, encoding and line endings can affect the file hash. The source retains the decoded PGN slice and original tags. Validated moves carry canonical SAN, UCI, FEN and available reported clocks. The import validates the declared result against any terminal outcome on the main line. The app records the confirmed color and leaves unavailable metadata as SQL `NULL`.

Preview data and retry results live in the application process. A confirmation rechecks profile identity and candidate classification inside a SQLite write transaction before creating games or linking sources. An explicitly confirmed link with differing non-identity fields appends a source row with its original PGN and tags. Canonical fields still come from the primary source. Backup and export contain committed games, moves and provenance via the existing three tables. Restoring a ZIP drops in-memory previews and receipts. See the [PGN import contract](GAME_INTELLIGENCE.md#0912--pgn-import).


## Stage 09.1.3 Chess.com Synchronization — Implemented

Revision `0011_chess_com` is additive. It preserves profiles, sessions, imported PGNs and their move records. It adds four tables, an intentional-deletion trigger, and indexed virtual projections of existing PGN `Link` and `Site` tags for source evidence lookup.

| Table | Contents |
| --- | --- |
| `chess_com_account` | One confirmed public identity per local profile, confirmation timestamp, configuration generation, filters, durable selection cursor and runtime state, including `reconfirmation_required` after a stable-ID mismatch. |
| `chess_com_archive` | Per-account/month checkpoints, freshness and conditional validators. Provider HTTP response bodies are transient. |
| `chess_com_review` | Provider ID and observation fingerprint, reason, normalized game and original evidence or malformed conflicting observation, and resolution. A skip persists for that observation. |
| `chess_com_suppression` | Provider ID, historical source account, archive month and deletion time. Holds no PGN. |

The synchronization service rechecks configuration, provider uniqueness, review status and suppression in each small write transaction. The database trigger precedes a game's cascading deletion. It records suppression for its Chess.com source IDs and removes review copies of that evidence. Existing ZIP backups and exports keep their historical contents. Committed configuration, cursors, reviews and suppressions participate in SQLite backup, restore and JSON export. Before each restore, the API gate drains admitted database work. The restore epoch invalidates a provider reply fetched against the previous database. See [Game Intelligence](GAME_INTELLIGENCE.md#0913--chesscom-integration).

Explicit game restoration can reopen the existing review row for the same provider ID and observation fingerprint. Inserting a game, appending its source, or making a review pending again commits together with suppression removal. A failed operation rolls back both changes. These review fixes use the existing schema revision and backup format.


## Stage 09.1.4 Lichess Synchronization — Implemented

Revision `0012_lichess` follows `0011_chess_com` and adds three tables and a deletion trigger. No existing game or training tables are rewritten. The application takes a Pre-Update ZIP before upgrading an existing database.

| Table | Contents |
| --- | --- |
| `lichess_account` | Independent profile configuration with public account ID, registration time, generation, filters, resumable stream bounds, checkpoint and job state. |
| `lichess_review` | Case-sensitive game ID, unique observation fingerprint per profile, reason, normalized game or raw evidence, and resolution. |
| `lichess_suppression` | Case-sensitive game ID, historical public account identity and deletion time. Holds no PGN. |

A batch commits its observations together with the recent or historical resume cursor. The account JSON can also store the exclusive upper boundary for an active or next historical window. A completed synchronization advances the high watermark and rotates the historical window. Older account JSON defaults these historical fields to null. Existing `game`, `game_move` and `game_source` rows hold per-ply millisecond clocks, original PGN and raw Lichess JSON provenance. A new observation with conflicting aligned clock readings leaves its affected canonical clocks null while keeping its original PGN, JSON clocks and warnings. Lichess creation and last-move timestamps remain distinct. The trigger records Lichess suppression before cascading game deletion in the same transaction as the existing Chess.com trigger. Full export and SQLite backup include the new tables, and restore validates and migrates older compatible snapshots before replacing live data. The [connector contracts](GAME_INTELLIGENCE.md#0914--lichess-integration) describe account and re-import behavior.

## Stage 09.1.6 Integration Audit — Implemented

The current revision remains `0012_lichess`. The update and ZIP restore were verified with a database generated by the tagged v0.1.0 code. All 19 original export tables were preserved. The audit checks legal SAN/UCI/FEN replay, both player colors, nullable clocks, provenance and atomic multi-provider suppression. A logical game linked to three sources retains its original canonical fields, notes and diagnostic inclusion. Replay uses the standard FEN en passant target after a double pawn step, including positions where no capture is available. See [coverage and limitations](TESTING.md#stage-0916-acceptance-and-integration).

## Stage 09.2.1 Local Engine Discovery — Implemented

Revision `0013_local_engines` adds `engine_installation` and the optional singleton `engine_selection`. The selection uses a foreign key to a validated installation. An installation is identified by its origin, path and executable SHA-256. Managed records have a relative `<tag>/<variant>/stockfish` path below the data directory's `stockfish/`, a release tag and version, binary variant, source link, installation time and nullable publisher archive digest. External records have resolved absolute paths and unknown release, variant, publisher digest and installation time. Both origins keep the full reported engine name, version and author when available, executable hash and UTC Unix-second validation time.

ZIP backup and JSON export include the two tables. Binary and archive files stay outside backups. Restoring marks saved rows for revalidation and retains their prior identity and validation timestamps. A restored relative reference is resolved against the current data directory. Missing binaries remain missing until explicitly selected or installed. Downgrade refuses to discard existing engine metadata.

The API derives managed `archive_verification` from the persisted publisher digest: `publisher_sha256` only when an archive digest was supplied and matched during download, and `unavailable` when no publisher digest was supplied. External installations report `not_applicable`. The separately stored executable `sha256` is always a local fingerprint and does not change archive verification status. Reinstalling a damaged version stages and validates a replacement, temporarily preserves the prior version directory through the selection transaction, and restores it if persistence fails; no additional durable recovery table is needed.


## Stage 09.2.3 Engine Resource Configuration — Implemented

Revision `0014_engine_resources` adds `engine_resource_settings` and `engine_benchmark`. The optional preferences singleton defaults to Balanced when absent. It stores the requested profile and last custom Threads and Hash values. The effective allocation is computed from current hardware and engine support. The benchmark table stores immutable completed results using a UUID, indexed UTC measurement timestamp and JSON payload. The payload retains the engine identity and executable and hardware fingerprints, methodology, effective settings, aggregate measurements, and historical recommendation or exclusion reasons.

A configuration update and each completed history insert use the existing SQLite write reservation and a single transaction. Progress, failed runs and cancelled runs are in memory. ZIP backup, restoration and JSON export include both tables. Restore requires engine reference revalidation and the next analysis verifies restored settings against current hardware and UCI limits. Historical results retain their original evidence and are marked stale when read against a changed context. Older snapshots migrate with both tables empty. Downgrade refuses to discard existing resource data.

Benchmark methodology and recommendation policy v2 retain v1 history and mark it stale when read. V2 records include profile ordering, thermal warning and coverage state, and relative timing variability. A benchmark stopped by the thermal guard has an in-memory fault and leaves completed history intact.

Stage 09.2.5 adds no schema revision. Startup recovery of interrupted managed installation publication uses the existing `engine_installation` executable fingerprints and filesystem directories. ZIP backup, JSON export and restore schemas remain unchanged.

## Stage 09.3.2 Analysis Data Foundation — Implemented

Revision `0015_analysis_data` is additive to `0014_engine_resources`. All IDs are SQLite UUID text as in the game store. Timestamps are Unix milliseconds. Nullable fields retain SQL NULL independently of numeric zero. Scores and WDL are White-centric. Data are local to the same SQLite database.

| Table and key | Fields and ownership |
| --- | --- |
| `analysis_run`, PK `id` | `game_id` references `game.id` with cascade. `game_fingerprint` is the canonical game import content key of the stored initial FEN and ordered UCI moves. Historical fields are `engine_name`, `engine_version`, `engine_sha256`, `configuration`, `search`, `methodology_version`, `evaluation_version`, `classification_version`. Lifecycle fields are `status`, `created_at_ms`, `started_at_ms`, `completed_at_ms`, `failure`, `incomplete_reason`. |
| `analysis_position`, PK `id` | `run_id` cascades from the run. `position_index` is zero-based, with 0 denoting the initial board. `fen`, `history_identity`, `search_identity` and `configuration` identify search inputs. Bounds are `requested_depth`, `time_ms`, `node_limit`, `multipv`. Observed metrics are `attained_depth`, `duration_ms`, `nodes`, `nps`. Other fields are `purpose`, `root_move`, `terminal_outcome`, `terminal_reason`, `eligibility`, `incomplete_reason`. |
| `analysis_line`, PK `(position_id, rank)` | Position cascades to ranked lines. Each stores the JSON UCI `pv`, nullable `cp`, signed nonzero `mate`, `mate_winner`, `wins`, `draws`, `losses`, `bound` and optional line `attained_depth`. |
| `analysis_move`, PK `(run_id, ply)` | `game_id` and `ply` reference the original move. `mover`, `before_id`, `after_id`, optional `verification_id`, and generated `before_index = ply - 1` anchor the evidence. Stores `cp_change`, `expected_change`, `cp_loss`, `expected_loss`, `preliminary_classification`, `verified_classification`, `position_state`, `phase`, `clock_before_ms`, `clock_after_ms`, `thinking_ms`, `clock_validity`, `clock_provenance`, `classification_version`, `verification_status`, `unresolved_reason`. |
| `analysis_critical`, PK `id` | `run_id`, `position_index` and `position_id` anchor the candidate. `move_ply` optionally joins to the analyzed move at `position_index + 1`. Stores `flag`, `flag_version`, `provenance`, `severity`, optional `verification_id`, `verification_status`, `reason` and optional `supersedes_id`. The latter links a candidate revision to its prior flag at the same run and position. |

Configuration objects contain positive `threads`, `hash_mib` and typed scalar UCI `options`. The run search object contains nullable depth, time, nodes and MultiPV as defined on positions. A run requires at least one search limit. FEN includes the standard en passant target even when it cannot be captured. The versioned history digest includes the canonical initial FEN and actual legal UCI prefix. Exact search digests also include the FEN, historical engine name/version/hash, effective position options, limits, purpose, optional constrained move, terminal metadata and policy versions. Callers must record any search-affecting network, tablebase or reset identity in the configuration or methodology. A digest identifies the inputs, so independent outcomes can share it.

The schema checks digest shape, allowed status and color values, timestamp ordering, positive limits, nonnegative metrics, score exclusivity, mate sign/winner, and complete nonnegative WDL summing to 1000. Lines have rank 1–256 and the repository checks continuity, count and legal distinct PV roots. A position may preserve bounded, partial or missing evidence with a reason. Eligible searched lines require an attained exact score, WDL and legal nonempty PV. An automatic checkmate/draw stores outcome and reason with no search metrics and no lines. The result field on the source game alone does not establish a terminal board.

Unique composite parent keys `analysis_run(id, game_id)` and `analysis_position(run_id, id, position_index)` enforce same-game and same-run ownership in SQLite. Before and after references require indexes `ply - 1` and `ply`. Verification references for a move target the before index. The repository checks that they force the original move, determines color from the board and verifies supplied deltas against eligible adjacent evidence. Signed changes use mover-relative after minus before. Loss is the nonnegative magnitude of a negative change. Thinking time requires an explicit valid derivation and provenance. The repository stores supplied labels without assigning them.

The explicit indexes are `ix_analysis_run_game_created(game_id, created_at_ms, id)`, `ix_analysis_position_search(search_identity)` (nonunique), `ix_analysis_position_run_index(run_id, position_index)`, `ix_analysis_move_source(game_id, ply)`, and `ix_analysis_critical_run_index(run_id, position_index)`. Primary and unique keys add SQLite indexes. No engine-installation foreign key is used.

`AnalysisStore.create_run` binds a run to the current source fingerprint. `append` writes positions, lines, moves, flags and optional lifecycle changes in one transaction. `update_lifecycle` uses that transaction contract. A completed run has finished processing. Evidence coverage and analytical eligibility are reported separately. Finalized runs preserve partial or unresolved evidence and reject further writes. Callers can append a linked revision for a candidate, keeping both observations. Move records have one row per source ply in a run. A pending move in an incomplete run can receive one explicit verification decision in a batch, preserving the preliminary label and adjacent evidence.

`read` returns the complete available evidence in one read snapshot. `history` lists runs by creation time and ID. `find_search` returns all matching measured records. Live application callers use `admitted` around a repository operation. `delete_game` delegates to game deletion in a write transaction and preserves provider suppression triggers. Diagnostic exclusion does not alter analysis. ZIP backup, semantic validation on staged restore and JSON export cover all five tables. A populated corpus blocks destructive downgrade.

### Review hardening in 0016

`0016_analysis_verification` adds nullable `verification_reference_id` and `legacy_claims` columns to `analysis_move` and `analysis_critical`. The existing `verification_id` remains the played-move constrained search for move verification. The new ID references an unrestricted search at the same position. Its SQLite foreign key references the position ID. The repository also checks both references' run and position ownership, constraint role, eligibility and matching search inputs. Historical engine identity is shared through the run. Critical move decisions use the same pair. A position-only flag can use an unrestricted verification observation without a played-move search. A verified decision keeps the preliminary label and adjacent evidence.

Search compatibility requires the same effective configuration and requested depth, time, nodes and MultiPV. For time- or node-only comparisons, attained depths must also match. Adjacent comparisons with an exact terminal outcome can use that outcome without search metrics. Reported deltas require eligible comparable adjacent evidence. Eligible MultiPV requires exactly `min(requested MultiPV, legal root count)` distinct eligible lines for unrestricted searches, or one eligible line for a constrained root. Incomplete searches can retain fewer lines.

The repository derives coverage on each returned run summary. It counts recorded standard positions, eligible standard positions that match the run settings, recorded source moves and moves backed by compatible eligible adjacent searches. Exact terminal positions also count. Eligibility is unusable, partial or eligible. The comparable flag requires both completed processing and complete eligible standard coverage. Processing may finish with partial or unusable evidence. Raw ZIP and JSON export retain the stored processing status and evidence from which coverage is derived.

The migration leaves schema revision `0015` intact. It conservatively reclassifies deficient legacy eligible MultiPV as incomplete without deleting lines. It demotes one-sided or invalid legacy verification decisions to unresolved and retains unsupported verification claims and incompatible reported deltas in `legacy_claims`. Valid prior comparisons remain active. Identifiers, preliminary labels and legal search measurements are preserved. Staged restore uses the same additive migration for older ZIPs and validates the resulting evidence by replay. A downgrade with any analytical run is refused.

## Stage 09.3.3 Analysis Job Queue — Implemented

Revision `0017_analysis_queue` adds `analysis_job`. Each job owns a distinct Analysis Run through a composite foreign key. Game deletion cascades through the run to the job and evidence. The run stores the requested engine identity, configuration, limits and policy versions. The job stores insertion sequence, priority, processing state, last update, reason, committed step count, JSON checkpoint and the current worker lease. The partial unique index prevents equivalent active requests (queued, running or paused). Equivalence ignores priority, timestamps and generated IDs. Higher priority runs first, then insertion order.

The worker publishes each evidence batch, run lifecycle change and checkpoint in one SQLite transaction. Each publication checks the current lease, so a deleted, paused, cancelled or superseded claim cannot publish. Startup and restore requeue interrupted claims from their last committed checkpoint and preserve paused jobs. Revision `0018_queue_controls` adds a singleton global pause flag, initially off, and a mutation identity for each job. Global pause atomically revokes any running lease and requeues the job at its last committed checkpoint. It blocks new claims until global resume. Individual pause states and reasons persist independently, including across restart and restore. A job resume validates its snapshot under restore admission and commits only if the job is still paused with the same mutation identity. ZIP archives and JSON exports include the queue and its control state. Restore validates job/run consistency and the presence of the control record before replacing live data.


## Stage 09.3.4 Standard Game Analysis

Standard policy v1 uses the existing run, position, line, move and job tables. Each committed step writes one standard position, its preceding move when present, and the UUID of that position as the checkpoint. The next step reads only that adjacent observation from accumulated evidence. Adjacent moves link to the same observation within the run. Incomplete observations remain linked for audit and supply no eligible comparison. Coverage distinguishes committed positions and moves from eligible positions and comparisons. A board-proven checkmate stores the winner and checkmate reason, which imply zero plies to mate.

Stockfish score, bound, native WDL, depth and PV come from one scored UCI message. Only a legal PV, an exact score, valid native WDL and attained target depth qualify engine evidence for comparison. Move deltas are signed in the mover's perspective. Bounds, depth shortfalls, missing values and unresolved classifications are retained. The position duration measures elapsed search time, including stop acknowledgement when needed.


Revision `0019_standard_pending` restores pending verification for standard v1 comparisons that were previously marked unresolved solely because they awaited same-root mate-transition or equivalence evidence. Existing terminal unresolved reasons and accumulated search evidence are preserved.

## Stage 09.3.5 Critical Position Analysis

The `standard-critical-v1` run retains the final standard position UUID and tracks a separate critical cursor, ordered candidate references, search references and budget counters in the existing job checkpoint. Critical observations use `critical_*` purposes and preserve the unrestricted, forced and alternative searches independently. A completed run can include rejected, skipped and unresolved candidates without changing its standard coverage. Candidate revisions link to their preliminary rows. An existing terminal move decision remains intact when the critical flag supplies additional evidence.

Critical checkpoints record `consumed_ms` and `reserved_ms`, the latter including the live allowance. Each settled search charge records the ply, search role and active milliseconds and links to the position observation when committed. Interrupted charges carry an estimate marker if a crash made elapsed time unavailable. The durable reservation ID identifies the lease entitled to settle that attempt. Previously written checkpoints without `consumed_ms` use the original five-second accounting until an active job is next claimed.

## Stage 09.3.6.3 Evidence Reuse

Revision `0020_evidence_reuse` adds nullable `search_protocol`, `reuse_lookup_us` and `reuse_origin` to `analysis_position` and a persistent `fresh` flag to `analysis_job`. Existing evidence retains its original v1 digest. Native searches recorded with an explicit protocol use the [v2 search identity](ANALYSIS_SPECIFICATION.md#reuse-and-statistical-comparison) and the existing search index. A nullable lookup duration distinguishes misses from searches made with reuse disabled. `reuse_origin` holds the original game, run and position UUIDs and the original search purpose through successive copies.

Each reused position and its lines belong to the receiving run. Origin UUIDs are historical identifiers without foreign keys. A source game or run can be deleted while the receiving run keeps both the observation and its origin identifiers. The worker publishes the copy, dependent evidence, lookup measurement and checkpoint in one lease-checked transaction. Restore validates the digest, chess evidence and the original observation when it is present.

## Stage 09.3.6.4 Analysis Performance

Revision `0021_analysis_performance` adds a fixed-size performance aggregate, a compatibility key, a queued-since timestamp and the standard position total to each analysis job. The migration backfills progress and waiting metadata for existing jobs. Historical timings begin with measured execution. The aggregate updates in the existing claim, checkpoint publication and interruption transactions. Analysis backup and restore carry the timings with their jobs, and deleting the job removes its sample. Snapshot validation checks the frozen job settings and committed step count against stored performance metadata.

## Stage 09.4.2 Analysis Overview

The Overview derives coverage from existing run, position and move records in SQLite. No schema migration or stored corpus counter is required. The database groups evidence per run and selects the strongest coverage per game. Corpus and preview queries run in a single read transaction. See the [coverage semantics and queue read contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-explorer-backend-contract).

## Stage 09.4.3 Game Library

Games and Overview share the distinct-game evidence aggregation. Library queries scope coverage to the visible page when no coverage filter is active. With a coverage filter they evaluate the games matching the metadata filters before paging. The metadata projection preserves nullable fields and summarizes linked providers without reading full games or run evidence. Diagnostic inclusion writes the existing `game.included_in_diagnostics` flag under restore admission. Standard batch admission freezes one engine configuration and creates all jobs in a single queue write transaction. No database migration or archive change is required.

## Stage 09.5.2 Analytics Revisions

Revision `0022_analytics_revision` adds a transactional revision ledger for game analytics. The empty key holds the high-water mark, and each changed canonical game has its latest revision. Existing games start at revision zero. SQLite triggers advance the ledger in the same transaction as changes to report-relevant game fields, primary source metadata, canonical moves and completed evidence. Completion, import, diagnostic inclusion changes and deletion are reflected at commit. A deleted game's ledger entry is removed; the high-water mark still advances. Telemetry-only fields, job checkpoints and writes to unpublished evidence do not advance it.

SQLite backup and restore carry the ledger with the source records. During restore preview, staged databases from older revisions receive the zero high-water mark through migration. Current backups preserve the saved high-water mark and game revisions exactly. Staged validation rejects a missing or invalid counter, orphan game revisions and revisions outside the ledger bounds before replacing the live database. Read-only consumers observe committed revisions and derive their own filter scope. A restore closes the retained reader before file replacement and discards process-local reports and evidence indexes. The ledger contains no report values. Phase Analytics and Time Analytics can reuse the reader and scoped snapshot checks, with any additional input fields registered when those stages are implemented.

## Stage 09.5.4 Clock Input Revisions

Migration `0023_clock_revisions` extends the existing ledger triggers to track changes to the primary source's original PGN and the canonical per-move remaining clock. These fields determine whether recorded-debit endpoints are usable. The report derives clock metrics and evidence from the same revision-checked source and analysis snapshots. The migration preserves existing records and ledger values.

## Stage 09.6.3c — Hypothesis Persistence

Revision `0024_hypotheses` adds five tables without rewriting existing data.
`training_hypothesis` stores the immutable identity. `hypothesis_revision` stores
ordered proposal snapshots with methodology, confidence, rationale, optional user
review, priority, effectiveness and archive state. `hypothesis_evidence` deduplicates
canonical JSON snapshots by game, ply and source revision. Ply zero denotes the
game. `hypothesis_revision_evidence` enforces one role per game or decision slot
within a revision. `hypothesis_alternative` links a revision to other hypotheses.

`HypothesisStore.save` serializes writes through the shared engine and commits the
identity, revision and all links together. It returns the existing revision for an
identical current submission. Changed submissions need the expected revision.
Review IDs are single-use per hypothesis. Historical confirmation remains stored on
its exact revision. The original confirmation rule used source freshness and archive state. The 09.6.3d schema and confirmation contract below supersede that rule. Live callers use the existing restore admission gate.

`observation_reference` captures the engine contract, cohort, window, denominators,
findings and game provenance. The source game ID is a historical reference.
Deleting a game leaves the hypothesis snapshot readable with source status
`unavailable`. Source edits and reanalysis invalidate conservatively through the
game analytics revision ledger. A newer hypothesis revision can supersede an
evidence slot independently of source status. The 09.6.3c repository does not infer semantic equivalence, recompute observations, or enforce validation criteria.

Startup takes the existing Pre-Update backup. Downgrade refuses to discard
hypothesis history. ZIP snapshots and JSON exports include the five tables. Restore
checks the release schema, SQLite integrity and foreign keys, and migrates older
snapshots with an empty hypothesis store. See the
[decision record](DECISIONS.md#stage-0963c--hypothesis-persistence).


## Stage 09.6.3d — Diagnostic Validation and Intervention Review

Revision `0025_diagnostic_review` adds two local tables and an optional position
inventory on `hypothesis_evidence`. It preserves existing proposal JSON and IDs.

| Storage | Contract |
| --- | --- |
| `diagnostic_validation` | UUID record ID and composite foreign key to the exact hypothesis revision. JSON definition captures the protocol, frozen samples, exposure, evidence IDs and competing revision references. Optional final assessment stores individual measurements, aggregates, coverage, integrity findings, user and qualitative review, and outcome. |
| `training_intervention` | Same revision and record structure. Definition includes approval, dose and separate practice and transfer criteria. Assessment retains the delivered dose, follow-up rosters, measurements, reviews and both comparisons. |
| `hypothesis_evidence.position_inventory` | Optional canonical pre-move position keys recovered by legal replay while the exact linked game revision is current. Game-level links capture the game's pre-move positions. Existing observations can supply historical decision positions where available. |
| `hypothesis_revision.content.validation_id` | Optional UUID of the supported validation used for the confirmation revision. The write path checks the link, reviewed basis and source freshness in the same transaction. Older proposal JSON reads with a null reference. |

The composite foreign keys protect the anchored hypothesis revisions. The
repository validates nested references and stores definition and assessment
payloads in the shared SQLite write transaction. The assessment and its timestamp
are committed together. Reusing an ID with the same definition or repeating an
identical review is idempotent. A changed assessment requires a new record.
History returns persisted outcomes and separately computes current source status.
Canonical local game IDs and their analytics revisions are historical references.

Pre-Update backup, ZIP restore and JSON export include the new storage. Restoring
a 0024 backup migrates it with empty review tables. Existing confirmed snapshots
remain in history and require independent validation for current confirmation.
Downgrade refuses to discard review records or confirmation provenance.


## Stage 09.6.3e — Continuous Evidence Refresh and Priority Proposals

Revision `0026_weakness_refresh` adds three tables. Existing hypothesis and
validation data stays in place. Earlier hypothesis-level priority values are
authored context and do not populate approved slots.

| Storage | Contract |
| --- | --- |
| `weakness_refresh` | Append-only snapshots by canonical filter JSON and source signature. The newest signature is the durable checkpoint for that scope. Content includes evidence versions, compatible metric summaries, factual observations, objective candidates and changes. |
| `training_priority_proposal` | UUID keyed author request, exact hypothesis revision foreign key, optional refresh snapshot reference, evidence and limitation snapshot, optional immutable user review and unique approval generation. |
| `active_training_priority` | One approved slot per hypothesis, referencing the approving proposal generation. SQLite constrains slots to the integers 1–3. |

The refresh computation reads outside the write transaction and commits only
against the same analytics high-water mark. Scope comparison is repeated under
the writer lock before inserting. Approval reserves the SQLite writer before
checking its generation and records the user review and slot change atomically.
Rejection records a review without allocating a slot or incrementing the
generation. ZIP backup, restore and JSON export include the new tables. Old
snapshots migrate with empty refresh and priority history. Downgrade refuses to
discard persisted records.

## Guided Training Stage 1 storage

Revision `0027_guided_training` adds nullable `exercise_execution.guided_progress`
after the existing pre-migration backup. Template and scheduled exercise JSON
definitions support the nullable `guided_scenario` field. The initial local
scenario ID is `guided_practice`. Older definitions and execution history
without guided fields continue to load.

Starting an assigned exercise snapshots the scenario and initializes progress
for its session/exercise key. The progress document contains the scenario ID,
scenario version, progress revision, selected step ID and optional notes
keyed by step ID. The first version uses `prepare`, `practice` and `reflect`.
The progress revision starts at 1. The existing execution record PUT uses the
submitted progress revision as its expected revision. A confirmed write
increments that revision without changing the session revision or timer.
A retry of an identical already-committed write succeeds. A stale write
with different content returns a conflict.

Pending drafts use the existing per-session browser session storage. On a
conflict, the draft remains visible for recovery until the user discards it.
Only confirmed writes survive closing the tab. Finished history and its
correction snapshots retain the guided progress alongside ordinary notes.
JSON plan import and training context export retain their existing formats.

The backend scenario registry defines the ordered steps for each version.
New executions use the latest version. Existing executions resolve their
saved version, including in Calendar history. The session API derives
`guided_steps` from the saved scenario and version. Only progress and notes
are stored. The registry defines the initial and final steps and which note
keys are accepted, so scenario versions can vary in length and step IDs.
Retain existing definitions when adding a version.
