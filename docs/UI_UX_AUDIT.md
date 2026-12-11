# ChessForge 08.8.2 — UI & UX Audit

The [Dark Forge design system](DESIGN_SYSTEM.md) is **Approved**. The audit, implementation order and final MVP acceptance are **Approved**. This report preserves the historical measurements, stage evidence and final acceptance decision.

The highest priorities are making the active exercise easy to use on a phone, carrying keyboard focus through session transitions, and making Calendar's year view operable. No Critical finding was observed in the sampled flows.

## Method and evidence

- Audited build `63bfa1b` on 2026-12-06 using Chromium and Playwright 1.65.2 against a running local application. Used an isolated database, fictional profile and program, built-in resources and the example import. The browser blocked external requests. Dates use Europe/Warsaw.
- Captured 149 full-page screenshots, including 48 states at each of the three main sizes and five additional reflow captures. Main sizes were 1440 × 900 (desktop), 1280 × 720 (laptop) and 390 × 844 (mobile). Also probed reflow at 320 × 800 on all five main routes. Coordinates below are CSS pixels from the top of the document at scroll position zero.
- Ran axe-core 4.10.3 with WCAG 2.0, 2.1 and 2.2 A/AA tags on the captured states at the three main sizes. It confirmed two distinct failing rules, target size and list semantics. Some checks, especially contrast over gradients and imagery, returned incomplete results. Visual and interaction review supplemented automation. Instrumented contrast checks on those surfaces, assistive-technology testing, other browsers and physical touch devices remain **TBD** for acceptance.
- Evidence is in `../chess-forge-audit/`. Prefix a screenshot stem below with `desktop-`, `laptop-` or `mobile-` and append `.png`. See also `measurements.json` for element geometry, focus and axe results, `keyboard.json` for the keyboard transition probe, and `reflow.json` for the 320 px probe.
- Reviewed `Overview.webp`, `Calendar.webp`, `Library.webp`, `Settings.webp` and `ChessForgeTheme.webp` from `../chess-forge-mockups/` for composition, hierarchy and atmosphere. The remaining views have no dedicated mockup in that directory. Approved behavior comes from [UX/UI](UX_UI.md), [MVP](MVP.md), [Training Planner](TRAINING_PLANNER.md), [Plan Import](TRAINING_PLAN_IMPORT.md), [Library](TRAINING_LIBRARY.md), [Backup & Recovery](BACKUP_RECOVERY.md), [Gamification](GAMIFICATION.md) and [Data Model](DATA_MODEL.md). Priorities follow the [product principles](VISION.md#overarching-product-principles--approved).

Severity reflects user impact. **Critical** means a core workflow is unusable or the interaction exposes data to loss without a practical recovery. **High** means a substantial daily training or accessibility barrier. **Medium** means meaningful friction with a usable path. **Low** means primarily visual or editorial drift.

## Shared shell and responsive layout

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| SH-01 | High | At 320 px the sidebar takes 136 px and leaves 184 px for the entire main panel before padding. Overview reaches 333 px document width. At 390 px the permanent sidebar and artwork still squeeze calendars and forms. Overview also spills to 1441 px at 1440 and 1284 px at 1280 in sampled states. See `reflow-320-overview.png`, `reflow.json` and `session-running`. | Give narrow workspaces the viewport width with compact, keyboard-accessible navigation. Contain horizontal chart scrolling within its own region. Preserve navigation labels, current location, skip link and connection status. |
| SH-02 | Medium | Root background, surface, border and accent are `#0D1015`, `#171B21`, `#353B43` and `#E6B95E`. Headings use Georgia and body uses system UI. Desktop Training h1 is 50.4 px at weight 700 and Overview h1 34.56 px at weight 700. Common actions measure about 37–39 px and some mobile actions wrap to 60 px. See `measurements.json`, `training-programs` and `backup-restore`. | Apply the approved tokens in shared components, deliver Inter locally and allocate enough width for action labels. Use consistent icon stroke, spacing, radii and functional motion. Check contrast and focus against rendered backgrounds. |

## Overview and Bonus Mission

The desktop view follows `Overview.webp` through the primary mission card, gold start action, chess artwork, adjacent metrics, streak strip and heatmap. Start Training takes one action and View Details reveals additional instructions.

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| OV-01 | Medium | On mobile, Generate Bonus Mission starts at y=1510 on an empty dashboard and y=2237 after regular completion. Its validation error shares that distant area below metrics and the heatmap. The generated preview correctly receives heading focus. See `overview-empty`, `summary-completed`, `bonus-error` and `bonus-preview`. | Put a quiet optional entry beside the eligibility state and keep feedback by the initiating control. Retain the successful preview focus and priority of the regular mission. |
| OV-02 | Medium | Completing a bonus after the regular session exposes Start Training for the already completed regular mission below the bonus summary. The page gives conflicting cues about the day's outcome. See `bonus-summary`. | Derive the regular card from the regular session outcome and label regular and bonus results clearly. Preserve rest-day and streak rules. |
| OV-03 | Low | Planned and rest appear in gray variants in the Overview activity treatment and as pale blue and gray in Calendar. See `overview-planned` and `calendar-month`. | Share approved state colors and readable text or symbol cues across time scales. |

## Training Session and Session Summary

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| SE-01 | High | Complete exercise, Pause timer and Skip exercise share the secondary button treatment and follow instructions, resource, completion criteria, metrics and repetition rules. On the mobile keyboard-start capture, Complete exercise starts at y=919 and Pause timer at y=966 on a viewport 844 px high. Opening notes pushes early finish and queue adjustment farther down the phone layout. See `session-running`, `session-paused-notes`, `session-adjust` and `session-keyboard`. | Group the current exercise, timer and visually primary completion action. Keep the resource and essential instructions close, with optional results and queue editing secondary. Preserve timer and autosave behavior. |
| SE-02 | High | Starting a session, opening early-finish confirmation, reaching the summary and opening reset confirmation leave focus on `body` when the triggering control disappears. After starting with Enter, the first Tab reached Enable timer sound. See the active-element measurements for `session-running`, `session-end-confirm`, `summary-partial` and `summary-reset`. | Focus the new exercise or summary heading and a meaningful control or heading in confirmations. Return focus to the invoking control on cancel. |
| SE-03 | Medium | The summary puts duration and budget detail before completion and exercise outcomes, lengthening the scan on mobile. Reset uses generic button styling directly after results. See `summary-partial`, `summary-completed` and `summary-reset`. | Lead with outcome, completion and active time. Keep planned vs. actual detail and place destructive reset in a distinct secondary area. |

## Calendar and History

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| CA-01 | High | Axe flagged all 365 year-view date buttons at each main viewport under WCAG 2.2 target size. A representative button is 13.1 × 13.1 px with 8.6 px safe space per axe. Individual tab stops also lengthen sequential keyboard navigation. See `calendar-year` and `measurements.json`. | Provide larger spaced date targets or a dense annual overview with a directly accessible month/date selector. Verify keyboard movement and visible focus within scrollable content. |
| CA-02 | Medium | Week and month use broad pale fills. The reference uses dark date cells and smaller state accents. On mobile, week is a vertical stack and month compresses date and status text into narrow cells. See `calendar-week` and `calendar-month`. | Use surface-colored cells with consistent state cues. Distinguish today and selection from outcome, and use the width recovered by SH-01. |
| CA-03 | Medium | The original mission and recorded outcome repeat details in a long linear view. Correct session opens the form with focus on `body`. See `history-day`, `history-correction` and `history-revisions`. The future-mission reschedule form is shown in `calendar-reschedule`. | Present recorded outcome and correction status first, with easy access to the scheduled mission and revision evidence. Focus the edit heading or first field and return focus on cancel. |

## Training Programs

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| PR-01 | Medium | Export Training Context, Import Training Plan and Create Training Plan stack before the active program on mobile. The state label sits adjacent to the name while Edit, Deactivate and Archive wrap. See `training-programs`. | Make the active program and its dates easy to identify. Group interchange actions and de-emphasize infrequent state-changing row actions. Preserve explicit activation. |

## Plan Editor and Import

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| PL-01 | Medium | Save training plan is at y=909 and Apply mission at y=2631 on mobile. The mission form follows the whole week. Entry to the plan editor leaves focus on `body`; the mission form moves it to the date field. See `plan-editor` and `plan-mission`. | Place mission editing nearer the selected day or give it a focused editing surface. Distinguish applying a mission to the draft from saving the program and connect validation to the relevant controls. |
| IM-01 | Medium | Axe reports `listitem` at each viewport when the import displays a schema-version error. The alert role on the parent removes its exposed list semantics. The error starts with the technical path `/schema_version`. See `import-validation`. | Use an alert wrapper with a semantic list inside. Lead with the needed correction and retain the JSON path for diagnosis. |
| IM-02 | Medium | File controls, nested plan content, budget, prerequisites and approval form one long column. Approve and save inactive plan is at y=1831 on the phone and disabled while a resource must be confirmed. See `import-upload` and `import-preview`. | Summarize validation and the remaining prerequisites near the top and beside approval. Preserve file validation, budget detail, confirmation and explicit activation. |

## Exercise Templates

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| ET-01 | Medium | Create exercise template opens the form with focus on `body`. The disabled create button remains gold above the editor and competes with Save template at y=950 on mobile. See `templates-list` and `templates-editor`. | Focus the editor heading or first field. Return to the initiating control or saved row. Give Save template the primary emphasis while editing and keep optional exercise details available. |

## Library

The illustrated category cards follow the reference's direction and reflect available resource records. Add Resource properly focuses Name.

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| LI-01 | Medium | On mobile, archive controls and filters stack before results. In the editor, Add Resource stays prominent at the top while Save resource appears at y=1350. See `library-categories`, `library-category`, `library-filters`, `library-empty` and `library-editor`. | Keep search and active category prominent, place rare filters behind the existing disclosure, and raise the editor's action above catalogue controls while editing. Keep explicit external openings and archived status. |

## Settings and Backup & Recovery

Settings carries over the reference's warm surfaces, section icons, desktop field alignment and day chips. Backup has no dedicated reference. The isolated run verified manual backup creation, restore with a Pre-Restore copy, and download of the open-format export. See `backup-restored`.

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| ST-01 | Low | On mobile, Saved sits by the title outside the viewport when editing the lower schedule and campaign fields. See `settings-configuration` and `settings-campaign`. | Make save status discoverable in the editing context, reusing the existing status announcement and retry affordance. |
| BK-01 | Medium | Restore preview correctly focuses Confirm restore and explains the replacement. Create Backup, Confirm Restore and Save Backup Policy nevertheless all retain gold emphasis on the same long mobile page. See `backup-empty`, `backup-created` and `backup-restore`. | Give restore confirmation a clear visual boundary. Keep source metadata, replacement scope, cancel and confirm together. Preserve verification and the Pre-Restore copy. |
| BK-02 | Low | Location, capacity and archive history take several wrapped rows at phone width, reducing the visibility of the latest verified copy. See `backup-created`. | Lead with the latest verified copy. Make capacity and local paths separately readable while preserving export and schedule controls. |

## Onboarding

| ID | Severity | Observation and evidence | Proposed solution |
| --- | --- | --- | --- |
| ON-01 | Medium | The four step names stack above a card that repeats the step number and active step title. At 390 px, Schedule Continue begins at y=1016 and the final confirmation at y=986. Brand artwork occupies a permanent side column. See `onboarding-profile`, `onboarding-schedule` and `onboarding-summary`. | Use compact progress and the full mobile content width. Preserve four steps, optional campaign, retained values on back, and the under-two-minute target. |
| ON-02 | Low | Campaign fields appear disabled beneath the optional campaign checkbox and sit between the choice and Skip campaign. Required-name validation correctly focuses the failing field in step one. See `onboarding-campaign` and `onboarding-validation`. | Make the optional choice clear and reveal its details on opt-in. Preserve the direct skip path and field-level validation focus. |

## Shared component improvements — Proposed

- Update shared buttons, cards, headings, fields and state tokens together. Give each task surface one primary action and consistent secondary, destructive, disabled, busy and success treatments.
- Reuse the shell's navigation and focus mechanisms where possible. Apply a consistent focus handoff for changed views, inline editors and confirmation surfaces, with focus return on cancel. Associate field errors and hints with their inputs.
- Align Calendar and Overview state rendering. Use text or symbol cues with color. Keep focus visible inside scroll regions and provide appropriately spaced interactive date targets.
- Reduce daily decisions first, keep bonus training optional and planned rest intact, retain source and revision evidence, keep activity distinct from mastery, and preserve local backup and export.

## Implementation order — Approved

The manual checklists below are retained as repeatable scenarios. Acceptance is recorded at the stage level. An individual checkbox does not establish whether the user ran that particular scenario.

1. **D1 — Design System Foundation.** Implement shared styling and address SH-01 and SH-02. Verify four viewport sizes, computed styles, offline assets, keyboard navigation, contrast and motion.
2. **D2 — Overview and Training Session.** Address OV-01–03 and SE-01–03. Verify one-action daily start, visible exercise controls, session focus transitions, accurate regular and bonus outcomes, and existing timer and persistence behavior.
3. **D3 — Calendar and History.** Address CA-01–03. Verify interactive target size, keyboard date navigation, state and selection cues, and access to original and corrected records.
4. **D4 — Remaining application views.** Address PR-01, PL-01, IM-01–02, ET-01, LI-01, ST-01, BK-01–02 and ON-01–02. Verify keyboard and touch flows, explicit activation after import, backup and restore, and the onboarding time target.
5. **D5 — Final UI/UX verification.** The user closed D5 by explicit manual acceptance and waived the additional comprehensive automated audit. The standard [quality gates](TESTING.md) remained part of release preparation.

## D1 implementation and verification — Accepted

D1 passed code review, CI Quality #23 and user acceptance. D1 uses a persistent desktop sidebar and a compact navigation row at widths up to 48 rem. Shared styling covers colors, typography, spacing, form controls, action variants and interactions. Inter is bundled by Vite and Lucide icons use a common stroke width. The distribution assets carry the upstream Inter (OFL-1.1) and Lucide (ISC and MIT for Feather portions) notices.

Playwright captured the same 42 states before and after at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. Each phase has 168 PNGs and a measurement report in `../chess-forge-audit/D1/`. The after run found no whole-page horizontal overflow in those states. At 320 px a keyboard probe verified all five labeled links, visible focus, the current-page indicator, heading focus after navigation, the skip link and connection status. It also checked the bundled font, 40 px input and primary-button height, 8 px control radius, hover and active color, and reduced motion. Shared color pairs passed the measured contrast thresholds. The lowest measured text ratio was 6.18:1 and the field boundary measured 4.05:1.

The D1 baseline still showed the annual date target and import list findings. D3 and D4.1 addressed them. Contrast over artwork and gradients had incomplete automated results. The [D5 closeout](#d5--final-uiux-acceptance--approved) describes the verification limits.


## D2 implementation and verification — Approved

- **OV-01.** The secondary bonus panel sits beside Today’s Mission on desktop and directly after it on narrow screens. It shows availability, options and generation feedback together.
- **OV-02.** Overview checks existing day history after a bonus to distinguish a completed or partial regular session for the current scheduled mission from a session for a different mission. Regression tests cover the matched and superseded mission identities and reload after bonus completion.
- **OV-03.** Overview uses the five approved state colors for weekly markers, annual cells and the legend. Weekly symbols and annual date/state names supplement color. The heatmap uses a single color per state.
- **SE-01 and SE-02.** The current exercise, timer and primary completion action appear together. The card keeps resource access, criteria and existing optional fields. The keyboard starts and advances training from a focused exercise heading, moves into early-finish and reset confirmations, returns on cancel and reaches the resulting mission or summary after success.
- **SE-03.** Regular and bonus summaries identify the outcome, completion percentage and active time before the exercise groups. Original duration and budget are disclosed separately. Reset sits in a separate action area with explicit confirmation.

The three mockups guide composition. The session keeps actions close to the timer for consistent keyboard order and mobile visibility. Progress uses recorded exercise counts. Summary uses recorded per-exercise results, difficulty and notes. Mockup-only actions, shortcuts, board interactions and aggregate metrics are outside the approved scope.

Playwright evidence is in `../chess-forge-audit/D2/`. The before and after runs each cover 15 states at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. The after run found no whole-page overflow or confirmed axe A/AA violations in the sampled Overview and session states. Playwright measured weekly symbol contrast at 4.74:1 or higher and confirmed stable column positions and widths across mission states. See `verification.json` alongside the screenshots. The annual heatmap can scroll inside its own labeled region. Axe contrast checks over artwork remain incomplete. At this stage, Calendar targets and import list semantics remained in D3 and D4.1 respectively. See the [D5 closeout](#d5--final-uiux-acceptance--approved) for final verification limits.

### D2 layout stability refinement

The desktop timer used an intrinsic-width column. Adding the paused label shifted the timer 56 px horizontally. The primary action followed variable-length guidance and shifted 122 px upward on the first desktop exercise transition. Save failures inserted an alert above the controls. The first visual correction stretched the bonus panel only while planned mission artwork was present.

The timer now has a stable column and uses tabular numerals. Its pause indicator and time values have separate positions. The primary action precedes variable-length guidance, confirmations and optional disclosures in both visual and keyboard order. Record alerts appear below the controls. The active card has a desktop minimum height and grows with content. The bonus panel stretches to the full height of the adjoining mission column on desktop and follows it in the document flow on narrow screens. The wide summary places completion and active time beside exercise outcomes.

Playwright measured 19 states at four viewports before and after, including a timer tick, pause, delayed record save, exercise transition and extended instructions. The sampled timer and primary action positions stayed stable across the ordinary active transitions. Both desktop cards share their top and bottom edges. Screenshots, axe results and geometry are in `../chess-forge-audit/D2/refinement/`. This refinement was included in D2 manual acceptance.

### D2 final visual alignment — Approved reference

`../chess-forge-mockups/OverviewPrototype.html` is the primary reference for Overview structure and visual treatment. The three WebP mockups are supplementary. The production dashboard uses the prototype’s column ratios, desktop card stretching, responsive stacks, background artwork, overview typography hierarchy, weekly state tiles, annual cell geometry, segmented exercise progress and status-led summary. The approved shared design tokens, offline Inter and Lucide assets remain in use.

Playwright renders the prototype and the running application at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. The comparison uses the prototype’s campaign, rating and exercise names in an isolated application profile and normalizes comparison-only prototype metrics and activity to the same effective results. Other interactions and states are measured without retaining extra screenshots. The evidence folder `../chess-forge-audit/D2/final-alignment/` holds 12 screenshot pairs, card geometry, cropped pixel-distance comparisons and axe results. The mission column matches prototype width within one pixel in all 12 pairs. Card heights differ with the retained production controls and data. The 76 sampled application states have no page-level horizontal overflow or confirmed axe A/AA violations. Automated contrast checks on artwork and gradients remain incomplete.

Production keeps the real Overview heading and navigation, exercise names and durations, details control, live time, dated outcome, and per-exercise history. The primary exercise controls stay above variable instructions so long text cannot push them out of the first mobile screen. The timer, action positions and surrounding row widths are measured through pause, exercise transition and delayed autosave. The summary keeps the completed, skipped and unfinished groups and preserves access to results, notes and difficulty. Bonus generation keeps the existing availability and validation behavior. These retained controls and data, together with the local Inter and Lucide assets, account for the remaining pixel differences. The prototype’s state switcher and simulated interactions are demonstration controls.

### D2 manual acceptance checklist

D2 was accepted by the user.

- [ ] At desktop and laptop sizes, compare planned, running and summary states. Confirm the bonus panel, profile, streak, week and annual sections keep their order and the mission card grows as needed.
- [ ] On a phone, start training and confirm the exercise, remaining time and Complete exercise are visible together. Pause, resume, open the resource and verify notes, result, difficulty, timer sound and queue controls remain reachable.
- [ ] By keyboard, start and advance a session. Open and cancel early-finish confirmation, then confirm it. Check focus on the next exercise, the safe confirmation action, the returning trigger and the summary.
- [ ] Review partial and completed summaries. Confirm exercise outcomes, notes, original plan and budget. Cancel reset and verify the record remains, then confirm reset on a disposable session.
- [ ] On a rest day and after completing a regular mission, check bonus eligibility and preview. Complete a bonus after regular training and reload Overview. Confirm there is no new Start Training for that same regular mission and the credited streak remains correct.
- [ ] Review the weekly state markers and annual legend. At narrow widths, scroll the heatmap horizontally and confirm the surrounding page remains within the viewport.

## D3 implementation and verification — Approved

The user visually accepted D3 after code review and CI Quality #27.

- **CA-01.** Year uses square date targets organized into responsive Monday-start bands. A single day is in the Tab order. Arrow keys move by day or week, including across bands. Dates expose the full date and training state, with visible symbols and separate current, selected and focus treatments.
- **CA-02.** Week and Month use dark tiles, consistent outcome symbols, independent selection and today indicators, and readable active and planned durations in Week. The period statistics cards use the existing API aggregates in every view.
- **CA-03.** Selected Day leads with the outcome and time, then recorded sessions, correction status, exercise fields, original schedule and move records. Per-exercise details and revision snapshots are expandable. Editors receive focus on open, return it to the trigger on cancel and focus the corresponding record on save. Bonus and reset behavior follow the existing workflow.

The approved HTML reference is `../chess-forge-mockups/CalendarPrototype.html`. The [design system](DESIGN_SYSTEM.md#calendar-annual-heatmap--approved) records the approved Calendar annual palette and geometry. Visual evidence is in `../chess-forge-audit/D3/`. It pairs application and prototype captures of Week, Month, Year, selected day, correction, revisions and rescheduling at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. The comparison uses a fixed date and matching schedule and history fixture data. The application preserves the production completion formula, per-exercise correction fields, revision snapshots and validation controls. The prototype uses demonstration calculations and simulated interactions. The committed shared shell and local Inter produce additional differences in geometry and typography. Calendar WebP was unavailable in the mockup directory.

The sampled app states had zero page-level horizontal overflow and zero confirmed axe-core WCAG A/AA violations. Year targets were square and at least 32 px at all four sizes. Annual state symbols meet at least 4.26:1 contrast against their composited swatches. Keyboard checks covered arrow selection, one date tab stop, visible focus, and focus on correction open, cancel and save and rescheduling open and cancel. Axe flagged contrast over layered backgrounds for manual review. The evidence records Chromium checks. Assistive-technology and real-device results are unrecorded.

### D3 manual acceptance checklist

- [ ] Compare Week, Month and Year with the reference at all four sizes. Verify today, selection and state on the same and different dates, including a leap year and a week crossing a year boundary.
- [ ] Tab into and out of Year. Move across week and band boundaries with arrows. Select dates by pointer and with Go to date, then verify the matching detail panel and visible focus.
- [ ] Compare period totals and a Planned or Rest-only period with the existing calculation rules. Verify active time and planned duration on Week cards and the selected-day panel.
- [ ] Open and cancel Correct session, then save an edit. Verify focus, exercise fields, original schedule, and previous and recorded values in History of changes.
- [ ] On disposable data, record a missed session and reschedule an eligible mission. Check validation, cancellation, focus, period updates and move history.
- [ ] Verify a regular and Bonus Mission on the same day. Cancel and then confirm a bonus reset on disposable data. Verify the retained regular history. Repeat core navigation with external requests blocked.

## D4.1 Training Programs & Plan Editor — Approved

The user visually accepted D4.1 after code review and CI Quality #28.

The user approved `../chess-forge-mockups/TrainingPrototype.html` as the visual reference for D4.1, with `OverviewPrototype.html` and `CalendarPrototype.html` as consistency references. The approved Planner and Import specifications govern behavior.

| Finding | Implementation |
| --- | --- |
| PR-01 | The active program leads with a distinct outline, a named state, dates, campaign and objective. Program creation is primary, with related interchange controls grouped together. Archive confirmation keeps focus in the workflow, and the archive view opens saved plans read-only. |
| PL-01 | Program details place Save training plan beside the heading. The Week section shows recurring, planned and available time with day cards, named states and exercise summaries. The mission editor focuses the date field and keeps draft actions visible while scrolling. Apply, remove and cancel return focus to the relevant day. |
| IM-01 | The alert wraps a semantic list. Each item starts with the validation message and retains its JSON path. |
| IM-02 | The preview shows validation status and remaining prerequisites beside a shortcut to approval. Weekly budgets precede expandable phases, weeks and missions. Review and approval uses a separate card with explicit assignment confirmations and a save-inactive action. |

Playwright captured the prototype and production build in seven states at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. All 28 application states fit the viewport width and had zero confirmed axe-core WCAG A/AA violations. Playwright verified focus transitions and the sticky mission action at all four widths. The screenshots, overlays, pixel differences and verification data are in `../chess-forge-audit/D4.1/`. The prototype includes sample workflow controls and a reference banner. The application preserves the delivered shared shell, local Inter, range-limited week navigation, real validation and inactive imports. Secondary program fields and imported mission contents remain available in disclosures.

### D4.1 manual acceptance checklist

- [ ] Compare Programs and the archive with the prototype at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. Confirm program dates, states, campaign, objective and available actions.
- [ ] On disposable data, activate and deactivate explicitly, cancel and confirm archive, then open the archived plan and verify read-only behavior.
- [ ] Create or edit a program. Verify campaign, additional details, phase fields, week navigation, adjusted budgets and expandable exercise summaries. Save and reload.
- [ ] Open a mission with the keyboard. Add template and custom exercises, reorder them and check resource access and budget validation. Apply and verify that the change appears in the draft. Save the program and confirm that the change persists after reload. Check cancellation and removal.
- [ ] Import invalid JSON and check message order and focus. Validate a correct plan, expand phases, weeks and missions, then jump to approval. Confirm the button requires each listed resource confirmation. Approve once and verify that the imported plan is inactive and the previous active program remains active.
- [ ] Verify keyboard focus and visible indicators across editor, cancel and approval transitions. Check touch and reflow at 320 px and repeat the workflow with external requests blocked.

## D4.2 Exercise Templates & Library — Approved

The user visually accepted D4.2 after code review and CI Quality #29.

The user approved `../chess-forge-mockups/TemplatesLibraryPrototype.html` as the D4.2 visual reference, with the Overview, Calendar and Training prototypes as consistency references. The approved [Training Planner](TRAINING_PLANNER.md#stage-0842-manual-planner--implemented) and [Training Library](TRAINING_LIBRARY.md) specifications govern behavior.

| Finding | Implementation |
| --- | --- |
| ET-01 | Template cards show exercise type, minutes, linked resource and built-in or archived state. The inline editor puts Save template and Cancel template edit beside its title. Secondary fields are expandable. Focus enters the first field, returns to the initiating control on cancel and moves to the saved or archived card on completion. |
| LI-01 | The category grid keeps actual counts and opens the corresponding resource list. Search and Training category lead the filter card, with type, availability and access model under More filters. Resource cards show availability, access model and personal access separately. The editor groups availability and access, puts actions at the top and connects validation feedback to the affected field. |

The Playwright evidence in `../chess-forge-audit/D4.2/` pairs 11 prototype and application states at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. The 44 application captures fit their viewport widths and had zero confirmed axe-core WCAG A/AA violations. Keyboard checks covered form entry, required-field focus, editor and archive cancellation, category navigation and save-button visibility at all four sizes. The application preserves the delivered shared shell, local Inter, real exercise type labels, and available link and archive behavior. The prototype uses example records, a reference banner and a simulated workspace switch.

### D4.2 manual acceptance checklist

- [ ] Compare Exercise templates, the Library category grid, and resource cards at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. Confirm real counts, labels, availability, built-in and archived states, and two-column resource reflow.
- [ ] Create and edit a template, including secondary details and an associated resource. Check required fields and focus on entry, cancel and save. Verify that a saved mission retains its snapshot after editing and archiving the template.
- [ ] Cancel and confirm template and resource archive on disposable data. Verify focus restoration on cancel and suitable focus after confirmation. Inspect the retained records and their available actions.
- [ ] Select a Library category and use search, then combine type, availability and access model filters. Verify effective availability when personal access is denied and check an explicit external link in a new tab.
- [ ] Add and edit a resource, including optional details. Try a missing name, an invalid URL and an invalid competency label. Confirm that the editor retains the draft, identifies the invalid field and restores focus on save and cancel.
- [ ] Repeat essential flows offline and with keyboard navigation. Check visible focus, contrast and touch reflow on a narrow device.

## D4.3 Settings & Backup — Approved

The user visually accepted D4.3 after code review and CI Quality #30.

The user approved `../chess-forge-mockups/SettingsBackupPrototype.html` as the D4.3 visual reference. The Overview, Calendar, Training, and Templates and Library prototypes provide consistency references. The approved [local configuration specification](CONFIGURATION.md) and [backup operations specification](BACKUP_RECOVERY.md) govern behavior.

| Finding | Implementation |
| --- | --- |
| ST-01 | Configuration uses Dark Forge surfaces, gold section headings, Calendar-style weekday tiles, and a weekly budget panel. The autosave strip remains in view while scrolling and announces saving, saved, invalid, failed, and conflict states near the form. Retry and reload controls remain in the strip. |
| BK-01 | A validated restore opens a separate destructive panel with date, type, application version and schema revision beside the replacement warning and Pre-Restore explanation. Focus enters the heading after validation and returns to the initiating archive action on cancel. Archive validation errors appear in the archive section. |
| BK-02 | The latest successful backup leads the status panel. Location and space have separate fields, and verified archives use compact timestamp, type and size rows. Create Backup leads the routine actions. External ZIP selection sits with Available backups. Location and retention settings have independent save actions. |

The Playwright evidence in `../chess-forge-audit/D4.3/` pairs 13 prototype and application states at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. All 72 sampled application states, including supplemental failures and long paths, fit their viewport widths and had zero confirmed axe-core A/AA violations. Keyboard checks covered tab navigation, weekday selection, sticky save feedback, path validation and focus on entry and cancel for both restore sources. The application uses the shared shell, local Inter, actual archive metadata and validation responses. The prototype uses example records, a reference banner and simulated persistence.

### D4.3 manual acceptance checklist

- [ ] Compare Configuration and Backup & Recovery at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. Use Arrow keys, Home and End on the Settings tabs and check visible focus.
- [ ] Edit the profile, toggle weekdays and change duration. Verify the weekly budget and inspect both campaign states. Use a narrow viewport to check that auto-save feedback stays visible from the campaign fields.
- [ ] Verify saving and saved announcements. Try an invalid rating or duration, then check field associations and retained edits. Trigger a save failure and a revision conflict and verify retry and reload behavior.
- [ ] Open the backup location editor. Try a relative path, then explicitly save a valid absolute folder on disposable data. Verify that prior archives remain in their original location. Exercise long paths and confirm that saving location and policy persists only the submitted settings.
- [ ] Check the empty archive state, create a backup, and compare the latest date and type, storage usage and available archive sizes. Enable and disable automatic frequencies, confirm each retention count, and verify that required and manual backups display their retention rules.
- [ ] On disposable data, preview a listed ZIP and an external ZIP. Inspect metadata, focus and cancellation. Try an invalid ZIP, then confirm a verified restore. Check the Pre-Restore archive, restored data and unfinished-session protection. Export JSON separately and verify that the application rejects it as a restore archive.
- [ ] Repeat essential flows offline. Review touch reflow and the live status and validation announcements with assistive technology.


## D4.4 Onboarding — Approved

The user visually accepted D4.4 after code review and CI Quality #31.

The user approved `../chess-forge-mockups/OnboardingPrototype-visual.html` as the primary visual reference, with `OnboardingPrototype-v3.html` for sequential interactions and `SettingsBackupPrototype.html` for consistency. The [local configuration specification](CONFIGURATION.md) governs validation and persistence.

| Finding | Implementation |
| --- | --- |
| ON-01 | A centered card presents one step at a time. The four-segment progress row uses an accessible current-step indicator and checkmarks with text equivalents for completed steps. The schedule reuses the Settings weekday tiles and budget panel. The grouped summary keeps Back and Confirm and save visible on narrow screens while the user reviews the values. |
| ON-02 | The campaign fields appear only after opt-in. The direct Skip campaign action remains available. Back retains input, each step transition focuses its heading, and each unsuccessful Continue focuses the first invalid field or the training-day group. |

The primary static mockup shows all steps together for inspection. The interactive mockup and the application use a sequential flow. The application preserves the delivered shell, local Inter, blank initial values, real validation and save feedback, and navigation to Overview. The evidence in `../chess-forge-audit/D4.4/` compares the four step cards and interactive flows at 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800. All 62 application states fit their viewport widths and had zero confirmed axe-core WCAG A/AA violations. The production Summary kept its actions visible on entry on both narrow viewports. Rerendered D4.3 states matched the accepted Settings and Backup geometry.

### D4.4 manual acceptance checklist

- [ ] At 1440 × 900, 1280 × 720, 390 × 844 and 320 × 800, verify that the brand and connection status are visible before setup, the main navigation appears after setup, and the active step and completed steps are identifiable without relying on color.
- [ ] Using only the keyboard, complete the four steps with Continue and Back. Verify that focus reaches the new heading and that all entered values persist when returning to an earlier step.
- [ ] Start with empty fields and no training days selected. Try an empty name, an invalid rating, no selected days and an invalid duration. Verify error messages, focus and the calculated weekly budget after correcting them.
- [ ] Enable the campaign and validate the goal, date and time control. Turn it off and on to check that the draft survives. Use Skip campaign and verify the resulting summary.
- [ ] Review the grouped summary and explicit confirmation. With disposable data, delay the save, attempt a duplicate, and test a save failure and retry. Open saved setup after a conflict and verify that the saved profile opens on Overview.
- [ ] Repeat essential flows offline. Review touch reflow and progress, validation and saving announcements with assistive technology. Check the under-two-minute target during manual acceptance.


## D5 — Final UI/UX acceptance — Approved

The user explicitly accepted the current application, including the Application Shell and D1–D4.4, and closed D5 for the v0.1.0 release. Previous code reviews, successful CI runs and the stage evidence above support the decision. The user intentionally waived the additional comprehensive automated D5 audit. The stage-specific Playwright, axe-core, keyboard and visual evidence remains scoped to the sampled states and viewports. Comprehensive screen-reader, cross-browser, real-device and artwork-contrast results were not recorded. The under-two-minute onboarding target has no recorded human timing result.

Stage 08.9 ran the standard [quality gates](TESTING.md) and isolated Ubuntu installation, update, startup and recovery checks. These checks are recorded in [Pre-Release Technical Stabilization](PRE_RELEASE_STABILIZATION.md#v010-release-verification--stage-089). They are separate from D5 manual acceptance.

## Stage 09.2.4 Engine UI/UX

**Status** — Accepted after review of `bdee09ddcc21917806c95f8f74ec60044775e0a5` and successful CI Quality #55.

The primary reference is `../chess-forge-mockups/EnginePrototype.html` at SHA-256 `cf6e89f5f747cad50f0ae0b550f29fc4a2a97b934d5871e1f54938b602190e9d`. The Settings Backup and Overview prototypes and the [Dark Forge design system](DESIGN_SYSTEM.md) provide consistency references.

The production view matches the two-column desktop opening, stacked narrow layout, gold section hierarchy, radio profile cards, duration-first benchmark comparison and collapsible diagnostics. It retains the production sidebar and local Inter typography. With the preview controls and simulated footer removed, the first card starts about 73 px earlier on desktop. Live data changes text lengths and heights. Production shows additional result columns for achieved depth and available RAM. At narrow widths the table scrolls within its labeled region. The 320 px layout also moves profile allocation values below the radio labels.

### Screenshot evidence

Chromium captured the approved default prototype and the production build at the same viewport sizes. Production used a disposable local database, an explicitly validated native Stockfish 19 executable, current Ubuntu hardware measurements and the completed native 09.2.3 benchmark record. The selected engine in these captures is external. Its publisher archive verification therefore shows not applicable. The selected Balanced profile is pending effective validation until the UCI process is used.

| Viewport | Prototype | Production | Production document width |
| --- | --- | --- | ---: |
| 1440 × 900 | [Prototype](../../chess-forge-audit/09.2.4/prototype-1440x900-viewport.png) | [Production](../../chess-forge-audit/09.2.4/production-1440x900-viewport.png) | 1440 px |
| 1280 × 720 | [Prototype](../../chess-forge-audit/09.2.4/prototype-1280x720-viewport.png) | [Production](../../chess-forge-audit/09.2.4/production-1280x720-viewport.png) | 1280 px |
| 390 × 844 | [Prototype](../../chess-forge-audit/09.2.4/prototype-390x844-viewport.png) | [Production](../../chess-forge-audit/09.2.4/production-390x844-viewport.png) | 390 px |
| 320 × 800 | [Prototype](../../chess-forge-audit/09.2.4/prototype-320x800-viewport.png) | [Production](../../chess-forge-audit/09.2.4/production-320x800-viewport.png) | 320 px |

Full-page captures use the same names without the `-viewport` suffix. The prototype's default ready state overflowed horizontally on both mobile sizes. The production viewport stayed within its width on all four sizes.

### Accessibility evidence

Axe-core 4.11.1 reported zero WCAG A/AA rule violations across the four production viewports, mobile profile confirmation and expanded mobile UCI diagnostics. The [scan report](../../chess-forge-audit/09.2.4/checks.json) identifies contrast checks requiring manual review for the shared sidebar artwork, clipped table cells and dialog text. Secondary and primary text on the Engine card surface measure approximately 6.18:1 and 14.10:1. Sidebar and dialog text were visually reviewed against their surfaces. Playwright covers keyboard tabs, browser history, Escape focus restoration, structured errors, progress announcements and horizontal table scrolling. A full assistive-technology review remains open.

## Stage 09.2.5 Engine Acceptance & Integration

**Status** — Implementation and acceptance verification complete; awaiting code review and user acceptance. Engine Foundation is not finally accepted.

The approved Engine prototype remained the visual reference. The acceptance captures use a disposable database with the real managed Stockfish 19 installation, actual benchmark history, current host measurements and real UCI diagnostics. The production sidebar is preserved. Full-page and viewport captures are stored in `../chess-forge-audit/09.2.5/`; prototype viewport captures are copied from the approved 09.2.4 comparison.

| Viewport | Prototype | Production | Document width |
| --- | --- | --- | ---: |
| 1440 × 900 | [Prototype](../../chess-forge-audit/09.2.5/prototype-1440x900-viewport.png) | [Production](../../chess-forge-audit/09.2.5/production-1440x900-viewport.png) | 1440 px |
| 1280 × 720 | [Prototype](../../chess-forge-audit/09.2.5/prototype-1280x720-viewport.png) | [Production](../../chess-forge-audit/09.2.5/production-1280x720-viewport.png) | 1280 px |
| 390 × 844 | [Prototype](../../chess-forge-audit/09.2.5/prototype-390x844-viewport.png) | [Production](../../chess-forge-audit/09.2.5/production-390x844-viewport.png) | 390 px |
| 320 × 800 | [Prototype](../../chess-forge-audit/09.2.5/prototype-320x800-viewport.png) | [Production](../../chess-forge-audit/09.2.5/production-320x800-viewport.png) | 320 px |

The Chromium checks recorded a matching document and viewport width at all four sizes, the Engine tab selected, and no JavaScript page errors. A supplemental 1440 × 900 capture shows the actual bounded Stockfish variation in Advanced diagnostics. Keyboard acceptance moved focus from Game Sources to Engine with ArrowRight and verified Escape restored focus to the profile action. The 09.2.4 zero-violation axe-core result remains the latest automated WCAG scan; Stage 09.2.5 did not repeat it, and full assistive-technology review remains open. See the [checks.json evidence](../../chess-forge-audit/09.2.5/checks.json) and [technical acceptance report](ENGINE_FOUNDATION_ACCEPTANCE.md).
