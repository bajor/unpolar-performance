# Performance reports

The performance reports of the unpolar R1 repositories land here: gate
PERF-12 of the unpolar architecture
(<https://entire.com/et/unpolar/unpolar-architecture/files/docs/20-enforcement.md>).
The site lists them at <https://bajor.github.io/unpolar-performance/raporty.html>.

## Layout

| Path | Written by | Holds |
|---|---|---|
| `reports/unpolar/` | the `perf-report` skill of `et/unpolar/unpolar` (card P03c) | one report per pushed range of the product |
| `reports/unpolar-inference/` | the `perf-report` skill of `et/unpolar/unpolar-inference` (card 066g) | one report per pushed range of the decision engine |
| `reports/unpolar-training/` | the `perf-report` skill of `et/unpolar/unpolar-training` (card 066h) | one report per pushed range of the training framework |
| `reports/metrics/<repo>.csv` | the metrics helper (card P01a) | one row for every value of every performance record a range added |

Note: `et/unpolar/unpolar-sites` (ADR-0068, card `036d`) runs `verify-performance-sync` and writes no `PERF-12` report chain here; plugin size and runtime impact are measured in `et/unpolar/unpolar`, whose reports note `github.com/bajor/unpolar-site-releases` pin moves.

A report is `reports/<repo>/<YYYY-MM-DD>-<to7>.md`, dated by the author date
(UTC) of the range's last commit. Each report starts where the previous
report of its repository ended; the first starts at `root`.

## Format and check

Architecture card P01a defines the report format, the metrics columns, the
write-ups for regressions and improvements, and the check
`scripts/check_reports.py`, and delivers them here:
<https://entire.com/et/unpolar/unpolar-architecture/files/docs/r1-delivery/tasks/P01a-performance-reports-for-every-repository.md>.
Until it does, the folders above stay empty and this file is only their map;
P01a turns it into the format's one home.

## Rules

- Only the `perf-report` skills and their helpers write here, never a person
  by hand.
- A report holds performance and the commits and causes behind it, nothing
  else: no commit counts, gate results, review findings, agent cost,
  screenshots, device identifiers or user data.
- A published report is never rewritten; a correction is a new report.
- After adding a report, run `make build` so `raporty.html` lists it, then
  `make check`.
