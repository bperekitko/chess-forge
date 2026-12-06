# ChessForge Design System

## Dark Forge — Premium Minimalism — Approved

Stage 08.8.2 defines the visual standard for ChessForge. Give today's training the strongest visual hierarchy and use subtle decorative artwork. Use the sibling `../chess-forge-mockups/` directory as a visual reference for composition, hierarchy and atmosphere. Follow the [UX specification](UX_UI.md), [MVP scope](MVP.md) and [product principles](VISION.md#overarching-product-principles--approved) for behavior.

### Color

| Token | Value |
| --- | --- |
| Background | `#101114` |
| Surface | `#191B20` |
| Border | `#303238` |
| Primary gold | `#C5A059` |
| Primary text | `#E8E8EC` |
| Secondary text | `#969BA5` |

| Training state | Value |
| --- | --- |
| Completed | `#459568` |
| Partial | `#C69442` |
| Missed | `#C45454` |
| Planned | `#527FBE` |
| Rest | `#555963` |

Use gold for primary actions. Pair training-state colors with a label or distinguishable symbol and an accessible name wherever the state conveys meaning. Verify contrast on the rendered surface, particularly for state text, control boundaries, focus indicators and artwork overlays. Use a readable text token alongside a state swatch where needed.

### Typography

Use Inter.

| Role | Size | Weight |
| --- | --- | --- |
| Page title | 28–32 px | Semibold |
| Section title | 18–20 px | Semibold |
| Body | 14–16 px | |
| Secondary information | 12–13 px | |

### Components

- Use the 4, 8, 12, 16, 24, 32 and 48 px spacing scale.
- Use a 12 px card radius and an 8 px button radius.
- Use a 40–44 px button height.
- Use Lucide icons with consistent stroke width.
- Use 150–200 ms functional transitions and respect reduced-motion preferences.
- Keep decorative artwork subordinate to labels, actions and training content.
- Preserve offline access when delivering typography and icons.

### Accessibility

Meet WCAG 2.2 AA across supported workflows. Verify text and non-text contrast, keyboard access, focus order and visibility, responsive reflow, touch targets, accessible names, form errors and status announcements. The [W3C recommendation](https://www.w3.org/TR/2024/REC-WCAG22-20241212/) defines the applicable criteria.

### Calendar annual heatmap — Approved

The interactive Calendar follows `CalendarPrototype.html`. Flow chronological Monday-start week columns into horizontal bands using the available card width. Balance the bands and keep square date targets at least 32 px wide and tall, with visible swatches inset to 85%. Use the same five training states and use 83% swatch opacity on the card surface. The annual Calendar treatment uses `#56866A` for Completed, `#B99A58` for Partial and `#A7615D` for Missed. Planned and Rest use the base state tokens. The legend uses the corresponding swatches.

State icons supplement color. A gold selection frame, an inner current-date outline and a separate keyboard focus outline can appear together. The annual Calendar has one sequential date tab stop. Up and Down move a day. Left and Right move a week. The Calendar treatment applies to the interactive year view. Overview retains its compact activity display.
