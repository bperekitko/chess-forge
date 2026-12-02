# ChessForge

ChessForge is a personal, local chess training system intended to combine training planning, gamification, game analysis, and skill development tracking.

**Current stage: product design and documentation only.** Design stages **02–06** are completed and Approved; **07 — Technical Architecture** is next. No application implementation has started. The MVP scope and technology stack remain unapproved.

The product should remove the daily burden of deciding what and how to train, support consistency, and provide objective progress tracking. It should support actual chess training while keeping application management to a minimum.

The five approved principles are **Zero Decision Fatigue**, **Consistency Over Intensity**, **Evidence-Based Training**, **Mastery Over XP**, and **Own Your Data**; see [Vision](docs/VISION.md#overarching-product-principles--approved). The [Roadmap](docs/ROADMAP.md) contains detailed design stages and a **Proposed** release plan for 0.1–1.0; it does not approve the MVP or authorize implementation.

## Personal Setup — Approved

ChessForge is intended for anyone who wants to organize their personal chess training locally. Each user supplies their own information during initial setup.

The application must not assume a specific account, rating, tournament history, time control, training schedule, or campaign. The approved four-step onboarding covers a player profile, configurable training schedule, optional campaign, and configuration summary; all configuration stays editable. See [UX/UI Design](docs/UX_UI.md#onboarding--approved). Detailed validation and personalization algorithms remain **TBD**. The approved initial planning approach is structured training-plan import from ChatGPT and manual configuration; campaigns are optional, including support for general improvement without one. Supported operating systems are also **TBD**.

Access is single-user and localhost-only, without registration or authentication. Training data is stored locally. The approved interface is desktop-first, defaults to a dark theme with gold accents, and starts in English with future localization support.

## Documentation

| Document | Purpose |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Standing collaboration, programming, quality, and product rules |
| [Vision](docs/VISION.md) | Product purpose, personal setup, and intended daily experience |
| [UX/UI Design](docs/UX_UI.md) | Approved visual design, navigation, onboarding, training flow, history, progress, and settings |
| [Training Planner Design](docs/TRAINING_PLANNER.md) | Approved training hierarchy, exercise/resource systems, mission generation, and session management; Proposed planning modes and TBD algorithms |
| [Gamification Design](docs/GAMIFICATION.md) | Approved streak/XP rules, consistency metrics, levels, achievements, challenges, and exclusions; Proposed examples and TBD formulas |
| [Game Analyzer Design](docs/GAME_ANALYZER.md) | Approved import, local Stockfish/UCI analysis, diagnostics, exercise extraction, and reports; Proposed depths/priority scale and TBD metrics |
| [Skill Tree Design](docs/SKILL_TREE.md) | Approved competency levels, evidence-based assessment, reviews, integration, and Skills views; Proposed defaults/examples and TBD algorithms |
| [Requirements](docs/REQUIREMENTS.md) | Approved constraints, proposed modules, and unresolved requirements |
| [Architecture](docs/ARCHITECTURE.md) | Technical direction, candidate technologies, and open architecture questions |
| [Roadmap](docs/ROADMAP.md) | Current scope and proposed progression toward implementation |
| [Decisions](docs/DECISIONS.md) | Approved direction and pending product and architecture decisions |

## Status Conventions

- **Approved**: explicitly established by the user's brief or subsequently approved by the user.
- **Proposed**: a candidate feature, technology, or approach awaiting approval.
- **TBD**: an unresolved question or unspecified detail.

Approval of a long-term direction does not make every module part of the MVP or authorize implementation.

## Running the Project

There is no runnable application, dependency installation procedure, or framework setup at this stage.
