# ChessForge

ChessForge is a local chess training application for planning practice, running timed exercises and tracking progress. **v0.1.0 Training Foundation** is the first source release, validated on Ubuntu 24.04.

Start with [installation](#install-and-launch-on-ubuntu) or [update an existing installation](#update-an-existing-installation). The [changelog](CHANGELOG.md), [roadmap](docs/ROADMAP.md) and [UI/UX acceptance record](docs/UI_UX_AUDIT.md#d5--final-uiux-acceptance--approved) cover the delivered MVP.

## Personal Setup — Approved

ChessForge is intended for anyone who wants to organize their personal chess training locally. Each user supplies their own information during initial setup.

The application must not assume a specific account, rating, tournament history, time control, training schedule, or campaign. The approved four-step onboarding covers a player profile, configurable training schedule, optional campaign, and configuration summary; all configuration stays editable. See [UX/UI Design](docs/UX_UI.md#onboarding--approved). Local setup field rules are documented in CONFIGURATION.md. Training personalization remains **TBD**. The approved initial planning approach is structured training-plan import from ChatGPT and manual configuration; campaigns are optional, including support for general improvement without one. Platform targets are Linux, Windows, and macOS; Ubuntu is the initial development and validation environment. Official support requires testing on each platform.

Access is single-user and localhost-only, without registration or authentication. Training data is stored locally. The approved interface is desktop-first, defaults to a dark theme with gold accents, and starts in English with future localization support.

## Documentation

| Document | Purpose |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Standing collaboration, programming, quality, and product rules |
| [Vision](docs/VISION.md) | Product purpose, personal setup, and intended daily experience |
| [UX/UI Design](docs/UX_UI.md) | Approved visual design, navigation, onboarding, training flow, history, progress, and settings |
| [Training Plan Import](docs/TRAINING_PLAN_IMPORT.md) | Context export, versioned plan format, validation, preview and approval |
| [Training Planner Design](docs/TRAINING_PLANNER.md) | Approved training hierarchy, exercise/resource systems, mission generation, and session management; Proposed planning modes and TBD algorithms |
| [Training Library](docs/TRAINING_LIBRARY.md) | Local catalogue, resource management, verified sources, and API |
| [Gamification Design](docs/GAMIFICATION.md) | Approved streak/XP rules, consistency metrics, levels, achievements, challenges, and exclusions; Proposed examples and TBD formulas |
| [Game Analyzer Design](docs/GAME_ANALYZER.md) | Approved import, local Stockfish/UCI analysis, diagnostics, exercise extraction, and reports; Proposed depths/priority scale and TBD metrics |
| [Game Intelligence v0.2.0](docs/GAME_INTELLIGENCE.md) | Approved release boundaries and stages, proposed acceptance criteria, and decisions awaiting approval |
| [Skill Tree Design](docs/SKILL_TREE.md) | Approved competency levels, evidence-based assessment, reviews, integration, and Skills views; Proposed defaults/examples and TBD algorithms |
| [Requirements](docs/REQUIREMENTS.md) | Approved constraints, proposed modules, and unresolved requirements |
| [Architecture](docs/ARCHITECTURE.md) | Approved stack, modular monolith, integrations, offline boundary, lifecycle, backups, and remaining details |
| [Local configuration](docs/CONFIGURATION.md) | Onboarding, Settings, validation and local API |
| [Data Model](docs/DATA_MODEL.md) | Approved conceptual entities and integrity rules; detailed schemas remain incremental |
| [MVP 0.1](docs/MVP.md) | Approved Training Foundation scope, exclusions, and acceptance criteria |
| [Testing](docs/TESTING.md) | Approved test strategy, quality gates, and Definition of Done |
| [Release verification](docs/PRE_RELEASE_STABILIZATION.md#v010-release-verification--stage-089) | Ubuntu installation, update, recovery, version and quality checks |
| [Backup & Recovery](docs/BACKUP_RECOVERY.md) | Verified ZIP archives, scheduled retention, restoration and JSON export |
| [Changelog](CHANGELOG.md) | Released features, validation and known limitations |
| [Roadmap](docs/ROADMAP.md) | Completed design stages, next implementation stage, and release direction |
| [Decisions](docs/DECISIONS.md) | Approved direction and pending product and architecture decisions |

## Status Conventions

- **Approved**: explicitly established by the user's brief or subsequently approved by the user.
- **Proposed**: a candidate feature, technology, or approach awaiting approval.
- **TBD**: an unresolved question or unspecified detail.

Only the scope in MVP.md is Approved for 0.1. Long-term module approval does not expand that release or authorize implementation.

## Approved Technical Direction

React/TypeScript with Vite and Tailwind CSS; Python/FastAPI modular monolith; embedded SQLite with SQLAlchemy and Alembic. Stockfish/UCI is later-release functionality, excluded from 0.1. See Architecture for the complete stack and quality tooling. Exact dependency versions/compatibility must be verified before implementation, then pinned for reproducible installs.

MVP 0.1 covers daily training, editable/imported JSON plans, timers and interruption recovery, calendars/history/streaks, a basic library, offline persistence, and basic backup/restore. Automated game analysis and diagnostic reports, XP, Skill Tree, Puzzle Bank, and automated reviews are excluded. [MVP.md](docs/MVP.md) contains the authoritative full scope.

## Install and Launch on Ubuntu

Install Git, Python 3.12 with `venv` support, Node.js 24 and npm 11. The source release was validated on Ubuntu 24.04 with Python 3.12.3, Node.js 24.20.0 and npm 11.19.0. Install Ubuntu's `python3-venv` package if Python cannot create a virtual environment. Installation needs access to the Python and npm package registries.

```bash
git clone --branch v0.1.0 https://github.com/bperekitko/chess-forge.git
cd chess-forge
bash scripts/install.sh
bash scripts/launch.sh
```

Open [ChessForge](http://127.0.0.1:8765) or [ChessForge on localhost](http://localhost:8765). Complete the four-step setup on first launch. Use **Ctrl+C** in the launch terminal to stop the server. Core workflows work offline after installation.

The database and logs default to `${XDG_DATA_HOME:-$HOME/.local/share}/ChessForge` on Ubuntu. The data directory stays outside the checkout. To launch with a custom absolute data directory and port, run:

```bash
bash scripts/launch.sh --data-dir /absolute/path/outside/the/checkout --port 8766
```

Open `http://127.0.0.1:8766` for that instance. Each data directory allows one running process. Use the same data directory when you update and restart.

## Update an Existing Installation

Stop ChessForge with **Ctrl+C** and keep the configured backup folder accessible. Use a clean checkout for the release or preserve your local edits before changing versions. From the existing checkout:

```bash
git fetch --tags origin
git switch --detach v0.1.0
bash scripts/install.sh
bash scripts/launch.sh
```

For a custom data directory, pass `--data-dir /absolute/path/outside/the/checkout` to **both** scripts. The installer creates a verified Pre-Update ZIP when the selected directory contains an existing database, including when `.venv` must be recreated. Startup applies any pending migration using the existing backup safeguards. Keep the existing data directory in place and verify your profile and history after launch.

## Protect and Recover Your Data

Open **Settings → Backup & Recovery** to create and verify a local ZIP, select the backup folder, and configure automatic backups and retention. To restore, finish any unfinished training session and preview an existing ZIP or select an external one. Confirmation replaces the current data after ChessForge creates and verifies a Pre-Restore ZIP. **Export All Data** produces a separate JSON interchange file. Use a verified ZIP for recovery. See [Backup & Recovery](docs/BACKUP_RECOVERY.md).

## Known Limitations

- Source installation and lifecycle validation cover Ubuntu 24.04. Windows and macOS are unverified. The release uses shell scripts for installation and updates.
- Core use is offline after dependencies have been installed. External training links require connectivity. The app binds to loopback for one local user.
- Automatic backups run while ChessForge is open. Forced shutdown can lose elapsed session time since the latest checkpoint. See the [verification record](docs/PRE_RELEASE_STABILIZATION.md#v010-release-verification--stage-089).
- The additional comprehensive automated D5 audit was waived after manual acceptance. Stage-specific findings and the remaining accessibility verification limits are in the [UI/UX audit](docs/UI_UX_AUDIT.md#d5--final-uiux-acceptance--approved).
- The [MVP specification](docs/MVP.md#explicit-exclusions) records excluded functionality, including engine analysis, game synchronization and expanded gamification.

## Licensing and Distribution

The v0.1.0 release publishes a tagged source snapshot under the repository's existing terms. The repository has no project-wide license file. Dependencies are obtained separately from the package registries. The source and local Vite build carry the upstream [Inter notice](frontend/public/assets/licenses/inter.txt) and [Lucide notice](frontend/public/assets/licenses/lucide.txt). Stockfish and python-chess are outside this release.

The v0.2.0 PGN development source uses `chess==2.0.0` for approved private, personal use. It is GPL-3.0-or-later. The development source push is separate from release authorization. Public distribution of the new version requires a licensing review and separate authorization. [Dependency and distribution record](docs/GAME_INTELLIGENCE.md#dependency-and-distribution)
