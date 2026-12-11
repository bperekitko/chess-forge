# Technical Architecture

## Status and Scope — Approved

Stage **07 — Technical Architecture** is completed. The Approved architecture is implemented within the accepted v0.1.0 MVP scope. The [roadmap](ROADMAP.md#stage-08-implementation-breakdown) records delivery and user acceptance. The [release verification](PRE_RELEASE_STABILIZATION.md#v010-release-verification--stage-089) covers the Ubuntu source installation and lifecycle.

The stack, modular-monolith architecture, platform direction, integration constraints, offline boundary, lifecycle direction, backup strategy, and [MVP 0.1](MVP.md) scope are Approved. Exact dependency versions/compatibility, detailed schemas, packaging/update mechanisms, and remaining domain algorithms are TBD. Earlier Proposed analytical depths, priority scale, and review defaults remain Proposed.

## Technology Stack — Approved

| Area | Technology |
|---|---|
| Frontend | React + TypeScript |
| Build tool | Vite |
| Styling | Tailwind CSS |
| Backend | Python + FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy |
| Database migrations | Alembic |
| Chess logic | python-chess |
| Interactive chessboard | react-chessboard |
| Chess engine | Stockfish through UCI |
| Charts | Recharts |
| Backend testing | pytest |
| Frontend testing | Vitest + Testing Library |
| End-to-end testing | Playwright |
| Version control | Git + GitHub |
| Continuous integration | GitHub Actions |
| Python linting and formatting | Ruff |
| Python type checking | mypy |
| Frontend linting | ESLint |
| Frontend formatting | Prettier |
| Frontend type checking | TypeScript Strict Mode |

Use pinned dependency versions and reproducible installations.

Exact versions and compatibility must be verified before implementation. Review dependency licensing, especially Stockfish and python-chess, before application distribution.

The first group of pinned versions is recorded under Project Foundation below.

## Platform Support — Approved

ChessForge is a cross-platform, local-first application targeting:

- Linux.
- Windows.
- macOS.

Ubuntu is the initial development and testing environment, not a platform restriction.

Avoid unnecessary operating-system-specific dependencies. Official support for each operating system requires appropriate validation and testing.

Additional constraints:

- Single-user application.
- Browser-based interface.
- Localhost-only backend.
- No mandatory authentication or registration.
- No mandatory cloud services.
- No paid API dependencies.
- No Docker, Redis or microservices for MVP.
- One repository containing frontend and backend.

## Application Architecture — Approved

Use a modular monolith with a separate frontend and backend, communicating through REST API.

Conceptual architecture layers:

1. Presentation — React frontend.
2. API — FastAPI endpoints and request validation.
3. Application — use cases and operation coordination.
4. Domain — business rules and training logic.
5. Infrastructure — persistence, Stockfish and external integrations.

Target backend modules:

- Profile.
- Campaigns.
- Training Planner.
- Training Engine.
- Gamification.
- Game Analyzer.
- Skill Tree.
- Spaced Repetition.
- Puzzle Bank.
- Training Library.
- Progress Tracker.
- Background Jobs.

Modules are functional boundaries, not independent deployment units.

Suggested repository structure:

```text
chess-forge/
  frontend/
    components/
    features/
    pages/
    hooks/
    services/
    styles/
  backend/
    api/
    core/
    database/
    modules/
    integrations/
    schemas/
  tests/
    unit/
    integration/
    e2e/
  docs/
  scripts/
```

The directory layout is a conceptual starting point, not a requirement to create empty directories or premature abstractions.

Architecture rules:

- Keep business logic independent of UI.
- Define clear module responsibilities.
- Use one shared database with explicit data ownership.
- Isolate external integrations through adapters.
- Execute expensive chess analysis outside the request-response cycle.
- Support independent module testing.
- Implement modules incrementally according to approved release scope.
- Avoid unnecessary abstractions and speculative infrastructure.

## External Integrations — Approved

### Chess.com

- Published Data API.
- Public game archives and statistics.
- Username-based access without user credentials or API keys.
- Incremental synchronization.
- Account for caching, rate limits and connection failures.

Stage 09.1.3 uses the existing pinned HTTPX client and an asynchronous loopback backend worker. Network fetches and PGN processing run outside request handling for training. A bounded database operation enters the same restore gate used by local routes. The persisted configuration generation rejects writes after an account or selection change. The in-memory restore epoch rejects a reply obtained against the previous database. Monthly checkpoints and retries are stored with the local profile's confirmed account. Provider requests are serial, use fixed HTTPS endpoints without environment proxies or redirects, and enforce deadlines and response limits. See the [integration contracts](GAME_INTELLIGENCE.md#0913--chesscom-integration).

Every job fetches the public player profile before archive access. A changed stable player ID durably blocks synchronization and invalidates writes from an in-flight job under that account until explicit confirmation.

### Lichess

- Public API for publicly available games.
- No authentication required for the approved public-game import scope.

Stage 09.1.4 uses the existing HTTPX and PGN parser. Lichess streams public NDJSON with provider-supplied PGN and uses its own account verification, independent recent and rotating historical checkpoints, and rate-limit policy. Both online connectors share reconciliation, review operations, job supervision, retry calculations and bounded database transactions. A single restore gate coordinates SQLite writes. Restoring a backup clears PGN previews and invalidates both connector epochs before either worker can commit a stale reply. Providers can run their network requests concurrently with each other and with training. The [Lichess contracts](GAME_INTELLIGENCE.md#0914--lichess-integration) define its local routes and source semantics.

Stage 09.1.6 queues import confirmations, online persistence and training-session mutations through one write reservation per application database engine. Workers take the reservation before opening a short SQLite write transaction and release it after commit or rollback. The restore gate still admits and drains each database operation. The reservation does not cover provider requests, PGN parsing or reads. SQLite retains responsibility for durable integrity and readers retain WAL snapshots. See the [integration audit](TESTING.md#stage-0916-acceptance-and-integration).

### Stockfish

- Local UCI process.
- Detect an existing engine.
- Support official-source downloads and updates.
- Select compatible engine builds for the operating system and CPU.
- Configurable CPU threads and memory.
- Local result storage.
- Persistent analysis queue with interruption recovery.
- No mandatory external analysis services.

Stockfish integration belongs to a later release, not MVP 0.1.

Stage 09.2.1 uses the existing HTTPX and python-chess dependencies on Ubuntu Linux x86-64. The installer uses bounded HTTPS requests to the official GitHub repository and follows asset redirects only to approved GitHub release storage. It stages versioned files under the application data directory, extracts the expected binary and notices without following archive paths or links, validates UCI identity and readiness with a process-group deadline, then publishes the directory and commits the selection. Existing working versions remain available for explicit rollback. Discovery never launches a file. UCI validation runs a trusted existing executable only after explicit authorization and does not provide a sandbox.

The restore gate admits the final filesystem publication and metadata commit. A restore invalidates pending activation, preserves the file system, and marks restored references for revalidation. Missing files and offline release lookups are independent of startup and training. See the [local API contracts](GAME_INTELLIGENCE.md#0921--engine-discovery--installation).


Stage 09.2.2 adds a lazy asyncio UCI process owned by the engine service. Each single-position call verifies the selected fingerprint and has a fresh UCI game context. Analysis and engine mutations reserve mutually exclusive work in the event loop. Backup restoration drains admitted requests and allows the in-memory analysis cancellation endpoint to join the drain. Once all admitted requests exit, restore has exclusive access and closes the engine before replacing SQLite. Graceful shutdown falls back to process group termination. Analysis results stay in memory.

Stage 09.2.3 reads Linux procfs, sysfs and cgroup v1/v2 limits without elevated privileges. It resolves a saved profile against the current hardware and Stockfish UCI options before every search. An event-loop reservation coordinates engine analysis, installation, resource configuration and benchmarking. Each counterbalanced benchmark block uses a fresh process and leaves the saved profile intact. A thermal guard polls CPU sensors during warm-ups and measured searches. The guard stops the child workload on a critical reading and keeps warning state separate. The benchmark holds restore admission until processes are reaped and the finished result is committed. A cancellation request can join the drain. The benchmark uses the existing subprocess and SQLite mechanisms. See [resource configuration](GAME_INTELLIGENCE.md#0923--resource-configuration).

Stage 09.2.5 reconciles interrupted managed-install publication during Engine service startup. Variant-specific recovery names bind recovery to the exact managed destination. Startup checks directory contents and registered fingerprints before cleanup. Legacy names are eligible only for unambiguous restoration. The reconciliation never launches binaries or changes SQLite. Ambiguous paths, symlinks and unrecognized files are left untouched and logged. No migration or backup format change is introduced. See [D-057](DECISIONS.md#d-057--interrupted-managed-install-recovery--approved) and the [acceptance report](ENGINE_FOUNDATION_ACCEPTANCE.md).

### ChatGPT

Use file-based integration rather than direct OpenAI API integration.

Workflow:

1. Export diagnostic reports in Markdown or JSON when the relevant analysis functionality is available.
2. User provides the report to ChatGPT.
3. ChatGPT prepares a structured training plan.
4. User imports the plan into ChessForge.
5. ChessForge validates the plan.
6. User previews and approves changes.
7. ChessForge creates the training schedule.

Use versioned JSON schemas for training-plan interchange.

Validate structure, references, resource availability and training constraints.

Invalid imports must not damage existing data.

Structured training-plan import is part of MVP 0.1; automated diagnostic report generation belongs to later releases.

### Other integrations

- Local PGN file import.
- External educational resource links.
- Separate adapters for external services.
- Handle connection failures, retries and service limits.
- Do not automatically transmit private user data.
- Retain previously imported data for offline use.

Verify current external API contracts before implementing each integration.

## Offline Operation — Approved

The following functionality must operate offline once installed and supplied with necessary local data:

- Daily training.
- Calendar and training history.
- Gamification.
- Local Stockfish analysis.
- Skill Tree.
- Personal Puzzle Bank.
- Spaced repetition.
- Local report generation.
- Backup and restore.

Internet access is required for:

- Chess.com and Lichess synchronization.
- Downloading or updating Stockfish.
- Online educational resources.
- ChatGPT consultations.
- Checking and downloading application updates.

Feature availability remains dependent on the approved release scope.

## Installation & Lifecycle — Approved

Lifecycle:

1. Install required application components.
2. Initialize the database and configuration.
3. Run onboarding for new users.
4. Detect or configure Stockfish when its functionality becomes available.
5. Start the local backend.
6. Open the interface in the browser.
7. Perform enabled external synchronization without blocking the interface.
8. Safely persist data and stop managed processes on shutdown.

MVP distribution:

- Installation and launch scripts.
- Initial validation on Ubuntu.

Later distribution:

- One-click launcher.
- System shortcuts.
- Cross-platform installers.

Security and process management:

- Bind backend to loopback interfaces only.
- Prevent unauthorized requests from unrelated websites.
- Validate API requests.
- Prevent duplicate backend instances.
- Recover interrupted sessions and, when available, analyses.
- Maintain local diagnostic logs.
- Store application data outside the installation directory.

Update direction:

- Check GitHub Releases.
- Require explicit user approval before updates.
- Create a backup before database migration.
- Preserve settings, history and progress.
- Support independent Stockfish updates.
- Support rollback with compatible backup data.

Exact packaging, launcher, update and rollback mechanisms remain TBD. Do not require a complete automatic updater for MVP.

## Backup & Recovery — Approved

Use SQLite Backup API for consistent database snapshots, including when WAL mode is enabled.

Default backup policy:

| Backup type | Frequency | Retention |
|---|---|---|
| Daily | Once per day while application is in use | 7 |
| Weekly | Once per local Monday–Sunday week | 4 |
| Monthly | Once per local calendar month | 12 |
| Pre-Update | Before application/database updates | 3 |
| Pre-Restore | Before replacing the live database | 3 |
| Manual | On demand | No automatic deletion |

These defaults are user-configurable.

Backups include all available user data:

- Profile and settings.
- Campaigns and plans.
- Training history.
- Gamification records.
- Imported games and analysis results.
- Competency evidence.
- Personal puzzles.
- Review schedules.
- Locally managed educational materials.

Exclude application code and Stockfish binaries.

Backup requirements:

- Portable ZIP archive containing database snapshot, managed local files and version manifest.
- Integrity and compatibility validation before restoration.
- Protect current data with a backup before restoring.
- Support configurable backup location.
- Allow external disks and user-managed cloud-synchronized folders.
- Support cross-platform data portability.
- No mandatory cloud synchronization.
- Distinguish complete backups from open-format data exports.

Backup & Recovery UI should support:

- Backup status and latest successful backup.
- Available backups.
- Storage location and usage.
- Create Backup.
- Restore Backup.
- Export All Data.
- Change Backup Location.

Stage 08.8 implements local backup management, scheduled creation and retention, verified restoration, and versioned JSON export. See [Backup & Recovery Operations](BACKUP_RECOVERY.md) for archive format, compatibility and recovery procedures.

## Related Specifications

- [Data Model](DATA_MODEL.md): Approved conceptual entities and data rules; detailed schemas are incremental.
- [MVP](MVP.md): Approved 0.1 scope, exclusions, and acceptance criteria.
- [Testing](TESTING.md): Approved quality strategy and Definition of Done.
- [Requirements](REQUIREMENTS.md): functional requirements and open domain details.
- [Decisions](DECISIONS.md): architecture decisions and remaining uncertainties.

## Unresolved Details and Cross-Document Interpretation — TBD

- Exact dependency versions and compatibility must be verified before implementation; licensing review is required before distribution. Foundation versions were verified on Ubuntu. Later-release dependencies and APIs still require verification.
- Platform targets are Linux, Windows, and macOS. The 08.1 foundation was validated on Ubuntu. Cross-platform installers are later work.
- The earlier Approved no-registration/no-authentication access model remains in force. The new wording “no mandatory authentication” does not introduce an optional authentication feature. Stage 08.1 implements the local HTTP boundary described below.
- Startup migrates SQLite before serving the browser. The browser loads configuration from the local API and opens onboarding only when the API confirms setup is incomplete. See [Local configuration](CONFIGURATION.md).
- Remaining integration API contracts, adapter retries and rate limits, graphical packaging, and complete application update and rollback remain TBD. Foundation launch, request protections, instance control and logging are implemented as described below.
- MVP approval includes streak behavior, and D-042 defines completion percentage for a single session. Daily aggregation, week boundaries, and detailed rescheduling edge cases remain open from Gamification Design. Resolve relevant acceptance-critical details before implementing those rules; do not silently invent them.
- Versioned JSON plan interchange is Approved, including validation, preview, and user approval. The [v1 context and plan contracts](TRAINING_PLAN_IMPORT.md) define reference handling and validation. Future schema compatibility remains TBD. Automated diagnostic reports are unavailable in 0.1; importing a ChatGPT-prepared plan does not require them.
- Stage 08.8 implements the approved backup defaults and management UI for 0.1.
- Preserve the Approved weekly training hierarchy even though the conceptual entity table does not prescribe a separate WeeklyPlan entity. Exact mapping, cardinalities, and constraints remain TBD in DATA_MODEL.md.


## Project Foundation — Implemented

Build the React frontend with Vite during installation. FastAPI serves the built files and REST API at either local address, `http://127.0.0.1:8765` or `http://localhost:8765` by default. The frontend and API share the origin of the selected address. This enables offline startup with a single foreground Uvicorn process. `GET /api/health` checks the database connection. The application shell reports the result and rechecks the endpoint while the page is open.

The launcher binds only to IPv4 loopback, disables proxy-header trust, and holds a per-data-directory OS file lock through shutdown. The HTTP boundary accepts exactly one Host header with either local hostname and the configured port. It checks any Origin against the requested address, rejects foreign Fetch Metadata, and requires a matching Origin for write methods. Server responses restrict framing and resource loading. The server closes its database pool and releases the instance lock on shutdown.

Use the platform user data directory for SQLite and rotating diagnostic logs. SQLite enables foreign keys and WAL on connection. Run Alembic at startup. The baseline revision adds only migration metadata. A pending upgrade of an existing database takes a SQLite snapshot before the migration. Stage 08.8 publishes verified pre-migration snapshots through the same ZIP backup service used by Settings.

### Training Library — Implemented

The Training Library module runs in the existing FastAPI process and uses the same protected, same-origin API. Startup migrates SQLite before it initializes the local catalogue in one transaction. Resource records and personal access preferences use separate tables. Stable UUIDs identify active and archived resources. The browser handles navigation to external links on request. Browsing and editing the catalogue are local operations. See [Training Library](TRAINING_LIBRARY.md) for the API, validation, and catalogue.

### Training Planner — Implemented

The planner is an application service inside the existing local FastAPI process. It validates calendar structure, the latest profile availability, and Library references before appending an immutable plan revision in one SQLite transaction. REST handlers call the service without owning scheduling rules. The import service maps v1 documents into this aggregate and reuses planner validation and transactional persistence. See [Training Planner](TRAINING_PLANNER.md#stage-0842-manual-planner--implemented) and [Data Model](DATA_MODEL.md#stage-0842-training-planner-schema).

### Verified Foundation Versions

| Group | Pins |
| --- | --- |
| Runtime and package manager | Python 3.12.3, Node.js 24.20.0, npm 11.19.0 on Ubuntu 24.04. Install scripts accept Python 3.12, Node.js 24 and npm 11. |
| Backend and Python tooling | fastapi 0.165.0, uvicorn 0.55.0, SQLAlchemy 2.1.9, alembic 1.20.1, filelock 4.3.2, platformdirs 4.14.9, pytest 9.2.0, httpx 0.29.0, ruff 0.17.6, mypy 2.4.1 |
| Frontend and JavaScript tooling | react 19.3.1, react-dom 19.3.1, @eslint/js 10.0.1, @playwright/test 1.65.2, @tailwindcss/vite 4.3.5, @testing-library/dom 10.4.2, @testing-library/react 16.3.3, @types/node 24.19.4, @types/react 19.3.3, @types/react-dom 19.3.0, @vitejs/plugin-react 6.3.1, eslint 10.16.0, eslint-plugin-react-hooks 7.1.1, jsdom 31.0.1, prettier 3.10.1, tailwindcss 4.3.5, typescript 6.0.3, typescript-eslint 8.74.0, vite 8.4.1, vitest 5.1.2 |

See [Python lockfile](../requirements.lock) for transitive pins and wheel hashes and the [npm lockfile](../frontend/package-lock.json) for the frontend dependency graph and integrity values. The dependency ranges were checked against official project documentation and registry metadata, then verified with installation, relevant tests and a production build on Ubuntu.

References: [Vite requirements](https://vite.dev/guide/), [Node.js releases](https://nodejs.org/en/about/previous-releases), [Tailwind Vite setup](https://tailwindcss.com/docs/installation/using-vite), [Vitest requirements](https://vitest.dev/guide/), [FastAPI](https://fastapi.tiangolo.com/), [SQLAlchemy SQLite](https://docs.sqlalchemy.org/en/21/dialects/sqlite.html), [Alembic migrations](https://alembic.sqlalchemy.org/en/latest/cookbook.html), [Playwright CI](https://playwright.dev/docs/ci).


### Calendar and History — Stage 08.6

The local Calendar API reads published mission references and immutable plan revisions. Planner updates maintain the date ledger and record moves in the same SQLite transaction. Calendar corrections use append-only snapshots with a revision check and leave raw timer entries intact. The browser uses the existing local planner request client. See [Training Planner](TRAINING_PLANNER.md#stage-086-calendar-and-history--implemented) and [Data Model](DATA_MODEL.md#stage-086-calendar-and-history-schema).

### Analysis Data Foundation (09.3.2)

The analysis module owns typed run and evidence records and a SQLAlchemy repository, independent of engine processes and scheduling. Inputs and evidence are separate from current selected engine state. SQLite foreign keys enforce ownership and before/after position indexes. The repository replays standard chess history, computes canonical identity, validates lines and atomic evidence batches, and returns a consistent snapshot per read. Calls from the running app hold the restore gate until the SQLite worker exits, including cancellation. The app registers the repository internally without an API or worker. See the [schema and repository contract](DATA_MODEL.md#stage-0932-analysis-data-foundation--implemented).
