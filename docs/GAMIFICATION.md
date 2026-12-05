# Gamification Design

## Status and Scope — Approved

Stage **04 — Gamification Design** is completed. This document records approved rules and functional concepts, illustrative achievement proposals, and unresolved details. Stage **05 — Game Analyzer Design** is completed; see [Game Analyzer Design](GAME_ANALYZER.md). Stage **06 — Skill Tree Design** is completed; see [Skill Tree Design](SKILL_TREE.md). See the [roadmap](ROADMAP.md) for implementation status and [MVP 0.1](MVP.md) for release scope.

Stage 07 approves MVP 0.1 and technology in MVP.md and ARCHITECTURE.md. Streak behavior and consistency metrics are included from this design in 0.1; XP, levels, achievements, and challenges are explicitly excluded. Later detailed delivery boundaries remain Proposed/TBD in the [release plan](ROADMAP.md#release-plan--approved-direction). No implementation is authorized by this document. Preserve the approved [UX/UI design](UX_UI.md) and [Training Planner design](TRAINING_PLANNER.md).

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

## Streak Aggregation and Rescheduling — Approved

Use local calendar dates and the effective [Calendar history and daily credit](TRAINING_PLANNER.md#stage-086-calendar-and-history--implemented). Each completed date adds one, including additional completed training on a day without a published mission. A finished partial date preserves the series when credited original exercise minutes are at least half the original session budget, including exactly 50%. A lower result or a missed date resets it. Rest dates, including vacation dates with no published obligation, and unfinished today preserve the series. Future dates have no streak effect. Program and campaign changes preserve historical results.

Weeks run Monday through Sunday, including weeks spanning months or years. Follow a mission's consecutive moves from the original source to its final destination. A same-week move provisionally preserves the original date through the destination date while the same mission is still scheduled and unfinished. Completion of that mission at the destination makes the protection effective. A partial result, removal, or expiry of the destination reverses the provisional protection at the original date. A chain that leaves the original week loses protection even if it later returns. Intermediate dates add no obligations. The calendar's ordinary day rules still apply at the destination. If a failed move and a separate completed execution share the original date, apply the break first, then credit that date once.

## Consistency Metrics — Approved

| Metric | Formula |
| --- | --- |
| Current Streak | Count of credited training dates in the current uninterrupted series. |
| Longest Streak | Highest count reached by any historical series. |
| Weekly Completion | Completed published missions divided by all missions scheduled for the current Monday–Sunday week. |
| Monthly Consistency | Completed published missions divided by all missions scheduled from the first of the current month through today, inclusive. |
| Perfect Weeks | Closed Monday–Sunday weeks with at least one published mission and every mission completed. |
| Total Training Time | Sum of effective recorded active milliseconds across executions, including manual recordings and persisted time in an open session. Paused time is excluded. |
| Lifetime Sessions | Count of finished timer and manually recorded sessions, including partial sessions. |

For scheduled metrics, only a finished execution of the corresponding published mission satisfies its obligation. An effective move counts once at the final published date. If the denominator is zero, omit the percentage. Weekly credited planned minutes are capped per matching execution by its original budget and displayed against the published weekly budget. These minutes measure completion credit, while total training time measures actual recorded effort.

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

XP aggregation, detailed reward deduplication, and historical XP correction rules remain **TBD**. Recalculation following a history correction is distinct from losing XP because a streak ended. Reward interactions with challenges, weekly bonuses, and achievements remain **TBD**; no stacking rule is established here.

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
- Reward deduplication, reward overlap, and historical correction rules.
- Competency-specific verification thresholds, evidence weighting, and downgrade criteria within the Approved Skill Tree assessment model.
- Later detailed release assignments; MVP 0.1 boundaries are Approved in MVP.md.

These open details do not reopen the approved event effects, reward values, persistence rules, or excluded mechanics. No implementation or technology choice is authorized by this document.

## Bonus Mission — Approved

A completed bonus on a rest date can credit that date once. A bonus adds no credit when the date already has regular completion credit and cannot replace a missed regular obligation, including a failed original rescheduling date. Partial, skipped and cancelled bonuses never break a streak. Effective active time and finished bonus executions join the lifetime totals. Weekly Completion, Monthly Consistency, Perfect Weeks and scheduled Calendar totals continue to use regular training. Calendar shows bonus executions separately in history. A correction or reset recomputes results from the remaining effective records.
