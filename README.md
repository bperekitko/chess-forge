# ChessForge

ChessForge is a personal, local chess training system intended to combine training planning, gamification, game analysis, and skill development tracking.

**Stage 08.8 — Backup & Recovery is accepted. Pre-release technical stabilization is in progress; MVP 0.1 and stage 08.9 remain open.** Stage 08.7 Dashboard & Streak, including Bonus Mission, passed code review, CI and all 12 manual checks and was accepted. Stage 08.6 Calendar & History passed code review, CI and all nine manual checks and was accepted. Stage 08.5 passed code review, CI and all 10 manual checks and was accepted. Stage 08.4.3 Training Plan Import passed code review and was accepted after the first individualized program was imported. The user accepted 08.4.2 after 11 manual tests. The user accepted 08.4.1 Training Library following code review and nine manual checks. Stage 08.2 passed code review and still awaits visual acceptance. See the [roadmap](docs/ROADMAP.md) for subsequent stages.

The product should remove the daily burden of deciding what and how to train, support consistency, and provide objective progress tracking. It should support actual chess training while keeping application management to a minimum.

The five approved principles are **Zero Decision Fatigue**, **Consistency Over Intensity**, **Evidence-Based Training**, **Mastery Over XP**, and **Own Your Data**; see [Vision](docs/VISION.md#overarching-product-principles--approved). The [Roadmap](docs/ROADMAP.md) records completed design stages, Approved MVP 0.1, and future release direction whose detailed boundaries remain Proposed/TBD. Approval of documentation does not authorize implementation.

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
| [Skill Tree Design](docs/SKILL_TREE.md) | Approved competency levels, evidence-based assessment, reviews, integration, and Skills views; Proposed defaults/examples and TBD algorithms |
| [Requirements](docs/REQUIREMENTS.md) | Approved constraints, proposed modules, and unresolved requirements |
| [Architecture](docs/ARCHITECTURE.md) | Approved stack, modular monolith, integrations, offline boundary, lifecycle, backups, and remaining details |
| [Local configuration](docs/CONFIGURATION.md) | Onboarding, Settings, validation and local API |
| [Data Model](docs/DATA_MODEL.md) | Approved conceptual entities and integrity rules; detailed schemas remain incremental |
| [MVP 0.1](docs/MVP.md) | Approved Training Foundation scope, exclusions, and acceptance criteria |
| [Testing](docs/TESTING.md) | Approved test strategy, quality gates, and Definition of Done |
| [Pre-release technical stabilization](docs/PRE_RELEASE_STABILIZATION.md) | Ubuntu audit findings, fixes, validation scope and remaining readiness risks |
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

Use Python 3.12 with `venv` support, Node.js 24 and npm 11. The foundation was verified on Ubuntu 24.04 with Python 3.12.3, Node.js 24.20.0 and npm 11.19.0. On Ubuntu, install the `python3-venv` system package if Python cannot create a virtual environment.

From the repository root, run:

```bash
bash scripts/install.sh
bash scripts/launch.sh
```

Open [ChessForge](http://127.0.0.1:8765) or [ChessForge on localhost](http://localhost:8765) in a browser. Use **Ctrl+C** in the launch terminal to stop the server. Installation needs access to the package registries. Once installed, the launch script starts the built app offline. On first launch, complete setup. On later launches, use Settings to edit saved values. Changes save automatically when valid. Open **Library** to find free chess resources, add or edit your own, set access and availability, or archive an entry. Library management works offline. In **Training**, create a program, add missions from the weekly view, apply each mission, then save the program. Activate it from the program list to show the scheduled mission in **Overview**. **Export Training Context** downloads saved context, and **Import Training Plan** validates and previews a JSON program before saving it as inactive. Opening a provider website requires an internet connection. If you already installed ChessForge 0.1, rebuild after pulling with `npm --prefix frontend run build` and restart the launcher. Startup applies the new SQLite migration with a pre-migration snapshot.

The database and logs default to `${XDG_DATA_HOME:-$HOME/.local/share}/ChessForge` on Ubuntu. To use a separate data directory or an alternate loopback port, run:

```bash
bash scripts/launch.sh --data-dir /absolute/path/outside/the/checkout --port 8766
```

Open the matching port at `127.0.0.1`. Each data directory allows one running instance. See [Testing](docs/TESTING.md#foundation-checks) for the local quality commands.
