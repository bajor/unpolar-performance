---
name: refresh-limits
description: "Bring the unpolar-performance page up to date with the unpolar architecture: re-read the limits, measurements and experiments that changed since the commit in data/meta.json, update the pages and charts, rebuild, check and publish. Use when the architecture changed a cap, budget, measurement, experiment or decision, or when the owner asks to refresh or extend the limits page."
---

# Refresh the limits page

Goal: every number on the page equals its source in
`github.com/bajor/unpolar-architecture` at one named commit (linked via
`https://github.com/bajor/unpolar-architecture/blob/main/...`), and every page
explains where the limit sits, why, what was measured, and what could be
optimized — in **clear, readable Polish that uses accurate ML and systems
terminology where it makes sense** ([AGENTS.md](../../../AGENTS.md) rules 1 to 4
and [Editorial style](../../../AGENTS.md#editorial-style-clarity-and-architecture-consistency)).

## Steps

1. **Find what changed.** Actor: agent, Git. In a checkout of the
   architecture repository, run
   `git log --stat <source_commit from data/meta.json>..origin/main -- docs`.
   The sources this page reads are: `docs/29-device-performance.md`,
   `docs/30-inference-placement.md`, `docs/33-r1-experiments.md`,
   `docs/measurements/`, `docs/specs/budgets.example.yaml`,
   `docs/specs/memory-ledger.example.yaml`, `docs/18-risks-and-unknowns.md`,
   `docs/31-privacy-consent-and-legal-notices.md` (31.2), `docs/08-ml-architecture.md`
   (8.10), `docs/34-inference-optimization.md`, `docs/optimization-delivery/`
   and the ADRs. Expected result: the list of changed facts. Nothing
   changed: stop.
2. **Update the facts clearly and consistently with the architecture.** Actor:
   agent. Change the numbers in `data/charts.json` and the text in
   `src/*.html`. Each number keeps its source link and tag; a new limit gets a
   section in the order of rule 4. A new measurement updates the experiment
   table on `src/eksperymenty.html`.
   **Mandatory editorial rules ([AGENTS.md](../../../AGENTS.md#editorial-style-clarity-and-architecture-consistency)):**
   - Never copy terse ADR prose or acronym chains (`ADR-xxxx`, `PERF-xx`,
     `TCB-01`, `FORM-02`, `FV-01–FV-03`) verbatim into narrative sentences.
     Explain what problem the change solves, how it works in practice, its
     trade-off, and what it does *not* solve in clear Polish, placing
     ADR/gate/card links cleanly at the end of the paragraph, in a table
     column, or in `<p class="sources">`.
   - Keep real ML and systems terms where they earn their place (no forced
     cross-domain analogies), and explain any non-obvious term briefly on first
     use or link it to `slownik.html` / its dedicated section.
   - Keep `.box` summaries (`W skrócie` / `Co to jest`) short and scannable
     (3–5 short sentences or bullets, max 95 words per `<p>`) — never bolt
     another ADR clause onto an already long paragraph.
   - Use a compact comparison table for qualitative choices or risk-to-shield
     mappings, and a black-and-white inline SVG chart (`data/charts.json`) for
     numeric comparisons or memory splits instead of a wall of text.
   Failure: two architecture files disagree; show both on the page with their
   sources and tell the owner, never pick one silently. When an optimization
   card changed its week or got a measurement record, update
   `data/plan.json` or `data/progress.json` too, and run `make pdf` after a
   plan change.
3. **Readability pass, rebuild, and check.** Actor: agent. Re-read every edited
   paragraph for clarity and consistency with `unpolar-architecture`: target
   ~20–25 words per sentence (split sentences over ~25 words), explain
   unfamiliar terms briefly in context, and move dense ID lists into links or
   tables. Then run `make build`, then `make check`.
   Expected result: `ok` from the tests, the freshness check and the site
   check. Open the changed pages in a browser and look at every changed chart:
   no label cut at the edge, no label over another.
4. **Record the source and publish via Entire Trail (`ADR-0070`).** From a
   fresh branch off `origin/main`, set `as_of` (UTC date) and `source_commit`
   (short SHA of merged `github.com/bajor/unpolar-architecture` `main`) in
   `data/meta.json`, rebuild (`make build && make check`), commit with a
   subject that names what changed, publish with `entire trail create`
   (`--project gh/bajor`), pass CI (independent review runs before the push
   in a fresh subagent; none after it; never `claude -p` or `agy -p`),
   verify merge gates (`entire trail merge --dry-run --json`), and merge to
   `main` (`entire trail merge --json`). GitHub Actions publishes the site on
   `main`.
5. **Confirm.** `gh run watch` on the `main` merge's `Check and publish`
   workflow run ends green, and
   <https://bajor.github.io/unpolar-performance/> shows the new `stan na`
   date.

## Acceptance criteria

- `make check` passes on the pushed commit, and the deploy run is green.
- Every number changed in this run links its source at `source_commit`.
- No page states something the architecture at `source_commit` contradicts.
- Every added or edited explanation follows `AGENTS.md` Editorial style:
  clear, readable Polish using accurate ML/systems terms where helpful (defined
  briefly on first use or linked to `slownik.html`), short `.box` summaries,
  and no walls of raw ADR/gate jargon.
