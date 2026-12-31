# AGENTS.md: unpolar-performance

An open architecture, inference-engine, performance, and optimization learning
companion for the owner of `unpolar`. Published by GitHub Pages at
<https://bajor.github.io/unpolar-performance/>.

This site is the owner's primary place to **understand how `unpolar` works
conceptually** — system placement, memory physics, the modular Rust/ggml engine,
formal and type-level safety, hardware bottlenecks, optimization tradeoffs, the
weekly plan for evaluating the engine through mid-2027, and the
measured trajectory (`B0 -> O15`).

## Sources of truth (dual SoT — never authoritative here)

This repository explains and visualizes facts; **it never decides anything**.
When this site and a source repository disagree, the source repository wins and
this site is fixed:

1. **`github.com/bajor/unpolar-inference`** — close-to-the-metal source of truth
   for the inference engine: Rust/Swift architecture (`docs/r2-engine-architecture.md`,
   `docs/r2-model-requirements.md`, `docs/diagrams/architecture.svg`), crate and
   target boundaries, C ABI/FFI, `.uvocab` binary format, Static Arena / TCB
   contracts (`contract/profiles.yaml`, `formal/hardware-tcb.yaml`), kernels,
   and engine benchmarks.
2. **`github.com/bajor/unpolar-architecture`** — system-wide source of truth for
   product limits, memory/latency budgets (`docs/29`, `docs/30`, `docs/34`,
   `docs/36`), ADRs, enforcement gates (`docs/20`), optimization backlog
   (`docs/optimization-delivery/`), and device measurement records
   (`docs/measurements/`).

## Rules

1. **Polish clarity with `bro-model` (human intuition first, real terms second).**
   Pages are written in natural, correct Polish with established English ML and
   systems terms (`KV cache`, `mmap`, `prefill`, `Roofline`, `Statyczna Arena`,
   `TCB`, `Jetsam`, `XPC`). Apply the `bro-model` skill
   (`disable-model-invocation: false`) and the repo-local rubric in
   [`.agents/skills/bro-visual-review/references/bro-pass.md`](.agents/skills/bro-visual-review/references/bro-pass.md)
   on every new or edited explanation. Code, commit messages, and this file stay
   in English.
2. **Every fact links its source.** Every number and architectural claim links
   its source on `https://github.com/bajor/unpolar-architecture/blob/main/<path>`
   or `https://github.com/bajor/unpolar-inference/blob/main/<path>` (plus record
   folder `M-YYYY-MM-DD` and experiment number `33.x` for measurements).
   `scripts/check_site.py` rejects any page with no such link.
3. **Every claim carries one tag:** `zmierzone` (a measurement record),
   `decyzja` (a design choice or owner decision with its ADR), or `założenie`
   (unmeasured). Ideas not adopted by the architecture are tagged `pomysł`.
4. **3-step conceptual flow on every mechanism and limit.**
   1. *O co chodzi po ludzku* — 2–4 short plain-Polish sentences explaining the
      concrete problem and cause-and-effect before introducing raw symbols or
      ADR IDs.
   2. *Jak to działa wizualnie* — a monochrome inline SVG diagram (`<!-- diagram:<id> -->`
      from `src/diagrams/<id>.svg` + `data/diagrams.json`) or numeric chart
      (`<!-- chart:<id> -->` from `data/charts.json`) with a takeaway `<figcaption>`.
   3. *Dlaczego zaprojektowaliśmy to tak, a nie inaczej* — hard platform
      constraint + measured headroom, strongest rejected alternative / trade-off,
      gate & fail-open behaviour on breach, and `<p class="sources">` links to
      close-to-the-metal sources in `unpolar-inference` and `unpolar-architecture`.
5. **Strictly monochrome ink-on-paper SVG visuals (Web + A4 PDF + Apple Pencil).**
   No colour carries meaning — only shape, stroke style, and fill patterns
   (`paper`, `wash`, `hatch`, `dots`, `ghost`).
   - **Tier A (numeric charts):** `data/charts.json` and `data/progress.json`
     rendered via `<!-- chart:<id> -->`.
   - **Tier B (conceptual diagrams):** standalone files in `src/diagrams/<id>.svg`
     registered in `data/diagrams.json` and embedded inline via
     `<!-- diagram:<id> -->`. `scripts/build.py` scopes `<defs>` IDs per
     diagram (`d-<id>-...`), enforces zero unused diagrams, and
     `scripts/check_site.py` lints XML, `viewBox="0 0 700 H"` (`H <= 440`),
     monochrome palette, accessibility (`role="img"`, `<title>`, `<desc>`), and
     anti-clipping bounds. Full spec:
     [`.agents/skills/bro-visual-review/references/svg-spec.md`](.agents/skills/bro-visual-review/references/svg-spec.md).
6. **Edit `src/` and `data/`, never `site/`.** Run `make build`, then
   `make check`. Keep Python scripts strictly on Python 3.12+ standard library
   (zero third-party `pip` dependencies).
7. **Keep pins and manifest synchronized.**
   - `data/meta.json` holds `as_of`, `source_commit` (architecture short SHA),
     and `source_commits` (full merged-`main` 40-char SHAs for
     `unpolar-architecture`, `unpolar-inference`, and sibling repos). Never pin
     unmerged feature-branch SHAs.
   - `data/sync-manifest.json` maps every conceptual page and diagram ID to its
     authoritative files in `unpolar-inference` and `unpolar-architecture`, its
     sync skill, and its last verified commits.

## Editorial style (`bro-model` + engineering depth)

1. **Intuition first, real terminology second (`bro-model` pass).** Start every
   section in clear, direct Polish without raw YAML keys, C/Rust identifiers, or
   ADR chains. Attach the real technical term once the reader holds the mental
   picture. Explain non-obvious terms on first use or link to `slownik.html`.
2. **Short active Polish sentences.** Target 15–22 words per sentence; split
   anything over ~28 words. One idea per paragraph (3–4 sentences max). Use
   natural Polish inflections (`cache'u`, `crate'a`, `handlerze`, `prefillu`),
   Polish decimal commas (`107,89`), narrow no-break space `&#8239;` for
   thousands and units (`1&#8239;024`, `124&#8239;MiB`), and binary `MiB`.
3. **Zero code/metadata dumps in prose.** Keep raw identifiers
   (`incremental_load_reservation_bytes`, `ggml_backend_sched_reserve`) in
   compact tables or `<p class="sources">`. Limit architecture/gate IDs in
   narrative sentences (max 4 enforced by `check_site.py`; target <= 2).
4. **Short scannable `.box` summaries.** At most 3–5 short sentences or bullets
   summarizing what holds *today* (enforced by `check_site.py` on both `<p>`
   and `<li>`). Separate current design from historical/rejected options.
5. **Depth means constraints, tradeoffs, and headroom — not prose length.** Show
   the physical limit, why the strongest alternative failed, and where the
   source of truth lives in `unpolar-inference` or `unpolar-architecture`.

## Skills (how this repository stays synchronized)

All workflow skills live under `.agents/skills/` (`.claude/skills` symlinks to
it):

1. **[`refresh-limits`](.agents/skills/refresh-limits/SKILL.md)** — syncs
   numeric limits, budgets, measurements, weekly plan (`data/plan.json` +
   `make pdf`), optimization progress (`data/progress.json`), and data charts
   (`data/charts.json`) from `unpolar-architecture`, `unpolar-inference`,
   `unpolar`, and `unpolar-sites`.
2. **[`sync-engine-architecture`](.agents/skills/sync-engine-architecture/SKILL.md)**
   — syncs engine design, crate/target topology, C ABI/FFI, Static Arena/TCB,
   `.uvocab`/tokenizer, model requirements, and optimization architecture from
   `unpolar-inference` (and engine ADRs in `unpolar-architecture`) into the
   deep-dive Polish pages, conceptual SVGs (`src/diagrams/*.svg`), and
   `data/sync-manifest.json`.
3. **[`bro-visual-review`](.agents/skills/bro-visual-review/SKILL.md)** — runs
   the `bro-model` plain-Polish editorial pass, verifies monochrome SVG diagram
   clarity and A4 print fit, and performs the mandatory independent pre-push
   review via `../unpolar-architecture/.agents/skills/implement-next-r1-ticket/scripts/run_claude_review.py`
   (`codex review` -> fallback `claude` -> fallback `agy`) before `make check`
   and commit.

## Plan, progress, and performance reports

- `data/plan.json` renders `plan.html`, `plan-notatki.html`, and `plan-a4.html`.
  After changing `data/plan.json`, run `make pdf` to regenerate `src/plan-a4.pdf`
  and `src/plan-a4.pdf.sha256`.
- `data/progress.json` tracks optimization steps (`F0 -> B0 -> O01..O15`) in
  binary `MiB` (`peak_mib`); rejected steps keep their records.
- `reports/` holds `PERF-12` report chains written solely by `perf-report` in
  `unpolar` and `unpolar-inference` ([reports/README.md](reports/README.md)).
  Never edit reports by hand.

## Rex Linux offload (`ADR-0100`)

`make check` is pure Python and 100% Linux-testable: on macOS (`floor-mac`)
it auto-offloads to `linux-opt-host` over Rex whenever `UNPOLAR_LINUX_HOST` is
set (`make check`, `make offload-check`, `make offload-build`,
`tools/rex-offload`; set `UNPOLAR_LOCAL_ONLY=1` only as an offline override).
Local Mac work (`make pdf`) runs `tools/rex-offload --mac-preflight` first
(enforcing zero local Rust on macOS and auto-pruning `> 12h` stale
caches/artifacts when free disk space is `< 15 GiB`, failing closed `< 5 GiB`).

## Independent review

Before pushing any narrative, diagram, or skill change, run an independent
pre-push review in a fresh read-only session via
`../unpolar-architecture/.agents/skills/implement-next-r1-ticket/scripts/run_claude_review.py`
using the automatic fallback order:
(1) `codex review -c 'sandbox_mode="read-only"' -c 'model_reasoning_effort="medium"'`
(primary), (2) fallback `claude --model opus --effort medium --strict-mcp-config -p`,
(3) final fallback `agy --model claude-opus-5-5-medium --mode plan -p`
(retrying once with `gemini-4-neon-medium` on upstream rate limit), with no
prior implementation context and never after a push. If CI fails, fix locally,
review the fix via `run_claude_review.py`, then push.

<!-- entire-agent:begin -->
Read .entire/agent-guide.md for this repository's workflow, source inspection, and verification guidance.
@.entire/agent-guide.md
<!-- entire-agent:end -->
