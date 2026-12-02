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

The interface is desktop-first, defaults to dark with gold accents, and starts in English with future localization support. Hide unavailable modules and metrics. Settings changes must preserve training history. The subsequent completion of stage 03 and next-stage status are recorded in D-020.

Rationale: prioritize Zero Decision Fatigue while separating consistency rewards from actual skill development. UX approval does not approve MVP scope, release assignments, analytical definitions, or technology choices.

Source: the user's approved stage 02 UX/UI decisions and instruction to identify stage 03 as next.

### D-019 — Application Access Boundary

**Status: Approved**

Use a local-first, single-user application with localhost-only access, local data storage, no registration or authentication, and no mandatory cloud services. Each user supplies their own configuration; no specific profile or schedule is prescribed.

Consequences: future architecture must respect this access boundary. Technical enforcement, supported operating systems, and stack remain TBD.

Source: the user's approved stage 02 application-access decisions.

### D-020 — Completed Training Planner Design

**Status: Approved**

Stage **03 — Training Planner Design** is completed. Adopt the functional concepts in [Training Planner Design](TRAINING_PLANNER.md): the optional Campaign → Training Phase → Weekly Plan → Daily Mission → Exercise hierarchy, personalization inputs, reusable templates separated from executions, resource availability constraints, mission-generation rules, and session management.

Initially use structured training-plan import from ChatGPT and manual configuration. Do not automatically expand training budgets or accumulate missed sessions. Preserve history, original plans, and actual execution. Session timers are per exercise, exclude pauses, and allow overtime without automatic termination. Completion requires confirmation or defined criteria; support interruption recovery, recorded skips, and in-session modification.

Session statuses are Planned, In progress, Completed, Partial, Missed, and Rescheduled. They are distinct from calendar activity states. D-024 now records approved streak event effects and XP rules; detailed mapping, completion-percentage calculation, daily aggregation, and rescheduling edge cases remain TBD.

The subsequent completion of stage 04 and next-stage status are recorded in D-024. Manual/Guided/Adaptive planning modes and release assignments remain Proposed; algorithms, schemas, the exact resource catalogue, and progress-tracking mechanisms remain TBD. This approval preserves the approved UX/UI and does not approve MVP scope or technology.

Source: the user's approved stage 03 Training Planner decisions.

### D-021 — Planner and Local Engine Responsibilities

**Status: Approved**

Separate Training Planner responsibilities (program management, scheduling, session execution) from Training Engine responsibilities (program generation and personalization). The engine must operate locally without mandatory AI APIs. Campaigns are optional; support general improvement without one. These functional boundaries do not select services or technologies.

Source: the user's approved stage 03 training architecture.

### D-024 — Completed Gamification Design

**Status: Approved**

Stage **04 — Gamification Design** is completed. Adopt the streak event effects, consistency metrics, proportional daily XP, weekly/achievement/challenge reward values, lifetime level and achievement concepts, optional challenges, and excluded mechanics in [Gamification Design](GAMIFICATION.md).

Completed sessions add one training day; partial completion of at least 50% preserves a streak without incrementing, while partial completion below 50% and missed training break it. Scheduled rest/vacation preserves streaks; completed extra training on rest days adds one day; same-week rescheduling preserves a streak upon completion. No purchasable or unlockable freezes. Streak loss does not reset XP, levels, or achievements.

XP is independent of rating and demonstrated competence and persists across campaigns. Historical corrections require XP recalculation; prevent duplicate rewards for the same event. No extra XP for artificially extended sessions; ordinary competitive games and rest earn 0 XP. Challenges are optional, limited to three active at once, and must not require additional training time or penalize failure. Mastery achievements require verified competence.

Exact progression formulas/rank names, final achievement catalogue/thresholds/rewards, challenge definitions and reward overlap, completion-percentage calculation, daily aggregation, rescheduling edge cases, correction/deduplication details, and competency verification remain TBD. Example achievements are Proposed. No MVP scope, release assignment, or technology is approved by this decision.

The next stage is **05 — Game Analyzer Design**.

Source: the user's approved stage 04 Gamification decisions.

## Pending Decisions

| ID | Topic | Status | Current position |
| --- | --- | --- | --- |
| D-004 | MVP scope | TBD | The module list is a target concept. The working 0.1–1.0 release plan is Proposed; MVP boundaries and their relationship to 0.1 require approval. |
| D-005 | Technology stack | Proposed | React, TypeScript, Python, FastAPI, SQLite, python-chess, Stockfish, and the public Chess.com API are candidates. |
| D-006 | Detailed training algorithms and schemas | TBD | D-020 approves initial import/manual execution, mission constraints, per-exercise timing excluding pauses, overtime, confirmation/criteria-based completion, recovery, skips, and plan preservation. Detailed selection/review algorithms, exercise-specific criteria/metrics, technical schemas, and state transitions remain open. |
| D-007 | Remaining calendar and gamification details | TBD | D-024 approves streak event effects, consistency metric names and monthly measure, XP values, lifetime progression concepts, challenge reward values, and exclusions. Completion-percentage calculation, daily aggregation, state mapping, rescheduling edge cases, exact progression/rank names, final catalogue/thresholds/rewards, challenge definitions/overlap, and correction/deduplication details remain open. |
| D-008 | Competence and progress assessment | TBD | Three separate progress areas, rating history, comparisons, filters, report export, automatic updates, and hiding unavailable metrics are Approved. Verification methods, metric/baseline definitions, and analytical interpretation remain open. |
| D-009 | Detailed campaign planning | TBD | Optional editable setup with goal, target date, and preferred time control is Approved. Milestone behavior, training plans, and success criteria remain open; specific goals and dates are user-provided. |
| D-010 | Offline boundary | TBD | Which basic functions must work offline and how external resources behave are unspecified. |
| D-011 | Data interchange and recovery | TBD | Import/export formats, ChatGPT plan format, validation, and backup/restore mechanism are unspecified. |
| D-012 | Game analysis | TBD | Import scope, engine integration, analysis settings, and puzzle extraction behavior are unspecified. |
| D-013 | Local application operation | TBD | Supported operating systems, startup, packaging, process lifecycle, and data model are unspecified. |
| D-015 | Detailed setup validation and personalization | TBD | D-018 approves onboarding; D-020 approves personalization inputs and the initial import/manual approach. Detailed validation, missing-input handling, and personalization algorithms remain open; diagnostics stay outside onboarding. |
| D-017 | Remaining design stages and release sequence | Proposed | Stages 02–04 are completed and Approved; stage 05 is the agreed next stage. Remaining future stage scopes and working releases 0.1–1.0 remain Proposed, with analysis before expanded gamification. Final delivery scopes, dates, and acceptance criteria remain TBD. |
| D-022 | Planning modes and advanced adaptation | Proposed | Manual, Guided, and Adaptive modes are a proposed planning model; the initial structured import/manual approach is Approved. Detailed personalization, priority weights, review algorithms, adaptation rules, and release assignments remain TBD. |
| D-023 | Resource catalogue and progress mechanisms | TBD | Resource types/properties, built-in/user-defined resources, free baseline resources, book/course progress tracking, and excluding unavailable resources are Approved. Exact catalogue and tracking mechanisms remain open. |

The source for D-017 is the user's supplied CHESSFORGE_ROADMAP.md. Its user-specific profile, fixed schedule, and tournament target are superseded by D-014. The responsibility split is Proposed; no implementation work is authorized by the roadmap.

## Recording Future Decisions

When a significant architecture decision is approved, record its status, the agreed choice, rationale, and relevant consequences here. Consult the user before making significant product decisions and update the affected documents to remain consistent.
