---
name: bro-visual-review
description: "Editorial and visual quality pass for unpolar-performance: applies the bro-model skill (plain human Polish without jargon walls or lost engineering depth), verifies monochrome ink-on-paper SVG diagrams for web and A4 PDF print, and runs an independent pre-push review. Run as the final stage of refresh-limits and sync-engine-architecture, or standalone when redesigning pages and diagrams."
---

# Polish clarity (`bro-model`) and monochrome SVG review

Goal: ensure every page and diagram in `unpolar-performance` is effortless for a
visual learner to grasp in correct, natural Polish — **without** dumbing down
the underlying ML, systems, or Rust/Apple-Silicon architecture.

## References (load as needed)

- Polish editorial rubric & 5-point checklist: [references/bro-pass.md](references/bro-pass.md)
- Monochrome SVG visual grammar & A4 rules: [references/svg-spec.md](references/svg-spec.md)

## Steps

1. **Stage 1 — Factual parity check (before simplifying).**
   - Verify every number, unit (`MiB` vs `MB`, `ms`), status tag
     (`zmierzone` / `decyzja` / `założenie`), and architectural claim against
     `unpolar-inference` and `unpolar-architecture`.
   - Simplification must NEVER invent numbers, drop caveats, or change a
     `założenie` into `zmierzone`.

2. **Stage 2 — `bro-model` plain-Polish editorial pass.**
   - Use the `bro-model` skill (`disable-model-invocation: false`) on every
     dense or newly drafted technical section to strip jargon walls, nested
     parentheses, and code-identifier dumps.
   - Refine the output against [references/bro-pass.md](references/bro-pass.md):
     - **3-step flow:** *O co chodzi po ludzku* (intuition first) -> *Jak to
       działa wizualnie* (SVG + takeaway `<figcaption>`) -> *Dlaczego tak, a nie
       inaczej* (constraints, tradeoffs, headroom, gate/fail-open, sources).
     - Keep earned technical terms (`KV cache`, `mmap`, `prefill`, `Roofline`,
       `Statyczna Arena`, `TCB`, `Jetsam`) — attach them *after* the intuition.
     - Target 15–22 words/sentence, active voice, natural Polish grammar and
       typographic spacing (`&#8239;` thousands/unit separator, decimal comma).
     - Keep `.box` summaries short and scannable (max 3–5 bullets, `<= 45` words
       per `<li>`, `<= 95` words per `<p>`).
     - Move raw `snake_case` field names and ADR/gate lists out of narrative
       sentences into compact tables or `<p class="sources">`.

3. **Stage 3 — Monochrome SVG visual audit.**
   - Inspect every new or changed `src/diagrams/<id>.svg` against
     [references/svg-spec.md](references/svg-spec.md):
     - Strictly monochrome *ink on paper* palette (`#1c1b19`, `#6f6b64`,
       `#a9a49b`, `#e4e1da`, `#f6f5f2`, `#ffffff`) — zero colour encoding.
     - `viewBox="0 0 700 H"` with `H <= 440` (fits half an A4 page cleanly).
     - Safe margins `x in [20, 680]`, font `>= 10.5px`, `<= 75` words target
       (`<= 95` hard cap), legend bar when `>= 2` fill/line styles are used.
     - Accessibility: `role="img"`, `aria-labelledby`, Polish `<title>` and
       `<desc>`, and a takeaway `<figcaption>` in `data/diagrams.json`.
   - Ask the visual-learner check: *does any long paragraph still describe a
     memory layout, process boundary, pipeline, timeline, or comparison that
     would be 5x clearer as a diagram?* If yes, turn it into an SVG.

4. **Stage 4 — Automated checks and independent fresh-session review.**
   - Run `make build && make check` (must pass all unit tests, report check,
     build freshness, SVG linter, and readability checks).
   - Before pushing substantial narrative or diagram edits, run an independent
     pre-push review in a **fresh read-only session** via
     `../unpolar-architecture/.agents/skills/implement-next-r1-ticket/scripts/run_claude_review.py`
     (automatic fallback chain: `codex review` -> `claude` -> `agy`, with no
     prior implementation context) checking: (a) Polish naturalness and
     `bro-model` clarity, (b) zero factual drift vs `unpolar-inference` /
     `unpolar-architecture`, (c) SVG legibility and zero text collisions.
   - Fix confirmed findings, re-run `make build && make check`, commit, and
     re-review via `run_claude_review.py` before pushing.

## Acceptance criteria

- Every edited section passed the `bro-model` pass and the 5-point checklist in
  `references/bro-pass.md`.
- Every new/updated conceptual SVG complies with `references/svg-spec.md` and
  passes `scripts/check_site.py`.
- `make build && make check` is green and independent review left no open
  findings.
