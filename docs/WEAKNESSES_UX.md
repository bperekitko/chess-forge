# Stage 09.6.4 — Weaknesses UX Mockup

## Status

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

## Approved main dashboard UX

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

Open **Analysis → Weaknesses**. Choose a compatible game group using the shared
Performance filters. Refresh registers an explicit filtered scope and retrieves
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

**Proposed** — Accept the following interaction deviations during user review.

- Hypothesis details use a URL-addressable page within Analysis. The approved
  prototype illustrates a dialog. Priorities are also accessible from a
  dedicated tab.
- Protocol and measurement editing share one form derived from the existing
  backend schemas. Frozen rosters and historical review records are shown in
  expandable panels. Complex review references can be entered as JSON and game
  samples use the existing IDs and revisions. The dedicated roster picker and
  pre-submission outcome preview illustrated in the mockups are pending.
- Skill Profile presents available coverage and qualitative limitations.
  No categorical scores, inferred mastery or calibrated rank are available.
- Priority history and intervention history are accessed per hypothesis.
  Scope snapshot history shows timestamps and IDs, with the current snapshot's
  provenance and change feed. Historical snapshots do not have a dedicated
  comparison view.

**TBD** — Authoring free-form hypotheses and revising objective candidates from
changed or contradictory evidence through the dashboard are pending. The
dashboard preserves and exposes stored alternate explanations and revision
history. Methodology questions in the [specification](WEAKNESS_SPECIFICATION.md)
remain open.
