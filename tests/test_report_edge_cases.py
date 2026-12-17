"""Regression tests (@task-P01a @agent) for parser, --source, and CommonMark edge cases."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
TESTS_DIR = Path(__file__).resolve().parent
for path in (SCRIPTS_DIR, TESTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import check_reports
import report_metrics
import report_schema
import report_source_check
from test_reports import (
    _build_fixture_repo,
    _commit_files,
    _init_git_repo,
    _make_simple_report,
    _row,
)


class ReportEdgeCasesTest(unittest.TestCase):
    """@task-P01a @agent regression tests for report parser, schema, and git-env edge cases."""

    def test_f1_extract_budget_cited_records_handles_inline_maps_lists_and_block_lists(self) -> None:
        """@task-P01a @agent F1: Budget citation extractor parses inline maps, inline lists, and block lists cleanly."""
        sample_yaml = (
            "capture_profile:\n"
            "  storage_char_limit: {value: 1200, cites: docs/architecture/measurements/2026-12-09-review/index.md}\n"
            "  multi_cites:\n"
            "    cites: [docs/measurements/m1/index.md, docs/measurements/m2/index.md]\n"
            "  block_cites:\n"
            "    cites:\n"
            "      - performance/measurements/2026-12-05-run.json\n"
            "      - docs/measurements/m3/index.md # trailing comment\n"
        )
        found = report_schema.extract_budget_cited_records(sample_yaml)
        self.assertEqual(
            found,
            {
                "docs/architecture/measurements/2026-12-09-review/index.md",
                "docs/measurements/m1/index.md",
                "docs/measurements/m2/index.md",
                "performance/measurements/2026-12-05-run.json",
                "docs/measurements/m3/index.md",
            },
        )

    def test_f2_source_rejects_tampered_threshold_baseline_device_and_dropped_record_values(self) -> None:
        """@task-P01a @agent F2: --source fails tampered threshold_pct/baseline_record/device_or_host or dropped value."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "src_repo"
            reports_dir = tmp_path / "reports"
            shas = _build_fixture_repo(checkout)

            _, r1_rows = report_metrics.write_metrics(
                repo="unpolar", checkout=checkout, reports_dir=reports_dir, range_from="root", range_to=shas["c2"]
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-02",
                range_from="root",
                range_to=shas["c2"],
                rows=r1_rows,
                changes_body=(
                    f"- `{shas['c1'][:7]}` Base (**[verified]** `{shas['c1'][:7]}`): `{r1_rows[0]['row_id']}`.\n"
                    f"- `{shas['c2'][:7]}` Fix (**[verified]** `{shas['c2'][:7]}`): `{r1_rows[0]['row_id']}`."
                ),
                write_csv=False,
            )

            _, r2_rows = report_metrics.write_metrics(
                repo="unpolar", checkout=checkout, reports_dir=reports_dir, range_from=shas["c2"], range_to=shas["c4"]
            )
            # Tamper: widen threshold_pct to 50 so regression becomes within threshold, AND drop second value.
            tampered = [
                dict(
                    r2_rows[0],
                    threshold_pct="50",
                    verdict="within threshold",
                    device_or_host="floor-mac",
                )
            ]
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from=shas["c2"],
                range_to=shas["c4"],
                rows=tampered,
                path_body="- **[verified]** `performance/measurements/2026-12-05-run.json`.",
                changes_body=(
                    f"- `{shas['c3'][:7]}` Slowdown (**[verified]** `{shas['c3'][:7]}`): `{tampered[0]['row_id']}`.\n"
                    f"- `{shas['c4'][:7]}` Record (**[verified]** `{shas['c4'][:7]}`): no record measured it."
                ),
                failed_body=f"- `{tampered[0]['row_id']}`: fail.",
            )
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", source=checkout)

        self.assertTrue(any("threshold_pct" in e for e in errs), errs)
        self.assertTrue(any("device_or_host" in e for e in errs), errs)
        self.assertTrue(any("peak_footprint_mb" in e and "no metrics row" in e for e in errs), errs)

    def test_f3_earlier_report_link_ignored_in_commits_and_missing_baseline_fails(self) -> None:
        """@task-P01a @agent F3: Report link filenames are not treated as commits; missing baseline_record fails."""
        shas_found = report_source_check.extract_commit_shas(
            "`deadbee` **[verified]** ([2026-12-01-1234567.md](2026-12-01-1234567.md))"
        )
        self.assertEqual(shas_found, {"deadbee"})

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "src_repo"
            reports_dir = tmp_path / "reports"
            _init_git_repo(checkout)
            c1 = _commit_files(
                checkout,
                {
                    "performance/measurements/2026-12-05-run.json": json.dumps(
                        {
                            "measured_commit": "a" * 40,
                            "device_or_host": "floor-ipad",
                            "outcome": "pass",
                            "values": [
                                {
                                    "metric": "item_latency_p95_ms",
                                    "statistic": "p95",
                                    "unit": "ms",
                                    "value": 125.0,
                                    "command": "make perf-scroll",
                                    "threshold_pct": 10,
                                    "baseline_record": "performance/measurements/missing-base.json",
                                    "baseline_value": 100.0,
                                }
                            ],
                        }
                    )
                },
                message="Record referencing missing baseline",
                date_iso="2026-12-05T10:00:00Z",
            )
            _, rows = report_metrics.write_metrics(
                repo="unpolar", checkout=checkout, reports_dir=reports_dir, range_from="root", range_to=c1
            )
            rid = rows[0]["row_id"]
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=c1,
                rows=rows,
                changes_body=f"- `{c1[:7]}` Record (**[verified]** `{c1[:7]}`): `{rid}`.",
                regressions_body=(
                    "### Regression with missing baseline file\n\n"
                    f"- Rows: {rid}\n"
                    f"- Commits: `{c1[:7]}` **[verified]**\n"
                    "- Why: unknown\n"
                    f"- Reproduce: `git checkout {'a' * 7} && git checkout {c1[:7]} && make perf-scroll`\n"
                ),
                write_csv=False,
            )
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", source=checkout)

        self.assertTrue(any("missing-base.json" in e and "missing" in e for e in errs), errs)

    def test_f4_duplicate_required_section_fails(self) -> None:
        """@task-P01a @agent F4: Duplicate ## Path section fails naming the duplicated section."""
        sha = "8" * 40
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[_row(repo="unpolar", range_from="root", range_to=sha)],
                extra_sections="\n## Path\n\n- Duplicate path bullet.\n",
            )
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")

        self.assertTrue(any("duplicate section" in e and "Path" in e for e in errs), errs)

    def test_f5_commonmark_fence_variants_checked_and_short_covers_sha_rejected(self) -> None:
        """@task-P01a @agent F5: 4-backtick/tilde/indented fences are validated; <7-char --covers SHA fails."""
        sha = "9" * 40
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            sneaky_fence = (
                "  ````text extra\n"
                + "\n".join(f'let leak_{i} = "/Users/alice/secret"' for i in range(22))
                + "\n  ````"
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[_row(repo="unpolar", range_from="root", range_to=sha)],
                changes_body=f"- `{sha[:7]}` Change (**[verified]** `{sha[:7]}`): row.\n\n{sneaky_fence}",
            )
            _, errs_fence = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            _, errs_short = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", covers_sha="9")

        self.assertTrue(any("text" in e for e in errs_fence), errs_fence)
        self.assertTrue(any("22 lines" in e for e in errs_fence), errs_fence)
        self.assertTrue(any("home directory path" in e for e in errs_fence), errs_fence)
        self.assertTrue(any("not a valid 7-40 hex commit SHA" in e for e in errs_short), errs_short)

    def test_f6_all_blocked_performance_record_passes_source_check(self) -> None:
        """@task-P01a @agent F6: Added record with only blocked values passes --source when blocked row matches."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "src_repo"
            reports_dir = tmp_path / "reports"
            _init_git_repo(checkout)
            c1 = _commit_files(
                checkout,
                {
                    "performance/measurements/2026-12-06-blocked.json": json.dumps(
                        {
                            "measured_commit": "b" * 40,
                            "device_or_host": "floor-ipad",
                            "workload": "scroll-x",
                            "outcome": "blocked",
                            "values": [
                                {
                                    "metric": "item_latency_p95_ms",
                                    "statistic": "p95",
                                    "unit": "ms",
                                    "command": "make perf-scroll",
                                    "status": "blocked",
                                    "blocked_reason": "floor-ipad offline",
                                }
                            ],
                        }
                    )
                },
                message="Record blocked run",
                date_iso="2026-12-06T10:00:00Z",
            )
            _, rows = report_metrics.write_metrics(
                repo="unpolar", checkout=checkout, reports_dir=reports_dir, range_from="root", range_to=c1
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-06",
                range_from="root",
                range_to=c1,
                rows=rows,
                changes_body=f"- `{c1[:7]}` Record blocked run (**[verified]** `{c1[:7]}`): `{rows[0]['row_id']}`.",
                failed_body=f"- `{rows[0]['row_id']}`: blocked: floor-ipad offline.",
                write_csv=False,
            )
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", source=checkout, covers_sha=c1)

        self.assertEqual(errs, [])

    def test_f7_p09_launch_idle_and_mib_metrics_have_expected_directions(self) -> None:
        """@task-P01a @agent F7: P09 launch_idle and ADR-0072 MiB/headroom metrics resolve to exact directions and verdicts."""
        for metric in (
            "app_launch_cold_ms",
            "app_launch_warm_ms",
            "app_idle_memory_mib",
            "extension_peak_memory_mib",
            "xpc_service_peak_memory_mib",
            "phys_footprint_peak_mib",
            "engine_peak_mib",
            "peak_mib",
            "peak_handler_footprint_mib",
            "peak_service_footprint_mib",
            "model_load_ms",
            "cpu_seconds_per_100_items",
            "session_energy_delta_pct",
            "handler_cold_loads_per_minute",
            "frame_gaps_over_threshold_per_minute",
        ):
            self.assertEqual(report_schema.direction_for(metric), "lower", metric)

        for metric in ("cap_headroom_mib", "jetsam_headroom_mib"):
            self.assertEqual(report_schema.direction_for(metric), "higher", metric)

        # Value 3000 vs baseline 2500 (+20%, threshold 15%) yields opposite verdicts for lower vs higher.
        delta_low, verdict_low = report_schema.compute_verdict(
            direction=report_schema.direction_for("app_launch_cold_ms"),
            value="3000.0",
            baseline_value="2500.0",
            baseline_record="performance/measurements/base.json",
            threshold_pct="15.0",
            record_path="performance/measurements/cand.json",
        )
        self.assertEqual((delta_low, verdict_low), ("+20.0", "regression"))

        delta_high, verdict_high = report_schema.compute_verdict(
            direction=report_schema.direction_for("cap_headroom_mib"),
            value="3000.0",
            baseline_value="2500.0",
            baseline_record="performance/measurements/base.json",
            threshold_pct="15.0",
            record_path="performance/measurements/cand.json",
        )
        self.assertEqual((delta_high, verdict_high), ("+20.0", "improvement"))

    def test_f8_try_git_isolates_inherited_hook_git_env(self) -> None:
        """@task-P01a @agent F8: try_git ignores inherited GIT_DIR/GIT_INDEX_FILE from hooks and leaves parent repo intact."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            parent_repo = tmp_path / "parent"
            target_repo = tmp_path / "target"
            _init_git_repo(parent_repo)
            _init_git_repo(target_repo)
            parent_sha = _commit_files(parent_repo, {"parent.txt": "p\n"}, "parent commit", "2026-12-17T08:00:00Z")
            target_sha = _commit_files(target_repo, {"target.txt": "t\n"}, "target commit", "2026-12-17T08:01:00Z")

            hook_env = {
                "GIT_DIR": str(parent_repo / ".git"),
                "GIT_INDEX_FILE": str(parent_repo / ".git/index"),
                "GIT_WORK_TREE": str(parent_repo),
            }
            with mock.patch.dict(os.environ, hook_env):
                resolved = report_schema.run_git(checkout=target_repo, args=["rev-parse", "HEAD"]).strip()
            self.assertEqual(resolved, target_sha)
            self.assertEqual(report_schema.run_git(checkout=parent_repo, args=["rev-parse", "HEAD"]).strip(), parent_sha)
            self.assertEqual(report_schema.run_git(checkout=parent_repo, args=["config", "core.bare"]).strip(), "false")


if __name__ == "__main__":
    unittest.main()
