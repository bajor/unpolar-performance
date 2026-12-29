---
name: sync-engine-architecture
description: "Synchronize unpolar-performance deep conceptual pages and monochrome SVG diagrams whenever the inference engine architecture, crate/target topology, C ABI/FFI, Static Arena/TCB, tokenizer/.uvocab, model requirements, or optimization design changes in unpolar-inference (or engine ADRs in unpolar-architecture). Uses bro-model for clear Polish explanations and keeps unpolar-inference as the close-to-the-metal source of truth."
---

# Sync engine architecture and conceptual SVG diagrams

Goal: keep `unpolar-performance` continuously aligned with every architectural,
design, and optimization evolution in **`github.com/bajor/unpolar-inference`**
(close-to-the-metal source of truth) and engine ADRs in
**`github.com/bajor/unpolar-architecture`** — translating technical design into
clear, readable Polish (`bro-model`) with crisp monochrome SVG diagrams
([AGENTS.md](../../../AGENTS.md)).

## What stays where (Source-of-Truth boundary)

- **Stays in `unpolar-inference` (close to the metal):** Rust/Swift code, exact
  struct/ABI layouts (`unpolar_ffi.h`), 256-byte `.uvocab` binary format tables,
  kernel/patch internals, `docs/r2-engine-architecture.md`,
  `docs/r2-model-requirements.md`, `docs/diagrams/architecture.svg`,
  `contract/profiles.yaml`, `contract/hardware-tcb.yaml`, `bench/` runners.
- **Lives in `unpolar-performance` (conceptual understanding):** plain-Polish
  mental models (*why* the seam exists, *what breaks without it*, *what tradeoff
  we took*, *what formal methods prove vs do not prove*), visual monochrome SVG
  diagrams (`src/diagrams/*.svg`), and direct links back to exact files/sections
  in `unpolar-inference` and `unpolar-architecture`.

## Steps

1. **Diff engine architecture sources since `data/meta.json` & `data/sync-manifest.json`.**
   - In `../unpolar-inference`, inspect changes since
     `source_commits["unpolar-inference"]` (or entry `verified_commits`):
     - `docs/r2-engine-architecture.md`
     - `docs/r2-model-requirements.md`
     - `docs/diagrams/**`
     - `Package.swift`, `Sources/DecisionContract/**`, `Sources/ModelAdmission/**`
     - (R2+) `Cargo.toml`, `crates/*/Cargo.toml`, `engine-build-config.yaml`,
       `contract/hardware-tcb.yaml`, `ggml.patches`
   - In `../unpolar-architecture`, inspect engine ADRs and design specs:
     - `docs/adr/0074*` through latest engine ADRs (`0075`, `0080`, `0082`,
       `0083`, `0084`, `0085`, ...)
     - `docs/30-inference-placement.md`, `docs/34-inference-optimization.md`,
       `docs/36-custom-model-verification-and-import.md`
   - Match changed paths against `data/sync-manifest.json` to list every affected
     HTML page and conceptual diagram ID. If a new engine concept has no entry
     yet, add it to the right page (or propose a new page) and register it in
     `data/sync-manifest.json`.

2. **Explain the design change conceptually (not by pasting code).**
   - For each affected section, structure the explanation in the 3-step flow:
     1. *O co chodzi po ludzku* — concrete problem and intuition first (0 raw
        code identifiers or ADR chains).
     2. *Jak to działa wizualnie* — update the matching `src/diagrams/<id>.svg`
        (or create a new one + register it in `data/diagrams.json` and embed via
        `<!-- diagram:<id> -->`) whenever topology, memory layout, dataflow,
        state transitions, or tradeoffs changed.
     3. *Dlaczego zaprojektowaliśmy to tak, a nie inaczej* — constraints,
        tradeoffs, strongest rejected alternative, headroom/gate, and
        `<p class="sources">` links pointing directly to `unpolar-inference`
        and `unpolar-architecture`.
   - Update `src/slownik.html` if a new ML or systems term was introduced.
   - If numeric caps, measurements, or optimization progress steps also changed,
     run [`refresh-limits`](../refresh-limits/SKILL.md) in the same pass.

3. **Run `bro-visual-review` (`bro-model` pass + SVG spec + fresh review).**
   - Invoke [`bro-visual-review`](../bro-visual-review/SKILL.md) on every edited
     page and SVG diagram:
     - apply the `bro-model` skill to simplify prose into natural, crisp Polish
       while preserving 100% factual and technical precision,
     - validate every SVG against the monochrome *ink on paper* grammar and A4
       print ceiling (`viewBox="0 0 700 H"`, `H <= 440`, `<title>`, `<desc>`),
     - run the independent pre-push review via `run_claude_review.py` (`codex` -> `claude` -> `agy`).

4. **Update manifest, pins, rebuild, and verify.**
   - Update `data/sync-manifest.json`: `sources`, `diagrams`, `verified_commits`
     (merged `main` 40-char SHAs), and `bro_reviewed_on` (UTC date).
   - Update `data/meta.json`: `as_of`, `source_commits["unpolar-inference"]`
     (and `source_commit` / `source_commits["unpolar-architecture"]` if
     architecture changed). Never pin unmerged feature-branch SHAs.
   - Run `make build && make check` and verify zero errors.

5. **Close the cross-repo loop.**
   - Push `unpolar-performance` `main`, then in `../unpolar-inference` (and
     `../unpolar-architecture` if touched) run strict
     `verify_performance_sync.py all` on `main` before pushing the upstream
     `main`.

## Acceptance criteria

- Every changed engine concept in `unpolar-inference` is reflected accurately on
  its mapped page(s) and diagram(s) in `unpolar-performance` with direct links
  to the close-to-the-metal source files.
- No raw code dumps, ADR jargon walls, or coloured SVGs were introduced.
- `bro-visual-review` (with `bro-model`) and `make build && make check` pass.
- `data/sync-manifest.json` and `data/meta.json` record the exact merged `main`
  SHAs.
