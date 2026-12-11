# unpolar-performance

The owner's plan to the Data Science Summit AI Edition talk in June 2027,
week by week, with the measured trajectory of the inference optimization
program; and where the limits of unpolar R1 sit, what causes them, what was
measured against them and what could be optimized: memory on iPhone, iPad and
Mac, the model file, the context and the state window, and the time per item.
In Polish, with charts. The plan is also published to paste into Apple Notes
(`plan-notatki.html`) and as a one-page A4 print (`plan-a4.pdf`).

It also holds the performance reports the R1 repositories write before
each push, under [reports/](reports/README.md), listed at
<https://bajor.github.io/unpolar-performance/raporty.html>.

Published at <https://bajor.github.io/unpolar-performance/>. The facts come
from the unpolar architecture (`github.com/bajor/unpolar-architecture` on GitHub);
this page explains them and never overrides them.

## Working on it

- `make build` writes `site/` from `src/` and `data/`.
- `make pdf` prints the A4 plan with headless Chromium after the plan
  changes; set `CHROMIUM` when the browser is not on `PATH`.
- `make check` runs the tests, fails when `site/` is stale and checks every
  link, source and caption. `make hooks` runs it before each commit.
- Rules for agents: [AGENTS.md](AGENTS.md). Refreshing after an architecture
  change: [refresh-limits](.agents/skills/refresh-limits/SKILL.md).

Python 3.12 or later, standard library only.
