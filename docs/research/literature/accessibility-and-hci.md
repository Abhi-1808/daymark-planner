# Literature review: human-computer interaction and accessibility

## Research problem

Make the planner usable by keyboard, touch, screen reader and reduced-motion
users, and keep planning effort low.

## Standards and guidance

- **WCAG 2.2** (W3C) — §2.1.1 Keyboard, §2.4.7 Focus Visible, §2.4.11 Focus Not
  Obscured · https://www.w3.org/TR/WCAG22/
- **GOV.UK Service Manual** — user research and measuring success (official
  guidance).
- **ADHD time-perception review** (PMC) — proportional timelines and countdowns.

## Findings

- Keyboard operation and visible focus are minimum accessibility requirements;
  a mouse-only planner excludes users.
- Reducing cognitive load (single clear next action, proportional time display)
  is the design principle behind visual timeboxing.

## Contrasting approaches

| Approach | Accessibility | Cognitive load | Fit |
| --- | --- | --- | --- |
| Dense list / text-only | high if semantic | high | weak for time blindness |
| Proportional timeline + time-left | needs keyboard support | lower | **Daymark's direction** |
| Countdown / focus mode | good | lowest once started | not built |
| Mouse-only drag interaction | poor | medium | rejected |

## Limitations of the evidence

- WCAG 2.2 is a **standard**, not a usability study; it sets minimum criteria.
- The ADHD time-perception findings are a review, not a Daymark trial; no
  usability or time-saving effect has been measured for Daymark.

## Alternative approaches considered

- Dense text list — weaker for time blindness.
- Drag-only timeboxing — rejected (excludes keyboard users).
- Dedicated focus mode — **research-informed proposal**, not built.

## Relevance to Daymark

- Daymark supports keyboard operation, focus-visible styling, a contrast-checked
  palette and a low-distraction layout; the browser smoke exercises
  keyboard/touch and responsive widths (390–1366 px).
- No formal WCAG audit has been run — **incompletely verified**.

## Existing implementation

| Item | File | Status |
| --- | --- | --- |
| Keyboard operation, responsive layouts | `frontend/src/*` | Implemented; smoke-tested |
| Focus-visible styling | `frontend/src/styles.css` | Implemented |
| Full WCAG 2.2 audit | — | Not done |
| Screen-reader audit | — | Not done |

## Open questions

- Run an automated accessibility check (axe) and a manual keyboard journey.
- Does the proportional timeline measurably reduce planning time (pilot)?
