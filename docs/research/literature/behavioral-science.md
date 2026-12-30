# Literature review: behavioral science, motivation and habit formation

## Research problem

Sustain student use of a planner across weeks without manipulating or
punishing users.

## Existing literature

- **Self-Determination Theory** — Ryan & Deci (2000), American Psychologist
  55(1), 68–78, DOI [10.1037/0003-066X.55.1.68](https://doi.org/10.1037/0003-066X.55.1.68).
  Autonomous motivation is sustained by autonomy, competence and relatedness.
- **Habit formation** — Lally et al. (2010), European Journal of Social
  Psychology 40(6), 998–1009, DOI [10.1002/ejsp.674](https://doi.org/10.1002/ejsp.674).
  Median automaticity ~66 days (range 18–254); missing one day did not derail
  formation.
- **Time perception in adult ADHD** — PMC review: proportional visual
  timelines and active countdowns help time blindness.
- **Industry notes** — over-justification, complexity creep and the plateau
  problem are documented risks of gamification (Goals and Progress; indicative).

## Findings

- Reward mechanics work only when they support autonomy, competence and
  relatedness; controlling/punitive schemes erode intrinsic motivation.
- Streaks should be forgiving (a missed day is buffered) and progress
  difficulty-weighted, not flat.

## Contrasting approaches

| Approach | Mechanism | Risk | Evidence alignment |
| --- | --- | --- | --- |
| Punitive streak loss | loss aversion | burnout, over-justification | contradicts SDT |
| Flat points/rewards | extrinsic reward | plateau, complexity creep | weak |
| Forgiving, difficulty-weighted progress | competence signal | low | aligns with SDT + Lally |
| No reward mechanics | rely on usefulness | no pull to return | safe default (Daymark today) |

## Alternative approaches considered

- Punitive streaks — **rejected** (erodes intrinsic motivation).
- Flat XP — **rejected** as a first design (plateau/complexity).
- Forgiving streak / difficulty-weighted progress — **research-informed
  proposal**, not built.

## Relevance to Daymark

- Daymark's proportional **Today timeline** and **time-left** display align
  with the ADHD time-perception findings.
- Daymark has **no reward/XP/streak system** today. If one is added, the
  evidence points to forgiving streaks and difficulty weighting, and away
  from punitive loss.

## Existing implementation

| Item | File | Status |
| --- | --- | --- |
| Visual timeboxing, time-left display | `frontend/src/today.jsx` | Implemented (`frontend/src/today.jsx`) |
| Reward / habit loop | — | **Research-informed proposal** (not built) |
| Forgiving-streak design | — | **Research-informed proposal** |

## Limitations

The psychology literature is peer-reviewed but was **not** applied in a
Daymark-specific experiment. No claim of behavior change is made.

## Open question

Would a forgiving, difficulty-weighted progress signal increase repeat use
without over-justification? Test in the [pilot study](../product-research/pilot-study-design.md).
