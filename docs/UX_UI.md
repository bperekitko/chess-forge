# UX/UI Design

## Status and Scope — Approved

Stage **02 — UX/UI Design** is completed. This document records the user-approved design decisions. Stage **03 — Training Planner Design** is also completed; see [Training Planner Design](TRAINING_PLANNER.md). Stage **04 — Gamification Design** is completed in [Gamification Design](GAMIFICATION.md). Stage **05 — Game Analyzer Design** is completed; see [Game Analyzer Design](GAME_ANALYZER.md). Stage **06 — Skill Tree Design** is completed; see [Skill Tree Design](SKILL_TREE.md). See the [roadmap](ROADMAP.md) for implementation status and [MVP 0.1](MVP.md) for release scope.

This UX specification does not authorize implementation. Stage 07 approves the stack and MVP 0.1 in ARCHITECTURE.md and MVP.md. Module availability follows those boundaries; future detailed release scopes remain **Proposed**. Streak event effects, XP values, consistency metric names, and lifetime progression concepts are now Approved in GAMIFICATION.md; detailed aggregation, progression formulas, competency metrics, and analytical definitions remain **TBD**.

## Visual Design — Approved

See the [ChessForge Design System](DESIGN_SYSTEM.md) for the approved Dark Forge tokens and component standards.

- Desktop-first interface.
- Default dark theme with a gold accent color.
- Minimalist, professional presentation with subtle RPG elements.
- English as the initial interface language, with future localization support.
- Persistent sidebar navigation on desktop and a compact labeled navigation row on narrow screens.
- Hide modules unavailable in the current release.

## Navigation — Approved

The navigation structure is:

1. Overview
2. Training
3. Analysis
4. Skills
5. Library
6. Settings

Only modules available in the approved release scope are shown.

## Application Shell — Implemented

The shell uses ChessForge branding, a current-page indicator and the local connection status. The workspace shares a content width, page header and empty-state card. The shell provides Overview (`/`), Training (`/training`), Calendar (`/calendar`), Library (`/library`) and Settings (`/settings`). Stage 08.3 enables profile configuration in Settings. Stage 08.4.1 enables the Library workspace. Stage 08.4.2 enables the Training workspace and adds a read-only mission summary to Overview. The approved Analysis and Skills entries are reserved for later releases.

CSS custom properties in `frontend/src/index.css` define dark surfaces, secondary text, restrained gold accents, semantic colors, borders, typography, spacing and radii. Locally bundled Inter and Lucide support offline use alongside the chess knight brand mark. Shared components provide primary, secondary and destructive buttons, cards, page headers, navigation items, status indicators, empty states, loading states and errors. Common form controls and validation styles use the same tokens. The shell's English copy lives in `frontend/src/shell/messages.ts` for future localization.

Navigation uses native links and browser history. The skip link, visible keyboard focus, current-page semantics and heading focus on route changes support keyboard use. All workspaces use the shared sidebar from the approved Overview prototype. It carries the same branding, navigation and forge artwork at widths of 256 px and 210 px on desktop layouts. At widths up to 48 rem the shell places all five labeled links and connection status above the workspace. Heatmaps keep their own horizontal scroll regions. The status shows checking, connected or unavailable from the real API response and recovers automatically. A retry button is available when the backend is unavailable.

## Settings — Implemented

Settings follows the approved D4.3 prototype with Dark Forge cards, gold section icons and weekday tiles. Profile and campaign fields use two columns on wide screens and stack on narrow screens. The weekly budget updates as the schedule changes. The sticky autosave strip announces status, validation, failure and revision conflicts beside the editing context, with retry and reload actions when needed.


The Engine tab is directly available at `/settings?tab=engine`. It shares the Settings navigation and app sidebar. It groups Chess Engine and System Hardware side by side at desktop widths, then Performance Profile, Hardware Benchmark and collapsed Advanced Diagnostics. It stacks cards at narrower widths. Management and write confirmations, live progress, stale benchmark history and explicit missing values follow the [Engine UI contract](GAME_INTELLIGENCE.md#0924--engine-uiux).

## Dashboard — Approved

- Today's training is the primary element.
- Show the active campaign.
- Show the current rating, training streak, and weekly goal.
- Include an annual GitHub-style activity heatmap.
- Provide training instructions, planned duration, and required resources.
- Allow training to start with one click.

Apply the unavailable-data rule in the progress overview: hide unavailable metrics rather than fabricate values.

Overview places Today’s Mission and the optional Bonus Mission panel first, followed by campaign and rating, streak and consistency, weekly progress and training dates, then annual activity and lifetime totals. The mission lists exercises and durations, with further instructions and resources under View Details. The annual heatmap uses Monday rows, five training-state colors and a local horizontal scroll region as needed. Calendar offers individual date selection and history details.

The Bonus Mission panel shows eligibility beside the main mission. When available, it offers an editable budget, generation, regeneration and cancellation. A generated bonus appears in the Today’s Mission card and uses the shared timer entry point. The previous session summary remains available underneath the preview. Completing a bonus preserves the recorded state of the regular mission with the same scheduled identity. Calendar labels bonus executions and offers the same confirmation flow for resets.

The active session and the completed or partial summary are embedded alternatives to the planned mission card. The active card groups the current exercise, timer and primary completion action, with resource and criteria details, optional records, queue adjustments and timer sound controls below. The summary leads with outcome, percentage, active time and per-exercise results. The original duration and budget are secondary details. The surrounding Overview uses the same composition as the mission card grows.

## Active Training Session — Approved

- Present exercises sequentially.
- Provide a timer with pause, resume, and early completion.
- Provide direct links to external training resources.
- Automatically record training duration and completed exercises.
- Allow optional notes and subjective difficulty assessment.
- Support partial session completion.
- Minimize manual data entry.

The approved [Training Planner design](TRAINING_PLANNER.md#session-management--approved) adds per-exercise timers, exclusion of paused time, overtime without automatic termination, confirmation or defined completion criteria, interruption saving, resume from the last exercise, recorded skips, in-session modification, and preservation of original plans and actual execution. Detailed selection algorithms and exercise-specific scoring remain **TBD**.

## Analysis Workspace — Approved

Within the existing Analysis sidebar entry, use Overview, Games, Performance, Weaknesses, and Reports as specified in [Game Analyzer Design](GAME_ANALYZER.md#user-interface--approved). Show imported/analyzed counts, queue/progress, active profile, priorities, filterable games, an interactive board, move-by-move analysis, evidence drill-down, historical comparisons, and report generation/export.

Analysis runs in the background without blocking training. Hide unavailable statistics. Initial diagnostic recommendations require user verification/approval; skill diagnostics remain outside onboarding.

The implemented Analysis views are Overview at `/analysis` and Games at `/analysis/games`. Games uses a bounded table with keyboard-accessible horizontal scrolling on narrow screens. Filters and sorting apply together through the filter form. Selection is page-local and clears when applying or resetting filters or changing pages. The batch action requires confirmation for a fresh run of any previously completed game. Per-game diagnostic inclusion is independent of evidence and processing status.

## Skills Workspace — Approved

Within the existing Skills sidebar entry, provide **Skills Overview**, **Competency Details**, and **Review Queue**, as specified in [Skill Tree Design](SKILL_TREE.md#skill-tree-ui--approved).

Overview shows the eight branches, hierarchical navigation, assessment coverage, and filters by mastery, priority, and review date. Distinguish unassessed from poorly mastered competencies. Details show the competency description, mastery, priority, last assessment/next review, history/available metrics, supporting positions, exercises, resources, and direct assessment/exercise access. The queue shows upcoming reviews/assessments, type, date, and estimated duration, integrated with Daily Mission without mandatory manual queue management.

Do not present a single aggregate percentage as overall chess strength. Hide unavailable statistics and retain release-dependent module visibility and the approved onboarding boundary.

## Onboarding — Approved

Use a four-step setup with a target duration of **under two minutes**:

| Step | Content |
| --- | --- |
| 1. Player profile | Display name, optional Chess.com username and optional rating. |
| 2. Training schedule | Configurable training days and session duration. |
| 3. Optional campaign | Goal, target date, and preferred time control. |
| 4. Configuration summary | Summary of the supplied configuration. |

All configuration remains editable. Do not hardcode a user profile or training schedule. Skill diagnostics are outside onboarding. Stage 08.3 implements the flow with the field rules in [Local configuration](CONFIGURATION.md#validation).

## Application Access — Approved

- Local-first operation.
- Single-user application.
- No registration or authentication.
- Localhost-only access.
- Local data storage.
- No mandatory cloud services.

Single-user access does not prescribe a specific player: each installation uses the information supplied by its user.

## Calendar and Training History — Approved

- Weekly and monthly views.
- Annual activity heatmap.
- Detailed session history.
- Activity states: **completed**, **partial**, **missed**, **planned**, and **rest**.
- Clickable days with session details and correction capability.
- Current streak, longest streak, and consistency metrics.
- Planned rest days do not break streaks.

Calendar activity states are distinct from the session statuses in [Training Planner Design](TRAINING_PLANNER.md#session-statuses--approved). Streak event effects and consistency metrics are Approved in [Gamification Design](GAMIFICATION.md#streak-system--approved). Stage 08.6 implements [calendar state mapping and aggregation](TRAINING_PLANNER.md#stage-086-calendar-and-history--implemented). Stage 08.7 uses the [approved streak aggregation](GAMIFICATION.md#streak-aggregation-and-rescheduling--approved). Existing principles concerning weekends and planned rest continue to apply.

## Progress Overview — Approved

Keep three areas separate:

1. Training consistency.
2. Competitive performance and game quality.
3. Demonstrated chess competencies.

Include rating history, baseline comparisons, period filters, and report export. Update statistics automatically when relevant data becomes available. Hide unavailable metrics rather than fabricate values.

Game Analyzer measurement areas, evidence requirements, report types, and analytical export formats (Markdown, JSON, CSV, PGN) are Approved in GAME_ANALYZER.md. Competency levels, assessment methods, and Skills views are Approved in SKILL_TREE.md. Exact metric/baseline definitions, thresholds, aggregation formulas, competency-specific verification rules, and export schemas remain **TBD**. Keep consistency rewards separate from actual skill development.

## Training Planner — Implemented

Training contains a program list and a reusable template editor. The weekly view shows seven dates, work and rest days, planned minutes, available minutes and schedule or resource warnings. Open a day to write the mission objective, add or customize ordered exercises, move the mission or approve a one-day adjustment. Apply an edit to the program draft, then save the program. Activate a program explicitly to show its scheduled mission in Overview. One-click context export and validated plan import are available from the program list. The import preview presents exercise order, budgets, resources and per-assignment confirmation. Approval opens the saved inactive plan. See [Manual Planner](TRAINING_PLANNER.md#stage-0842-manual-planner--implemented).

## Training Library — Implemented

The Library presents a searchable resource catalogue with filters for type, training category, availability, and access model. Available resources appear first. Cards identify the provider's access model and the user's access or ownership. Users can open an external resource in a new tab, add a personal entry, edit its details, or archive it. Archived entries are inspected through a separate view. See [Training Library](TRAINING_LIBRARY.md).

## Library Workspace — Implemented

The approved D4.2 prototype guides the illustrated category grid, resource cards and editor. Tiles reflect categories and resource counts from the local catalogue. Choosing a tile filters the catalogue and focuses search. Search and category selection stay visible, with type, availability and access model under More filters. Resource cards use two columns on wide screens and one on narrow screens. The editor places save and cancel beside its heading. See the [D4.2 visual verification and manual acceptance checklist](UI_UX_AUDIT.md#d42-manual-acceptance-checklist).

## Settings — Approved

- Player profile.
- Training schedule and planned breaks.
- Campaign.
- Appearance and language.
- Engine and integrations.
- Data management, import, export, backup, and restore.

Save settings automatically. Stage 08.3 exposes Player Profile, Training Schedule and Optional Campaign with save status, failure recovery and revision checking. Configuration changes must preserve training history. English is the initial interface language; future localization support does not establish additional launch languages.

## Design Constraints and Open Details

- **Approved:** prioritize **Zero Decision Fatigue** and the other principles in [Vision](VISION.md#overarching-product-principles--approved).
- **Approved:** separate consistency rewards from actual skill development.
- **Approved:** show only modules available in the approved release scope.
- **Approved:** 0.1 delivery scope in MVP.md; later detailed assignments remain **Proposed/TBD** in the [Roadmap](ROADMAP.md#release-plan--approved-direction).
- **Approved:** MVP 0.1 boundaries and acceptance criteria in MVP.md; later release details remain TBD. In 0.1 hide Analysis/Skills, XP and unavailable metrics; retain the basic library, streaks, and relevant approved training UX.
- **Approved:** gamification streak event effects, XP/reward values, consistency metric names, and level/achievement concepts in GAMIFICATION.md. Display current level, lifetime XP, and progress toward the next level separately from rating and demonstrated competencies.
- **Approved:** independent competency mastery levels, assessment history/evidence, and the Skills workspace in SKILL_TREE.md; diagnostic weakness alone cannot reduce mastery.
- **TBD:** XP progression formula, rank names, aggregation/rescheduling edge cases, exact competency assessment thresholds, and analytical definitions.
- **Approved:** functional Training Planner behavior in TRAINING_PLANNER.md, including the initial import/manual approach and session controls.
- **TBD:** detailed planning/review/adaptation algorithms, setup validation, analytical export schemas, remaining data formats, reward deduplication/overlap, and historical correction rules. History corrections must trigger XP recalculation under the approved gamification rules.
- **Approved:** Linux/Windows/macOS targets and the stack in ARCHITECTURE.md; Ubuntu is the initial validation environment. Exact versions/compatibility and platform-specific validation remain TBD.
- **Approved:** stage 08.8 implements Backup & Recovery in Settings as described in [Backup & Recovery Operations](BACKUP_RECOVERY.md).

## Stage 08.5 Session Interface — Implemented

Overview shows **Start Training** for a scheduled mission with exercises. During training it shows the current exercise, progress, countdown or overtime, instructions, completion criteria, resource links or references, metric definitions, and repetition rules. The result, difficulty and notes are optional. Changes save automatically. Pending edits stay with their exercise when the queue changes and are restored on refresh in the same tab. Completing, skipping, or confirming early finish also saves the submitted entries.

**Adjust remaining exercises** expands the session queue. It supports changing duration, moving unfinished items and skipping queued items. **End session early** opens an inline confirmation. The summary shows planned and actual duration, completion credit, lists grouped by exercise outcome, and saved records. During the backend restart recovery state, the current exercise offers **Resume timer**.

**Reset session** in a completed or partial summary opens an inline confirmation that lists the results, notes, difficulty ratings and training time that will be discarded. **Cancel** retains the session. After **Confirm reset**, Overview shows the mission currently scheduled for today, if any.

**Enable timer sound** unlocks audio through a click in the current page. **Mute timer sound** silences the alert. The visual expiration announcement and overtime remain available if audio is blocked or muted. Opening a new page or refreshing requires another click to enable audio.

## Stage 08.8 Backup & Recovery — Implemented

Settings has keyboard-operable Configuration and Backup & Recovery tabs within the existing shell. Backup status leads with the latest successful backup, followed by separate location and storage fields. The policy and archive cards use columns when space permits. The archive card contains the external ZIP selection. The verified restore panel shows archive metadata, explains the replacement and Pre-Restore backup, and requires a separate Confirm Restore action. Cancel returns focus to the initiating archive action. See the [D4.3 manual acceptance checklist](UI_UX_AUDIT.md#d43-manual-acceptance-checklist).

## Stage 09.1.5 Game Sources — Implemented

The approved `../chess-forge-mockups/ChessForge_Game_Sources.html` guides the Game Sources tab between Configuration and Backup & Recovery. The application uses its existing Settings tabs, shell, Inter typography, Dark Forge tokens, shared cards and buttons, and Lucide icons. The desktop provider grid stacks on narrower screens. Native dialogs support keyboard focus, Escape when idle and returning focus to the initiating control.

The database card counts logical games once and explains overlapping provider counts. Provider cards show their own confirmed account, filter settings, synchronization state, last success and expandable details. Synchronization runs in the backend while the user visits other workspaces. Running jobs use indeterminate progress. Account and selection changes retain imported games.

PGN preparation asks for per-file encoding before the backend preview. The preview uses backend limits and presents actual games, errors and candidate evidence. Colors are suggestions until selected. A link needs an eligible candidate with matching color. Earlier candidates in the same file batch must be created with that color. Expired and stale previews require a fresh preview. An uncertain confirmation can be retried with the same decisions.

Review and suppression dialogs group records by provider and page each group independently. While reviews are open, a change in a provider’s pending count refreshes that page and preserves evidence and selections for rows still present. Timed-out reads offer a retry. Timed-out writes offer a way to verify current state and release the dialog. PGN confirmation keeps the exact choices available for a safe retry. The review dialog shows evidence before enabling link or keep-separate actions. Explicit restoration reports imported, linked or pending review as distinct results. Database recovery reloads Settings data and invalidates pre-recovery previews and dialogs.

Prototype adjustments use production tabs and accessible controls, select encodings before parsing, allow multiple candidates, and show backend limits, errors, retries and indeterminate progress. Sample-import controls, simulated timers and demonstration data are omitted.

### Manual acceptance checklist

- Open Settings, navigate all three tabs with the keyboard, and check visible focus, dialog focus, Escape and focus return.
- Compare the desktop and narrow layouts. Confirm the provider cards and action buttons remain readable and usable. Review [desktop](screenshots/game-sources-desktop.png) and [narrow](screenshots/game-sources-narrow.png) browser captures.
- Confirm and edit each account and its filters. Start a synchronization, visit Training, then return to inspect progress and last success.
- Preview more than one PGN file with mixed encodings and a malformed game. Select colors, compare candidates, commit, and check the reported totals.
- Inspect review restrictions and confirm suppression restoration outcomes. Restore a backup with a Game Sources preview open in another tab and check that stale evidence disappears.
