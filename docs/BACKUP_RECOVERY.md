# Backup & Recovery Operations

## Scope — Approved

Stage 08.8 adds Backup & Recovery beside Configuration inside Settings. It operates without network access and uses the existing local ChessForge process. Automatic checks run at startup and once per minute while the process is running. Additional synchronization, encryption and a complete updater remain outside this stage.

## Backup archive

A version 1 backup is a standard ZIP containing exactly `manifest.json` and `chessforge.sqlite3`. The manifest identifies the archive and originating installation, includes the application version, Alembic revision, UTC creation timestamp and backup type, and records the database entry's SHA-256 checksum. SQLite's snapshot includes every stored application table and committed WAL data. This release's user-owned records are stored entirely in SQLite. External material references are preserved as references. Code, logs, caches, engine binaries, device-specific backup preferences and other files are excluded.

The writer uses a private temporary directory on the destination volume and verifies the checksum, SQLite integrity and foreign-key relationships before publishing the archive with an atomic rename. It reports storage and verification failures without replacing existing backup files. Manual backups have no retention limit. The Settings list verifies archive structure, checksum, SQLite integrity and relationships before displaying an archive as available. Listed sizes describe verified ZIPs in the selected folder and available bytes describe the filesystem. The latest successful backup is a record of successful creation. Restore verifies a selected archive again.

Backups default to the `backups` directory in the application data directory. Settings accepts an existing absolute local folder, including an attached volume or a folder managed by the user's synchronization client. A changed location applies to subsequent backups. Existing archives remain in their original folder, and the settings apply to the current installation independently of database restoration.

## Schedule and retention

Daily checks use the machine's local date. Weekly periods start Monday and end Sunday. Monthly periods follow the local calendar month. When the application is open, it creates at most one scheduled archive per enabled type per period. Closed periods are not backfilled. A persisted record prevents duplicates across restarts and location changes. The current directory also provides evidence of successfully published archives after an interruption. Only the application's matching installation identifier and archive type are eligible for scheduled pruning. Pruning runs after successful verified creation and retains the new archive. Missing or unreadable configured storage is surfaced in Settings as a location and scheduling error; the scheduler retries on the next interval and clears the scheduling error after a successful check.

| Type | Default retention |
| --- | ---: |
| Daily | 7 |
| Weekly | 4 |
| Monthly | 12 |
| Pre-Update | 3 |
| Pre-Restore | 3 |
| Manual | Unlimited |

Settings lets users enable or disable periodic types and adjust retention counts. Pre-Update and Pre-Restore are mandatory when applicable. The installer uses a Pre-Update backup before updating an existing environment with the default data directory. To install against another location, pass `bash scripts/install.sh --data-dir /absolute/path`. The same hook is available without installing via `bash scripts/launch.sh --data-dir /absolute/path --backup-before-update`. A detected application version change or pending migration also triggers backup at startup before application data is altered. Start with the existing backup drive available if that directory is configured. Older raw pre-migration snapshots remain untouched and are outside the versioned ZIP restore workflow. See [Update an existing installation](../README.md#update-an-existing-installation) for the tagged release procedure. The v0.1.0 source release retains the version 1 archive format and existing migration chain.

## Settings workspace

D4.3 leads with the latest successful backup and displays location and capacity separately. The location and policy forms save independently. The policy lists Daily, Weekly and Monthly toggles with their retention counts and labels Pre-Update and Pre-Restore as mandatory when applicable. Available backups shows each verified archive's date, type and size, and contains the external ZIP action. The verified restore preview shows archive metadata and returns focus to the initiating action on cancel. See the [D4.3 manual acceptance checklist](UI_UX_AUDIT.md#d43-manual-acceptance-checklist).

## Restore

1. Finish any unfinished training session. In Settings, choose Restore on an existing archive or use Restore Backup to select an external ZIP.
2. ChessForge rejects unexpected archive entries, encryption, links, unsupported compression, split archives and oversized content. It verifies the manifest, database checksum, integrity, relationships, and declared schema structure against the corresponding release.
3. Review the type, creation time, application version and schema revision. A valid preview expires after 15 minutes. Confirm only when the current local data may be replaced.
4. ChessForge pauses admission of new API and checkpoint work and drains work already in progress. It checks again for an unfinished session, creates and verifies a Pre-Restore ZIP, disposes idle database connections, and copies the staged database into the live database with SQLite's transactional Backup API. SQLite rolls back an unsuccessful destination write. The frontend reloads and reads the restored tables.
5. The Pre-Restore archive can be restored using the same workflow if the previous state is needed again. The active local database must be managed by the one ChessForge process holding its instance lock. Close any independent database tools before restoring.

The archive must be from the same or an older supported application version and identify a known Alembic revision. Earlier revisions are migrated and initialized in an isolated staging database; the live database is untouched during preview. Newer revisions, altered table definitions, and unsupported archive versions are rejected. Staging and verification require temporary disk space. The v1 database entry is limited to 1 GiB and the ZIP itself to 1 GiB plus 1 MiB. A hard process interruption can leave a private staging directory with a `.restore-`, `.upload-` or `.creating-` prefix. With ChessForge closed, those incomplete staging folders can be removed. Published archives have a `chessforge-<type>-<id>.zip` name.

## Open-format export

Export All Data downloads `chessforge-data-v1.json`. It reads all tables and schema metadata within one explicit SQLite read transaction, so the file represents one consistent database snapshot. It includes the source schema revision, application version, export timestamp and a map of application database tables to records, retaining identifiers, original plan versions, exercise data, history changes and cross-table relationships. It is an interchange export. Use a ZIP backup for restoration.

## Game data compatibility

Stage 09.1.1 stores game metadata and user notes, moves, diagnostic flags, all source references and original PGNs in the same SQLite database. ZIP v1 captures them in its existing snapshot. JSON data export v1 includes `game`, `game_move` and `game_source`, retaining source relationships, exact stored PGN text and null values. The Alembic revision in the manifest or export identifies the schema. Restore of a v0.1.0 archive migrates the staging database before replacing live data. The released v0.1.0 application cannot restore archives with the newer revision. Backup retention and the existing archive size limit still apply to game data.


Stage 09.1.3 includes Chess.com account settings, archive checkpoints, review records and deletion suppressions in the existing ZIP and JSON export contracts. Installing or restoring an older supported archive adds these records through the normal migration chain. Restoration invalidates in-flight synchronization replies for the replaced database.

Stage 09.2.1–09.2.3 add engine installation references, selected engine metadata, resource settings and completed benchmark history to ZIP backups and JSON exports. Stockfish executables and downloaded release archives are excluded. Restored engine references require explicit revalidation; saved resource preferences are re-resolved against the current host and engine before analysis. The format remains the existing SQLite snapshot and JSON export, with no backup schema change. See [Engine Foundation acceptance](ENGINE_FOUNDATION_ACCEPTANCE.md#backup-and-recovery).

Revision `0015_analysis_data` adds all five analysis tables to the existing SQLite ZIP and full JSON export. Staged restore checks the declared structure and SQLite constraints, then replays source histories and validates analysis identity and reference semantics before accepting the preview. Supported older archives migrate with an empty analysis corpus. Multiple runs, partial evidence and historical engine identity survive restore. Engine binaries remain outside the archive. Downgrade refuses to discard existing analysis records. See the [analysis schema](DATA_MODEL.md#stage-0932-analysis-data-foundation--implemented).

The Stage 09.3.2 review adds compatible revision `0016_analysis_verification`. A supported `0015` archive is upgraded only in staging. Measurements and source relations survive the upgrade. Unsupported legacy comparison and verification claims are retained for audit without presenting them as active conclusions. For current archives, semantic validation rejects deficient eligible MultiPV and incompatible adjacent or verification pairs before replacing live data.
