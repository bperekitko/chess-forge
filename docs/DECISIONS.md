# Decision Register

**Approved** records explicit user direction. **Proposed** records a candidate awaiting approval. **TBD** records an unresolved decision. Proposed and TBD entries must not be treated as implementation authorization.

## Approved Direction

### D-001 — Current Scope

**Status: Approved**

Work is limited to product design, documentation, and collaboration rules. Do not implement application code, install dependencies, or initialize frameworks. The technology stack is not finalized.

Source: the user's project initialization brief.

### D-002 — Local Product Direction

**Status: Approved**

ChessForge is a local browser-based application for personal chess training. Supported operating systems are TBD. Basic functions should work offline. Cloud services and paid APIs must not be mandatory. Data import/export, backups, and structured ChatGPT training-plan imports are part of the intended direction; details and delivery stages are TBD.

Source: the user's project initialization brief.

### D-003 — Training and Progress Principles

**Status: Approved**

Training availability is supplied by each user rather than fixed by the product. Training time remains separate from playing games. Planned rest must not be penalized, and weekend use must not be mandatory. Consistency XP and actual competence must remain separate. Chess analysis must distinguish engine results, heuristics, and hypotheses.

Campaign goals and plans depend on each user. There is no prescribed first campaign.

Source: the user's project initialization brief, revised by the subsequent instruction to remove user-specific assumptions.

### D-014 — User-Supplied Initial Setup

**Status: Approved**

Design ChessForge so anyone can use it by supplying their own information during initial setup. Remove specific user details from product documentation and do not hardcode accounts, ratings, tournament history, time controls, training schedules, or campaigns.

Rationale: the product should adapt to each user's context. Setup fields and optionality are now Approved in D-018 and UX_UI.md; detailed validation and their effect on training remain TBD.

Source: the user's instruction to generalize the product and collect each user's information at the beginning.

### D-016 — Five Overarching Product Principles

**Status: Approved**

Adopt **Zero Decision Fatigue**, **Consistency Over Intensity**, **Evidence-Based Training**, **Mastery Over XP**, and **Own Your Data** as defined in [Vision](VISION.md#overarching-product-principles--approved).

Rationale: prioritize real chess improvement, sustainable practice, reliable evidence, and user control of data while minimizing daily management. Training duration and schedule remain user-specific. Weekends and planned rest days must not break streaks; detailed calendar behavior is TBD. Principles do not approve feature delivery dates, mastery metrics, or technology choices.

Source: the user's request to incorporate CHESSFORGE_PRINCIPLES.md while retaining a generalized application and explicit decision statuses.

### D-018 — Completed UX/UI Design

**Status: Approved**

Stage 02 is completed. Adopt the visual design, sidebar navigation, dashboard, sequential training-session flow, editable four-step onboarding, calendar/history, separated progress areas, and automatically saved settings documented in [UX/UI Design](UX_UI.md).

The interface is desktop-first, defaults to dark with gold accents, and starts in English with future localization support. Hide unavailable modules and metrics. Settings changes must preserve training history. Stage **03 — Training Planner Design** is next; detailed planner rules remain TBD.

Rationale: prioritize Zero Decision Fatigue while separating consistency rewards from actual skill development. UX approval does not approve MVP scope, release assignments, analytical definitions, or technology choices.

Source: the user's approved stage 02 UX/UI decisions and instruction to identify stage 03 as next.

### D-019 — Application Access Boundary

**Status: Approved**

Use a local-first, single-user application with localhost-only access, local data storage, no registration or authentication, and no mandatory cloud services. Each user supplies their own configuration; no specific profile or schedule is prescribed.

Consequences: future architecture must respect this access boundary. Technical enforcement, supported operating systems, and stack remain TBD.

Source: the user's approved stage 02 application-access decisions.

## Pending Decisions

| ID | Topic | Status | Current position |
| --- | --- | --- | --- |
| D-004 | MVP scope | TBD | The module list is a target concept. The working 0.1–1.0 release plan is Proposed; MVP boundaries and their relationship to 0.1 require approval. |
| D-005 | Technology stack | Proposed | React, TypeScript, Python, FastAPI, SQLite, python-chess, Stockfish, and the public Chess.com API are candidates. |
| D-006 | Detailed training logic | TBD | UX flow, timer controls, automatic recording, and optional feedback are Approved in D-018. Exercise selection, completion criteria, timer accounting, and detailed result definitions remain open. |
| D-007 | Detailed calendar and gamification rules | TBD | Views, activity-state names, history corrections, and preservation of streaks across planned rest are Approved. Detailed state classification, streak calculations, consistency metrics, XP, and levels require agreement. |
| D-008 | Competence and progress assessment | TBD | Three separate progress areas, rating history, comparisons, filters, report export, automatic updates, and hiding unavailable metrics are Approved. Verification methods, metric/baseline definitions, and analytical interpretation remain open. |
| D-009 | Detailed campaign planning | TBD | Optional editable setup with goal, target date, and preferred time control is Approved. Milestone behavior, training plans, and success criteria remain open; specific goals and dates are user-provided. |
| D-010 | Offline boundary | TBD | Which basic functions must work offline and how external resources behave are unspecified. |
| D-011 | Data interchange and recovery | TBD | Import/export formats, ChatGPT plan format, validation, and backup/restore mechanism are unspecified. |
| D-012 | Game analysis | TBD | Import scope, engine integration, analysis settings, and puzzle extraction behavior are unspecified. |
| D-013 | Local application operation | TBD | Supported operating systems, startup, packaging, process lifecycle, and data model are unspecified. |
| D-015 | Detailed setup validation and personalization | TBD | Four steps, fields and optionality, under-two-minute target, editability, and exclusion of diagnostics are Approved in D-018. Detailed validation and the effect on training remain open. |
| D-017 | Remaining design stages and release sequence | Proposed | Stage 02 is completed and Approved; stage 03 is the agreed next stage. Remaining future stage scopes and working releases 0.1–1.0 remain Proposed, with analysis before expanded gamification. Final delivery scopes, dates, and acceptance criteria remain TBD. |

The source for D-017 is the user's supplied CHESSFORGE_ROADMAP.md. Its user-specific profile, fixed schedule, and tournament target are superseded by D-014. The responsibility split is Proposed; no implementation work is authorized by the roadmap.

## Recording Future Decisions

When a significant architecture decision is approved, record its status, the agreed choice, rationale, and relevant consequences here. Consult the user before making significant product decisions and update the affected documents to remain consistent.
