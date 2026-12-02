# Gamification Design

## Status and Scope — Approved

Stage **04 — Gamification Design** is completed. This document records approved rules and functional concepts, illustrative achievement proposals, and unresolved details. Stage **05 — Game Analyzer Design** is completed; see [Game Analyzer Design](GAME_ANALYZER.md). Stage **06 — Skill Tree Design** is completed; see [Skill Tree Design](SKILL_TREE.md). Stage **07 — Technical Architecture** is completed. The next stage is **08 — MVP Implementation**, requiring a separate explicit instruction. Approved stack and release boundaries are in [Architecture](ARCHITECTURE.md) and [MVP](MVP.md).

Stage 07 approves MVP 0.1 and technology in MVP.md and ARCHITECTURE.md. Only streak behavior is included from this design in 0.1; XP, levels, achievements, and challenges are explicitly excluded. Later detailed delivery boundaries remain Proposed/TBD in the [release plan](ROADMAP.md#release-plan--approved-direction). No implementation is authorized by this document. Preserve the approved [UX/UI design](UX_UI.md) and [Training Planner design](TRAINING_PLANNER.md).

## Core Principles — Approved

- Gamification supports consistency and meaningful training.
- Gamification levels and XP are independent of chess rating and demonstrated competence.
- Do not reward meaningless activity.
- Do not require additional training time.
- Preserve all five principles in [Vision](VISION.md#overarching-product-principles--approved): Zero Decision Fatigue, Consistency Over Intensity, Evidence-Based Training, Mastery Over XP, and Own Your Data.
- Retain user-defined availability, optional campaigns, and the separation between training activity and demonstrated mastery.

## Streak System — Approved

| Event | Streak effect |
| --- | --- |
| Completed training session | +1 training day |
| Partial completion of at least 50% | Preserve streak without incrementing |
| Partial completion below 50% | Break streak |
| Missed training | Break streak |
| Scheduled rest day | Preserve streak |
| Scheduled vacation | Preserve streak |
| Additional completed training on a rest day | +1 training day |
| Session rescheduled within the same week | Preserve streak upon completion |

- No purchasable or unlockable streak freezes.
- Losing a streak does not reset XP, levels, or achievements.
- Weekend use remains optional under the approved product principles.

Detailed rescheduling edge cases, daily aggregation, and completion-percentage calculation remain **TBD**. Session statuses and calendar activity states remain distinct; their detailed mapping is also **TBD**. These rules do not introduce new session statuses or calendar states.

## Consistency Metrics — Approved

- Current Streak.
- Longest Streak.
- Weekly Completion.
- Monthly Consistency.
- Perfect Weeks.
- Total Training Time.
- Lifetime Sessions.

Monthly Consistency measures completed scheduled sessions relative to scheduled sessions. Detailed aggregation and remaining metric definitions are **TBD**. Training-time statistics retain the approved exclusion of paused time; time spent training does not demonstrate mastery.

## Experience Points — Approved

| Activity | XP |
| --- | ---: |
| 100% daily plan completion | 100 |
| 75% completion | 75 |
| 50% completion | 50 |
| 25% completion | 25 |
| Full weekly plan completion | +100 |
| Achievement or milestone | +50–500 |
| Ordinary competitive games | 0 |
| Rest | 0 |

- Daily XP is proportional to plan completion.
- XP persists across campaigns.
- Do not award extra XP for artificially extending sessions.
- Historical corrections trigger XP recalculation.
- Prevent duplicate rewards for the same event.
- Losing a streak does not remove earned XP.

Completion-percentage calculation, detailed reward deduplication, and historical correction rules remain **TBD**. Recalculation following a history correction is distinct from losing XP because a streak ended. Reward interactions with challenges, weekly bonuses, and achievements remain **TBD**; no stacking rule is established here.

## Levels — Approved Concept

- Lifetime XP determines gamification level.
- XP requirements increase progressively.
- Do not reset levels between campaigns.
- Display the current level, lifetime XP, and progress toward the next level.
- Levels do not represent actual chess competence or official chess titles.

The exact progression formula and rank names remain **TBD**.

## Achievements — Approved Concept

Categories:

- Consistency.
- Dedication.
- Chess Mastery.
- Campaign.

Rules:

- Unlock automatically based on recorded evidence.
- Support one-time and multi-tier achievements.
- Award additional XP.
- Persist across campaigns.
- Support personalized milestones.
- Require verified competence for mastery achievements.
- Keep the achievement catalogue extensible.

### Illustrative Achievement Catalogue — Proposed

These are examples from the approved design brief. Their names and thresholds are illustrative, not the final catalogue or fixed requirements.

| Example | Illustrative condition |
| --- | --- |
| First Steps | Complete 5 sessions. |
| Iron Discipline | Achieve a 20-day streak. |
| Perfect Month | Complete the monthly plan. |
| The Blacksmith | Complete 50 hours of training. |
| Endgame Specialist | Demonstrate mastery of 25 endgame positions. |
| Battle Tested | Participate in an over-the-board tournament. |
| Mission Accomplished | Achieve a campaign goal. |

The exact achievement catalogue, thresholds, and rewards remain **TBD**. [Skill Tree Design](SKILL_TREE.md) approves mastery-level meanings and four assessment methods; competency-specific passing thresholds, evidence weighting, and downgrade criteria remain **TBD**. A time-based dedication achievement is not evidence of chess mastery. An illustrative tournament achievement does not change the rule that ordinary competitive games earn 0 XP.

## Challenges — Approved

Challenge types and approved initial rewards:

| Challenge | XP |
| --- | ---: |
| Weekly Challenge | 100 |
| Skill Challenge | 150 |
| Focus Challenge | 200 |
| Monthly Challenge | 300 |
| Boss Battle | 500 |

- Challenges are optional and personalized.
- Allow at most three simultaneously active challenges.
- Track progress automatically.
- Do not penalize unsuccessful challenges.
- Prefer completion within the existing training budget; additional training time must not be mandatory.
- Do not reward excessive game volume or artificially easy exercises.
- Tournaments may serve as campaign Boss Battles.

Detailed challenge eligibility, completion criteria, and interactions with overlapping weekly or achievement rewards remain **TBD**. The approved reward table does not finalize challenge definitions or authorize duplicate rewards for the same event.

## Excluded Mechanics — Approved

- Virtual currencies.
- Virtual shops.
- Social leaderboards.
- Randomized rewards.
- Paid streak protection.

## Open Decisions — TBD

- Exact XP progression formula and gamification rank names.
- Final achievement catalogue, thresholds, and rewards.
- Detailed challenge definitions, eligibility, and completion criteria.
- Completion-percentage calculation.
- Detailed consistency metric definitions and aggregation.
- Calendar state aggregation, session/calendar mapping, and rescheduling edge cases.
- Reward deduplication, reward overlap, and historical correction rules.
- Competency-specific verification thresholds, evidence weighting, and downgrade criteria within the Approved Skill Tree assessment model.
- Later detailed release assignments; MVP 0.1 boundaries are Approved in MVP.md.

These open details do not reopen the approved event effects, reward values, persistence rules, or excluded mechanics. No implementation or technology choice is authorized by this document.
