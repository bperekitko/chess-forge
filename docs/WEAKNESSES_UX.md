# Weaknesses UX

## Stage 09.6.4 — Historical mockup approval

**Approved** — The user authorized 09.6.4 and confirmed that
`ChessForge_Weaknesses_Mockup_v1.html` in the sibling `chess-forge-mockups`
repository is the approved main dashboard mockup referenced as
`ChessForge_Weaknesses_09.6.4_v1.html` in the approval request. The HTML is a
design reference for layout, typography, colors, spacing and hierarchy.
The sample counts, labels and cohort selections illustrate the layout.

**Approved** — Stage 09.6.4 is complete. The four detailed designs are
`ChessForge_Weaknesses_09.6.4_Hypothesis_v1.html`,
`ChessForge_Weaknesses_09.6.4_Validation_v1.html`,
`ChessForge_Weaknesses_09.6.4_Priorities_v1.html`, and
`ChessForge_Weaknesses_09.6.4_Effectiveness_v1.html`. The user authorized
Stage 09.6.5 separately. See the [roadmap](ROADMAP.md#stage-096-breakdown--approved-sequence).

### Original dashboard design

| View | Approved design |
| --- | --- |
| Overview | Put active training priorities first, with a global zero-to-three count and an empty state that leads to review candidates. Follow with compact source-game, conversion failure and missed-mate summaries, evidence requiring review, and a link to training effectiveness. |
| Hypotheses | Present review candidates and confirmed training needs in separate sections. Give each candidate a scannable evidence summary and a way to inspect its details. |
| Skill Profile | Present evidence coverage by skill area. Coverage can show board observations, descriptive evidence, or a need for qualitative review. Keep mastery, rating and XP independent. |
| Effectiveness | Show practice improvement and real-game transfer separately. Use explicit empty states until the corresponding review evidence is available. |

The header shows the observation scope. The four views share the same visual
hierarchy, with subdued supporting text, clear status labels and compact
panels. Apply the mockup within the existing application shell using shared
components and design tokens.

The [approved methodology](WEAKNESS_SPECIFICATION.md#evidence-based-training-hypotheses--approved-methodology)
governs the meaning of each view. Conversion failure is a descriptive finding
that can prompt review. Missed mate in one and allowing avoidable mate in one
are exact board observations eligible for objective candidates. Confirmed
training needs require supported independent validation and user verification.
Calculation and strategy also require qualitative verification. Active priority
requires explicit user approval independently of diagnostic confidence and
intervention effectiveness.

## Stage 09.6.5 dashboard implementation

In the previous dashboard, users chose a compatible game group in
**Analysis → Weaknesses** using the shared Performance filters. Refresh
registered an explicit filtered scope and retrieved
its persisted snapshot. The background worker continues to refresh tracked
scopes. Existing snapshots supply counts, eligible populations, coverage and
objective candidates. Global approved priorities remain visible independently of
observation filters. Evidence links carry the persisted run and ply when
available and the Game Viewer breadcrumb restores the Weaknesses URL.

Validation freezes a protocol and sample roster before recording a review.
Supported, current validation can be explicitly promoted to a confirmed
hypothesis revision. Priority proposals and their separate approval or rejection
use the store's revision and global generation checks. Intervention reviews
display practice and real-game transfer findings separately.

### Review workflow

- **Overview.** The global approved-priority count precedes scoped evidence.
  Compare two persisted snapshots of the same scope in date order. The
  comparison uses the refresh worker's objective finding classifications and
  separately reports current stale and unavailable sources for both snapshots.
- **Hypotheses.** Open a URL-addressable evidence dialog or create a free-form
  hypothesis. Search and select a local game and move, describe the evidence,
  and assign it to support or counterevidence. Link existing hypotheses as
  competing explanations. Saving edits adds a revision with explicitly retained
  evidence. Objective candidates can import the latest factual basis when
  creating or revising a hypothesis. The writer checks the expected revision and
  source freshness before committing. Confirmation still requires a separate
  supported validation.
- **Diagnostic validation.** Declare the criterion, sample cohort and exposure.
  Pick stored game positions or supply a standalone position. Check roster
  integrity to see known overlaps, formative or practice exposure, availability
  and verified-position coverage. Freeze the roster, record measurements against
  the frozen positions, then preview the outcome. Preview and recording call
  the same assessment function. Preview leaves the protocol pending and cannot
  confirm a hypothesis. Recording recalculates inside the existing write transaction.
- **Priorities.** Review active slots globally. Review proposals, their
  supporting basis and decisions within a hypothesis. Activation, modification
  and retirement require a separate approval. The existing store enforces
  freshness, concurrency and the three-slot cap.
- **Effectiveness.** Record the approved intervention and its baseline, then
  record follow-up samples and measurements. The review shows practice and
  real-game transfer separately and retains each revision's historical reviews.

### Remaining deviations and limitations

**Proposed** — The validated forms share an implementation derived from the
existing API schemas and use expandable sections in the Analysis workspace.
The validation and intervention mockups illustrate a wizard with discrete
navigation steps. A single form freezes the definition and roster together
before measurement entry. Complex provenance remains available in expandable
details.

**TBD** — Snapshot comparison classifies objective mate findings and reports
aggregate metric changes and source freshness. Within a hypothesis, the
reconciliation view shows linked descriptive observations. Scope history does
not infer contradiction for descriptive aggregates. Roster checks detect the
overlap defined in the existing methodology. Independence also depends on the
reviewer's declared exposure and comparable sample selection. Standalone
positions use standard FEN. Methodology questions in the
[specification](WEAKNESS_SPECIFICATION.md) remain open.

## Stage 09.6.6 — Adaptive Weaknesses UX

The user initially approved the organizer-first direction in `ChessForge_Weaknesses_Adaptive_UX_v3.html`
in the sibling mockups repository. Follow the [mandatory UX standard](UX_PRINCIPLES.md).
The user subsequently rejected the implemented 09.6.6 UX. Final acceptance is withheld and further Weaknesses development is suspended. The implementation and earlier accepted functionality remain available. The following contract records the historical implementation direction.

| Level | Default experience |
| --- | --- |
| Overview | Show the current training focus in one primary panel and at most one related section. Suggest the next step from current stored reviews, active priorities, hypotheses and observations. |
| Insights | Interpret current observations in plain language, show known opportunity counts and link representative positions to the existing Game Viewer. Reveal conversion, skill coverage, hypotheses and scope history on demand. |
| Adaptive Card | Keep status, what we know, what remains open and the next step in the same order as the evidence changes. Open existing diagnostic forms, priority decisions and effectiveness reviews when relevant. |

Weaknesses uses the compatible cohort selected by Performance and carries the
selected engine profile and attained depth into evidence preparation where
needed. Optional filters can override the group and date scope. The background
worker refreshes tracked snapshots, and the dashboard checks for updates while
visible. Navigation carries the resolved scope and selected finding or
hypothesis so Game Viewer return and review links can restore context.

A frozen diagnostic protocol with current evidence can be resumed from the
training focus. A probable hypothesis can open the experimental intervention
form while diagnosis is unresolved, subject to the same current-evidence and
explicit approval checks as before. Practice outcomes and real-game transfer
retain separate reviews. Priority approval and diagnostic confirmation remain
explicit, separate decisions.

### Conversion discrepancy and coverage

The former Overview displayed the raw error count even with zero known
outcomes. A cohort-only snapshot cannot select a compatible analysis profile
when several exist. A time-only analysis also needs an attained depth. Both
cases can leave conversion evidence unknown even when analyzed games exist.
A controlled regression test reproduces the ambiguous-profile case and verifies
that an explicit compatible profile restores the measured denominator.

Insights shows the current snapshot's failed conversions and known qualifying
games, unknown advantage triggers and unknown results. It also shows the
time and administrative ending sensitivity when its denominator is available.
A zero count requires known opportunities. The
[frozen validation report](WEAKNESS_VALIDATION_REPORT.md) used specific historical
cohorts and remains a separate reference. The earlier live discrepancy cannot be
attributed to one cause without the original cohort, profile, depth and input
revisions. Historical values are never used as a fallback.

### Review limits

Frozen protocols and interventions resume from persisted records. Unsubmitted
measurements and personal observation drafts are temporary. Preparing a review
reuses current evidence and the existing position picker. Independent diagnostic
samples still require user selection and roster integrity checks. Detailed forms
retain the structured controls introduced in 09.6.5.
