# Performance reports

The performance reports of the unpolar repositories land here under gate
`PERF-12` of the unpolar architecture
(<https://github.com/bajor/unpolar-architecture/blob/main/docs/20-enforcement.md>).
The site lists them at <https://bajor.github.io/unpolar-performance/raporty.html>,
and the main page links that list.

This file is the single home of the report format, metrics CSV schema, metric
directions, verdict rules, excerpt rules, and chart rules (delivered by
architecture card
[P01a](https://github.com/bajor/unpolar-architecture/blob/main/docs/r1-delivery/tasks/P01a-performance-reports-for-every-repository.md)).

## Layout and chains

| Path | Written by | Holds |
|---|---|---|
| `reports/unpolar/<YYYY-MM-DD>-<to7>.md` | `perf-report` skill of `github.com/bajor/unpolar` (card `P03c`) | one report per recorded range of the product |
| `reports/unpolar-inference/<YYYY-MM-DD>-<to7>.md` | `perf-report` skill of `github.com/bajor/unpolar-inference` (card `066g`) | one report per recorded range of the decision engine |
| `reports/unpolar-training/<YYYY-MM-DD>-<to7>.md` | `perf-report` skill of `github.com/bajor/unpolar-training` (R2+, card `066h`, `ADR-0055`) | one report per recorded range of the training framework |
| `reports/<repo>/charts/*.svg` | `scripts/report_charts.py --repo <repo>` | black-and-white SVG charts drawn from `reports/metrics/<repo>.csv` |
| `reports/metrics/<repo>.csv` | `scripts/report_metrics.py --repo <repo>` | fixed-column CSV with one row per value of every record added in each range |

Note: `github.com/bajor/unpolar-sites` (`ADR-0068`, `ADR-0070`, card `036d`) runs
`verify-performance-sync` and writes no `PERF-12` report chain here; plugin size
and runtime impact are measured in `github.com/bajor/unpolar`, whose reports note
`github.com/bajor/unpolar-sites` GitHub Release pin moves.

Each repository has its own linear chain:

- Report filenames follow `<YYYY-MM-DD>-<to7>.md`, using the UTC author date and
  first 7 hex characters of the range's last commit.
- The first report of a repository starts at `root`; every subsequent report
  starts at the full 40-character SHA where the previous report ended.
- `scripts/check_reports.py --last-end <repo>` prints the chain's last end SHA
  (or `root` when empty). `scripts/check_reports.py --covers <repo> <sha>` checks
  only `<repo>`'s chain and verifies that `<sha>` is covered.

## Performance record mapping

`scripts/check_reports.py` and the shared helpers map each repository to its
performance records and budget-citation files (no repository declares them):

| Repository | Performance record directory | Budget-cited record index |
|---|---|---|
| `unpolar` | `performance/measurements/` (PERF-09, PERF-10, card `P09`) | `perf/budgets.yaml` |
| `unpolar-inference` | `docs/measurements/history/` (HIST-01, card `069a`) and `perf/perf-matrix-records/` (R2 `PERF-13`, card `PERF-R2-02`) | `contract/profiles.yaml`, `formal/hardware-tcb.yaml` |
| `unpolar-training` / `unpolar-post-training` (R4+) | `docs/measurements/history/` (HIST-01, card `066f`) | none |

Each R1 value in a performance record carries `metric`, `statistic`, `unit`,
`value`, `command`, `threshold_pct`, and (when the record has a baseline)
`baseline_record` and `baseline_value`; each record carries `measured_commit`,
`device_or_host` (never a device identifier), `outcome` (`pass`, `fail`,
`blocked`, or `none`), and `cause` whenever any value crosses its threshold.
R2 `perf-matrix-record.schema.json` records (`commit_sha`, `device_id`,
`configuration_id`, `language`, `record_stage`, object `metrics` with nested
`phase_timings_us`, `native_alloc_stability`, and `verdict`/`dual_baseline_verdict`)
are adapted automatically into the same fixed 19-column CSV schema by
`scripts/report_metrics.py`.

## Fixed metrics CSV columns

`reports/metrics/<repo>.csv` is written exclusively by
`scripts/report_metrics.py` and uses these 19 fixed columns in exact order (no
repository may add or omit a column):

1. `row_id` — unique across all repositories: `<repo>:<to7>:<n>` (`n` 1-based)
2. `range_from` — `root` or full 40-character SHA
3. `range_to` — full 40-character SHA
4. `author_date_utc` — UTC ISO-8601 author date of `range_to`
5. `record_path` — repo-relative record path, `no record: <reason>`, or `blocked: <reason>`
6. `measured_commit` — full 40-character commit SHA measured by the record
7. `device_or_host` — device or host class (never a device identifier)
8. `workload_or_command` — workload label or reproducing command
9. `metric` — metric name
10. `statistic` — reported statistic (e.g. `p95`, `median`, `peak`)
11. `unit` — unit string (e.g. `ms`, `MB`, `tok/s`)
12. `direction` — `lower`, `higher`, or `none`
13. `value` — measured value (empty for `no record` or `blocked`)
14. `baseline_value` — baseline value (empty when no baseline)
15. `baseline_record` — baseline record path (empty when no baseline)
16. `delta_pct` — signed percentage change from baseline (empty when unclassified, new baseline, or `none`)
17. `threshold_pct` — numeric threshold percentage or `none`
18. `outcome` — `pass`, `fail`, `blocked`, or `none`
19. `verdict` — `none`, `new baseline`, `unclassified`, `regression`, `improvement`, or `within threshold`

## Metric directions

Every metric listed below has a fixed direction; any metric not listed (such as
`thermal_state`) has direction `none`:

| Direction | Metrics |
|---|---|
| `lower` (time & latency) | `app_launch_cold_ms`, `app_launch_warm_ms`, `item_latency_ms`, `item_latency_p50_ms`, `item_latency_p95_ms`, `item_latency_p99_ms`, `worst_case_3x313_pl_p95_ms`, `worst_case_3x313_pl_p99_ms`, `state_prefill_p95_ms`, `batch_latency_ms`, `batch_latency_p50_ms`, `batch_latency_p95_ms`, `model_load_ms`, `model_load_cold_ms`, `model_load_warm_ms`, `first_load_ms`, `cold_load_ms`, `warm_load_ms`, `cold_to_warm_ratio`, `prefill_ms`, `decode_ms`, `phase_tokenize_us`, `phase_graph_bind_us`, `phase_prefill_compute_us`, `phase_state_copy_us`, `phase_question_compute_us`, `phase_readout_us`, `phase_sync_us`, `frame_gap_ms`, `frame_gaps_over_threshold_per_minute`, `raf_gap_ms`, `scroll_latency_ms`, `redaction_ms`, `launch_ms`, `time_ms`, `latency_ms` |
| `lower` (memory) | `app_idle_memory_mib`, `extension_peak_memory_mib`, `xpc_service_peak_memory_mib`, `phys_footprint_peak_mib`, `engine_peak_mib`, `mtl_current_allocated_mib`, `certified_arena_mib`, `measured_residual_mib`, `wired_memory_delta_mib`, `malloc_zones_delta_10_to_200_kib`, `malloc_zones_delta_100_to_200_kib`, `phys_footprint_delta_10_to_200_kib`, `phys_footprint_delta_100_to_200_kib`, `jitter_kib`, `hot_path_rust_alloc_violations`, `ru_majflt`, `post_tokens_at_storage_char_limit`, `peak_mib`, `peak_handler_footprint_mib`, `peak_service_footprint_mib`, `peak_footprint_mb`, `ledger_phys_footprint_peak_mb`, `ledger_phys_footprint_peak_bytes`, `peak_memory_mb`, `footprint_after_load_mb`, `wired_pages_mb`, `memory_mb`, `rss_mb` |
| `lower` (CPU time) | `cpu_time_ms`, `cpu_time_per_100_items_ms`, `cpu_seconds_per_100_items`, `cpu_ms` |
| `lower` (energy) | `energy_mj`, `energy_mwh`, `power_mw`, `battery_drain_pct`, `session_energy_delta_pct` |
| `lower` (bytes & file growth) | `artifact_bytes`, `bundle_bytes`, `extension_bytes`, `file_growth_bytes`, `cache_bytes`, `storage_bytes`, `size_bytes`, `size_mb` |
| `lower` (counts of work) | `native_messages`, `dom_queries`, `decode_calls`, `prompt_count`, `reclassifications`, `work_count` |
| `lower` (terminations & relaunches) | `terminations`, `memorystatus_terminations`, `relaunches_per_min`, `handler_relaunches_per_min`, `handler_cold_loads_per_minute` |
| `lower` (numerical divergence) | `trim_divergence`, `state_reuse_delta`, `max_prob_delta`, `max_dp`, `reference_delta`, `divergence`, `model05_max_abs_prob_diff`, `model05_max_abs_centered_option_logit_diff` |
| `higher` (throughput & headroom) | `throughput`, `throughput_tok_s`, `tokens_per_sec`, `prefill_tok_s`, `decode_tok_s`, `items_per_sec`, `items_per_min`, `cap_headroom_mib`, `jetsam_headroom_mib`, `tcb_headroom_mib`, `prompt_fit_headroom_tokens`, `post_token_allowance_headroom_tokens` |
| `none` | Any metric not listed above (for example `thermal_state`) |

## Verdict decision order

Verdicts are computed strictly in this order:

1. `none` — when `record_path` starts with `no record:` or `blocked:` (`delta_pct` is empty).
2. `new baseline` — when `baseline_record` is empty or `none` (`delta_pct` is empty).
3. `unclassified` — when `direction` is `none`, `baseline_value` is `0` or non-numeric, `value` is non-numeric, or `threshold_pct` is `none` (`delta_pct` is empty).
4. Otherwise compute `delta_pct = (value - baseline_value) / abs(baseline_value) * 100`:
   - `regression` when worse than baseline in `direction` by strictly more than `threshold_pct`;
   - `improvement` when better than baseline in `direction` by strictly more than `threshold_pct`;
   - `within threshold` otherwise.

Example: with `direction = lower`, `threshold_pct = 10`, and `baseline_value = 100`:
`120` is `regression` (`+20.0`), `95` is `within threshold` (`-5.0`), and `85` is
`improvement` (`-15.0`).

## Report Markdown format

Every report starts with an H1 heading followed by exactly two header lines and
zero other header lines:

```markdown
# <YYYY-MM-DD>: <short title>

- Range: <repo> <from_sha_or_root>..<to_sha>
- Records: <N> records, <M> rows
```

Then the report MUST contain these six `##` sections in exact order, and no
other `##` section:

1. `## Path` — `None` or at most 8 tagged bullets in chronological order citing
   commits, row IDs, pin moves (`DecisionKit` or `@unpolar/sites`), and every
   budget-cited record added in the range.
2. `## Changes` — every commit in the range, oldest first, with short SHA,
   subject, optional Entire checkpoint ID, what changed and why tagged
   `**[verified]**`, and cited row IDs or `no record measured it`.
3. `## Regressions` — `None` or one `###` write-up per group of regression rows.
4. `## Improvements` — `None` or one `###` write-up per group of improvement rows.
5. `## Failed and blocked` — `None` or every `fail` / `blocked` record and row
   (including failing runs fixed later in the range).
6. `## Charts` — `None` or the helper-drawn SVG charts added or redrawn.

Every `###` write-up under `## Regressions` or `## Improvements` starts with
these four lines in exact order:

- `- Rows:` row IDs explained by this write-up. Every row of the report with
  that section's verdict MUST appear on `- Rows:` of **exactly one** write-up in
  that section; `- Rows:` MUST NOT name any row with a different verdict.
- `- Commits:` attributed commits (`**[verified]**` or `**[interpretation]**`)
  or `unknown` with the baseline-measured and measured commits.
- `- Why:` cause (`**[verified]**` from the record's `cause`,
  `**[interpretation]**` from the diff, or `unknown` with what was tried).
- `- Reproduce:` inline commands (never a fenced block) that check out the
  baseline-measured commit, the measured commit, and each attributed commit
  (with its parent) and run each cited value's `command`.

## Excerpt rules

Every fenced code block in a report is an **excerpt**:

- Immediately above the opening fence (` ```<lang> `), the line MUST name one
  source using `Source:`:
  - `Source: git show <sha> -- <path>` (commit named in `## Changes` or `- Commits:`)
  - `Source: <path> at <sha>` (commit named in `## Changes` or `- Commits:`)
  - `Source: record <record_path>` (record cited by a row of this report)
  - `Source: profile <profile_path>` (profile named in a cited record's `cause`)
- The info string `<lang>` MUST name a language (e.g. `diff`, `swift`, `json`,
  `yaml`, `python`), never `text` or empty.
- At most **20 contiguous lines** copied unchanged from the named source.
- Must hold **no identifier**: no e-mail address, no `/Users/...` or `/home/...`
  path, no UUID (`8-4-4-4-12` hex), and no device identifier (`8-16` hex). Full
  commit SHAs and cryptographic digests are allowed.

## Chart rules

- Every image referenced in a report MUST be a black-and-white `.svg` file
  under `reports/<repo>/charts/` generated by `scripts/report_charts.py` from
  `reports/metrics/<repo>.csv`.
- No screenshots (`.png`, `.jpg`, etc.) and no hand-edited or external images
  are accepted.

## Shared helpers and validation

Run the shared helpers from any checkout (all outputs stay inside
`unpolar-performance`):

```sh
python3 scripts/report_facts.py --repo <repo> --source <checkout>
python3 scripts/report_metrics.py --repo <repo> --source <checkout>
python3 scripts/report_charts.py --repo <repo>
python3 scripts/check_reports.py --covers <repo> <sha> --source <checkout>
python3 scripts/check_reports.py --last-end <repo>
```

## Rules

- Only the `perf-report` skills and these helpers write reports and CSV rows,
  never a person by hand.
- A report holds performance and the commits and causes behind it, nothing else:
  no commit counts, gate results, review findings, agent cost, screenshots,
  device identifiers, or user data.
- A published report is never rewritten; a correction is a new report.
- After adding a report, run `make build` so `raporty.html` lists it and its
  charts, then run `make check`.
