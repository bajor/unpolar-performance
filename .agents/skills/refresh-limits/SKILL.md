---
name: refresh-limits
description: "Bring unpolar-performance numeric limits, budgets, measurements, plan, progress, and data charts up to date with unpolar-architecture, unpolar-inference, unpolar, and unpolar-sites. Use when any upstream repo changed a cap, budget, measurement, contract/profiles.yaml, optimization card, or weekly plan."
---

# Refresh limits, measurements, plan, and data charts

Goal: keep every numeric budget, measurement, plan week, optimization step, and
data chart on `unpolar-performance` 100% consistent with merged `main` commits
of `unpolar-architecture`, `unpolar-inference`, `unpolar`, and `unpolar-sites`,
written in clear Polish using `bro-model` and monochrome SVG visuals
([AGENTS.md](../../../AGENTS.md)).

## Steps

1. **Detect upstream changes since `data/meta.json`.**
   - In `../unpolar-architecture`:
     `git log --stat <source_commits["unpolar-architecture"] or source_commit>..origin/main -- docs`
     (focus: `docs/29`, `docs/30`, `docs/33`, `docs/34`, `docs/36`, `docs/18`,
     `docs/31`, `docs/08`, `docs/measurements/`, `docs/specs/`,
     `docs/optimization-delivery/`, `docs/adr/`).
   - In `../unpolar-inference`:
     `git log --stat <source_commits["unpolar-inference"]>..origin/main -- contract bench docs/measurements licenses.yaml`
     (if `docs/r2-engine-architecture.md`, `docs/r2-model-requirements.md`,
     `docs/diagrams/**`, `Package.swift`, `Cargo.toml`, or `crates/` changed,
     also run [`sync-engine-architecture`](../sync-engine-architecture/SKILL.md)).
   - Check `data/sync-manifest.json` to see which pages and conceptual SVGs
     depend on the changed files.
   - If nothing relevant changed: stop.

2. **Update data and numeric facts cleanly.**
   - Update `data/charts.json` (preserving required upstream keys/row tokens:
     `mem-budgets` with `iPad Air M3` and `Mac M4`, `model-file` with `iOS:` and
     `Mac:`, `context-split` with `n_ctx` mark).
   - Update `data/progress.json` (use `peak_mib`; keep rejected steps with their
     measured records and decisions).
   - Update `data/plan.json` if any optimization card changed week or status,
     then run `make pdf` to refresh `src/plan-a4.pdf` and `.sha256`.
   - Update affected sections in `src/*.html` (preserving all existing filenames
     required by cross-repo `verify-performance-sync`) and update
     `src/eksperymenty.html` for new measurement records.
   - If two upstream files disagree, show both with their source links and alert
     the owner — never resolve silently.

3. **Run `bro-visual-review` (`bro-model` + monochrome SVG + independent review).**
   - Invoke the [`bro-visual-review`](../bro-visual-review/SKILL.md) skill on
     every modified paragraph, table, and diagram:
     - run the `bro-model` plain-Polish pass (intuition first, zero ADR/YAML
       jargon walls, active short sentences, preserved technical accuracy),
     - update any conceptual SVG in `src/diagrams/*.svg` whose numbers or
       boundaries changed,
     - run the independent pre-push review via `run_claude_review.py` (`codex` -> `claude` -> `agy`).

4. **Update pins, manifest, rebuild, and check.**
   - Update `data/meta.json`: `as_of` (UTC date), `source_commit` (7-char prefix
     of merged `unpolar-architecture` `main`), and `source_commits[<repo>]`
     (full 40-char merged `main` SHAs; **never** pin unmerged feature-branch
     SHAs).
   - Update `verified_commits` and `bro_reviewed_on` on touched entries in
     `data/sync-manifest.json`.
   - Run `make build && make check` (all unit tests, report check, freshness
     check, PDF digest check, site + SVG + readability lint must pass).

5. **Publish and confirm.**
   - Commit on a branch or merged `main` per the 4-step post-merge handoff
     (push `unpolar-performance` `main` before running strict
     `verify_performance_sync.py all` on `main` in the upstream repo).
   - Confirm GitHub Actions `Check and publish` ends green on `main`.

## Acceptance criteria

- `make build && make check` passes with zero errors.
- `data/meta.json` `source_commits["unpolar-architecture"]` starts with
  `source_commit`, and every pinned SHA is a merged `main` commit.
- `data/sync-manifest.json` records the updated `verified_commits` and
  `bro_reviewed_on`.
- Every changed explanation passed `bro-visual-review` (using `bro-model`) and
  every affected conceptual SVG was updated and linted.
