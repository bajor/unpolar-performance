# unpolar-performance

Where the limits of unpolar R1 sit, what causes them, what was measured
against them and what could be optimized: memory on iPhone, iPad and Mac, the
model file, the context and the storage window, the time per item and the
redaction budget. In Polish, with charts.

It also holds the performance reports the R1 repositories write before
each push, under [reports/](reports/README.md), listed at
<https://bajor.github.io/unpolar-performance/raporty.html>.

Published at <https://bajor.github.io/unpolar-performance/>. The facts come
from the unpolar architecture (`et/unpolar/unpolar-architecture` on Entire);
this page explains them and never overrides them.

## Working on it

- `make build` writes `site/` from `src/` and `data/`.
- `make check` runs the tests, fails when `site/` is stale and checks every
  link, source and caption. `make hooks` runs it before each commit.
- Rules for agents: [AGENTS.md](AGENTS.md). Refreshing after an architecture
  change: [refresh-limits](.agents/skills/refresh-limits/SKILL.md).

Python 3.12 or later, standard library only.
