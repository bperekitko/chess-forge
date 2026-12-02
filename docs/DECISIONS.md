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

Rationale: the product should adapt to each user's context. Exact setup fields, required versus optional information, and their effect on training remain TBD.

Source: the user's instruction to generalize the product and collect each user's information at the beginning.

### D-016 — Five Overarching Product Principles

**Status: Approved**

Adopt **Zero Decision Fatigue**, **Consistency Over Intensity**, **Evidence-Based Training**, **Mastery Over XP**, and **Own Your Data** as defined in [Vision](VISION.md#overarching-product-principles--approved).

Rationale: prioritize real chess improvement, sustainable practice, reliable evidence, and user control of data while minimizing daily management. Training duration and schedule remain user-specific. Weekends and planned rest days must not break streaks; detailed calendar behavior is TBD. Principles do not approve feature delivery dates, mastery metrics, or technology choices.

Source: the user's request to incorporate CHESSFORGE_PRINCIPLES.md while retaining a generalized application and explicit decision statuses.

## Pending Decisions

| ID | Topic | Status | Current position |
| --- | --- | --- | --- |
| D-004 | MVP scope | TBD | The module list is a target concept. The working 0.1–1.0 release plan is Proposed; MVP boundaries and their relationship to 0.1 require approval. |
| D-005 | Technology stack | Proposed | React, TypeScript, Python, FastAPI, SQLite, python-chess, Stockfish, and the public Chess.com API are candidates. |
| D-006 | Daily training workflow | TBD | Session content, selection, completion criteria, and result fields are unspecified. |
| D-007 | Calendar and gamification rules | TBD | Rest handling, missed sessions, streaks, XP, and levels require agreement. |
| D-008 | Competence and progress assessment | TBD | Verification methods, metrics, and interpretation require agreement. |
| D-009 | Campaign definition | TBD | Target event, dates, milestones, and success criteria are unspecified. |
| D-010 | Offline boundary | TBD | Which basic functions must work offline and how external resources behave are unspecified. |
| D-011 | Data interchange and recovery | TBD | Import/export formats, ChatGPT plan format, validation, and backup/restore mechanism are unspecified. |
| D-012 | Game analysis | TBD | Import scope, engine integration, analysis settings, and puzzle extraction behavior are unspecified. |
| D-013 | Local application operation | TBD | Supported operating systems, startup, packaging, process lifecycle, and data model are unspecified. |
| D-015 | Initial setup details | TBD | Exact fields, required versus optional information, validation, and their effect on training are unspecified. |
| D-017 | Design stages and release sequence | Proposed | Adopt the supplied stages 00–09 and working releases 0.1–1.0 as documented in the roadmap, with game analysis before expanded gamification. Final scopes, dates, and acceptance criteria remain TBD. |

The source for D-017 is the user's supplied CHESSFORGE_ROADMAP.md. Its user-specific profile, fixed schedule, and tournament target are superseded by D-014. The responsibility split is Proposed; no implementation work is authorized by the roadmap.

## Recording Future Decisions

When a significant architecture decision is approved, record its status, the agreed choice, rationale, and relevant consequences here. Consult the user before making significant product decisions and update the affected documents to remain consistent.
