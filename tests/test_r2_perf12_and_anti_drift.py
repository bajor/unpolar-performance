"""Tests for R2 PERF-12 perf-matrix-record schema ingestion, source-check parity, and anti-drift."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_reports
import report_charts
import report_metrics
import report_schema

GIT_ENV = {
    **report_schema.clean_git_env(),
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Fixture Bot",
    "GIT_AUTHOR_EMAIL": "bot@example.test",
    "GIT_COMMITTER_NAME": "Fixture Bot",
    "GIT_COMMITTER_EMAIL": "bot@example.test",
}


def _git(repo_dir: Path, *args: str, date_iso: str = "2027-02-01T10:00:00Z") -> str:
    env = {**GIT_ENV, "GIT_AUTHOR_DATE": date_iso, "GIT_COMMITTER_DATE": date_iso}
    proc = subprocess.run(["git", "-C", str(repo_dir), *args], capture_output=True, text=True, env=env, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout.strip()


def _sample_r2_scored_record(commit_sha: str) -> dict:
    return {
        "schema_version": 1,
        "record_stage": "scored",
        "commit_sha": commit_sha,
        "recorded_at_utc": "2027-02-01T10:00:00Z",
        "configuration_id": "ios-decision-qwen35-cpu",
        "profile": "ios-decision",
        "backend": "backend-ggml-cpu",
        "tokenizer": "tok-bpe-bytelevel",
        "language": "pl",
        "device_id": "floor-ipad",
        "device_model": "iPad15,3",
        "os_build": "26A123",
        "model_id": "pico-t",
        "quant_recipe": "Q8_0",
        "ggml_tag": "b12110",
        "verdict": "over-budget",
        "dual_baseline_verdict": {
            "status": "cumulative-drift",
            "cumulative_anchor": "b" * 40,
            "item_latency_p95_delta_pct": 10.0,
            "state_prefill_p95_delta_pct": 6.0,
            "engine_peak_delta_mib": 0.5,
            "model_load_warm_delta_ms": 12.0,
        },
        "baseline_record": "perf/perf-matrix-baselines/ios-decision-qwen35-cpu.pl.json",
        "baseline_values": {
            "item_latency_p95_ms": 1200.0,
            "engine_peak_mib": 108.0,
            "tcb_headroom_mib": 3.0,
        },
        "thresholds_pct": {
            "item_latency_p95_ms": 5.0,
            "engine_peak_mib": 1.0,
            "tcb_headroom_mib": 5.0,
        },
        "metrics": {
            "model_load_cold_ms": 540.0,
            "model_load_warm_ms": 420.0,
            "cold_to_warm_ratio": 1.29,
            "state_prefill_p95_ms": 820.0,
            "item_latency_p95_ms": 1320.0,
            "item_latency_p99_ms": 1410.0,
            "worst_case_3x313_pl_p95_ms": 1620.0,
            "worst_case_3x313_pl_p99_ms": 1710.0,
            "engine_peak_mib": 108.5,
            "mtl_current_allocated_mib": None,
            "wired_memory_delta_mib": None,
            "certified_arena_mib": 60.25,
            "measured_residual_mib": 41.61,
            "tcb_headroom_mib": 2.39,
            "ru_majflt": 0,
            "post_tokens_at_storage_char_limit": 551,
            "prompt_fit_headroom_tokens": 123,
            "post_token_allowance_headroom_tokens": 49,
            "model05_max_abs_prob_diff": 0.004,
            "model05_max_abs_centered_option_logit_diff": 0.007,
            "phase_timings_us": {
                "tokenize_us": 340,
                "graph_bind_us": 190,
                "prefill_compute_us": 790000,
                "state_copy_us": 1200,
                "question_compute_us": 240000,
                "readout_us": 95,
                "sync_us": 40,
            },
        },
        "native_alloc_stability": {
            "adapter": "backend-ggml-cpu",
            "iter_window": [10, 100, 200],
            "malloc_zones_delta_10_to_200_kib": 16.0,
            "malloc_zones_delta_100_to_200_kib": 4.0,
            "phys_footprint_delta_10_to_200_kib": 32.0,
            "phys_footprint_delta_100_to_200_kib": 0.0,
            "jitter_kib": 32.0,
            "hot_path_rust_alloc_violations": 0,
            "autoreleasepool_verified": None,
            "passed": True,
        },
    }


class R2PerfMatrixSchemaTests(unittest.TestCase):
    def test_supported_repos_include_unpolar_post_training(self) -> None:
        self.assertIn("unpolar-post-training", report_schema.SUPPORTED_REPOS)
        self.assertIn("perf/perf-matrix-records/", report_schema.REPO_RECORD_PREFIXES["unpolar-inference"])

    def test_rows_from_r2_scored_perf_matrix_record_with_all_canonical_fields(self) -> None:
        record = _sample_r2_scored_record("a" * 40)
        rows = report_metrics.rows_from_record(
            repo="unpolar-inference",
            range_from="root",
            range_to="b" * 40,
            author_date_utc="2027-02-01T10:00:00Z",
            record_path="perf/perf-matrix-records/2027-02-01-ios-pl.json",
            record=record,
            start_index=1,
        )
        by_metric = {row["metric"]: row for row in rows}
        self.assertEqual(by_metric["item_latency_p95_ms"]["workload_or_command"], "ios-decision-qwen35-cpu:pl")
        self.assertEqual(by_metric["item_latency_p95_ms"]["device_or_host"], "floor-ipad")
        self.assertEqual(by_metric["item_latency_p95_ms"]["verdict"], "regression")
        self.assertEqual(by_metric["item_latency_p95_ms"]["outcome"], "fail")
        self.assertEqual(by_metric["engine_peak_mib"]["verdict"], "within threshold")
        self.assertEqual(by_metric["tcb_headroom_mib"]["direction"], "higher")
        self.assertEqual(by_metric["tcb_headroom_mib"]["verdict"], "regression")
        self.assertEqual(by_metric["model05_max_abs_centered_option_logit_diff"]["direction"], "lower")
        self.assertEqual(by_metric["worst_case_3x313_pl_p95_ms"]["direction"], "lower")
        self.assertEqual(by_metric["model_load_cold_ms"]["direction"], "lower")
        self.assertIn("phase_graph_bind_us", by_metric)
        self.assertIn("malloc_zones_delta_10_to_200_kib", by_metric)
        self.assertIn("phys_footprint_delta_100_to_200_kib", by_metric)
        self.assertIn("hot_path_rust_alloc_violations", by_metric)
        self.assertNotIn("wired_memory_delta_mib", by_metric)
        self.assertNotIn("mtl_current_allocated_mib", by_metric)

    def test_r2_schema_verdicts_raw_reported_and_not_measured_with_object_dual_verdict(self) -> None:
        raw_rec = {
            "record_stage": "raw",
            "commit_sha": "c" * 40,
            "configuration_id": "macos-cpu-ref-qwen35",
            "language": "en",
            "device_id": "floor-mac",
            "verdict": None,
            "dual_baseline_verdict": {
                "status": "skipped_pre_anchor",
                "cumulative_anchor": None,
                "item_latency_p95_delta_pct": None,
                "state_prefill_p95_delta_pct": None,
                "engine_peak_delta_mib": None,
                "model_load_warm_delta_ms": None,
            },
            "metrics": {
                "engine_peak_mib": 95.0,
                "certified_arena_mib": None,
                "measured_residual_mib": None,
                "tcb_headroom_mib": None,
            },
        }
        rows = report_metrics.rows_from_record(
            repo="unpolar-inference",
            range_from="root",
            range_to="c" * 40,
            author_date_utc="2027-02-02T10:00:00Z",
            record_path="perf/perf-matrix-records/raw.json",
            record=raw_rec,
            start_index=1,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["outcome"], "none")

        reported = {**raw_rec, "record_stage": "scored", "verdict": "reported"}
        rep_rows = report_metrics.rows_from_record(
            repo="unpolar-inference",
            range_from="root",
            range_to="c" * 40,
            author_date_utc="2027-02-02T10:00:00Z",
            record_path="perf/perf-matrix-records/reported.json",
            record=reported,
            start_index=1,
        )
        self.assertEqual(rep_rows[0]["outcome"], "pass")

        not_meas = {
            "record_stage": "scored",
            "commit_sha": "d" * 40,
            "configuration_id": "windows-cuda",
            "language": "en",
            "device_id": "build-only",
            "verdict": "not measured",
            "dual_baseline_verdict": None,
            "metrics": {},
        }
        b_rows = report_metrics.rows_from_record(
            repo="unpolar-inference",
            range_from="root",
            range_to="d" * 40,
            author_date_utc="2027-02-02T10:00:00Z",
            record_path="perf/perf-matrix-records/not-measured.json",
            record=not_meas,
            start_index=1,
        )
        self.assertEqual(len(b_rows), 1)
        self.assertEqual(b_rows[0]["outcome"], "blocked")
        self.assertIn("blocked: not measured", b_rows[0]["record_path"])

    def test_r2_record_passes_end_to_end_check_reports_with_source_checkout(self) -> None:
        with tempfile.TemporaryDirectory(prefix="r2-perf12-e2e-") as tmp:
            tmp_path = Path(tmp)
            src_repo = tmp_path / "unpolar-inference"
            reports_dir = tmp_path / "reports"
            src_repo.mkdir()
            _git(src_repo, "init", "-b", "main")

            rec_rel = "perf/perf-matrix-records/2027-02-01-ios-pl.json"
            rec_path = src_repo / rec_rel
            rec_path.parent.mkdir(parents=True, exist_ok=True)
            rec = {
                "schema_version": 1,
                "record_stage": "scored",
                "commit_sha": "1" * 40,
                "configuration_id": "ios-decision-qwen35-cpu",
                "language": "pl",
                "device_id": "floor-ipad",
                "device_model": "iPad15,3",
                "verdict": "pass",
                "dual_baseline_verdict": {"status": "pass", "cumulative_anchor": None, "item_latency_p95_delta_pct": 0.0, "state_prefill_p95_delta_pct": 0.0, "engine_peak_delta_mib": 0.0, "model_load_warm_delta_ms": 0.0},
                "metrics": {
                    "item_latency_p95_ms": 1150.0,
                    "engine_peak_mib": 107.5,
                    "tcb_headroom_mib": 2.39,
                },
            }
            rec_path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
            _git(src_repo, "add", "-A")
            _git(src_repo, "commit", "-m", "Add R2 perf-matrix record")
            head_sha = _git(src_repo, "rev-parse", "HEAD")

            # Rewrite commit_sha to match head_sha in a second commit or keep 1*40; either is valid measured_commit.
            _, rows = report_metrics.write_metrics(
                repo="unpolar-inference",
                checkout=src_repo,
                reports_dir=reports_dir,
                range_from="root",
                range_to=head_sha,
            )
            charts = report_charts.write_charts(repo="unpolar-inference", reports_dir=reports_dir)
            report_md = reports_dir / "unpolar-inference" / f"2027-02-01-{head_sha[:7]}.md"
            report_md.parent.mkdir(parents=True, exist_ok=True)
            chart_lines = "\n".join(f"![chart](charts/{c.name})" for c in charts)
            row_ids = ", ".join(r["row_id"] for r in rows)
            report_md.write_text(
                f"# 2027-02-01: R2 perf matrix baseline\n\n"
                f"- Range: unpolar-inference root..{head_sha}\n"
                f"- Records: 1 records, {len(rows)} rows\n\n"
                f"## Path\n\n- Recorded R2 matrix baseline ({head_sha[:7]}, {row_ids}).\n\n"
                f"## Changes\n\n- `{head_sha[:7]}` Add R2 perf-matrix record — **[verified]** baseline rows ({row_ids}).\n\n"
                f"## Regressions\n\nNone\n\n"
                f"## Improvements\n\nNone\n\n"
                f"## Failed and blocked\n\nNone\n\n"
                f"## Charts\n\n{chart_lines}\n",
                encoding="utf-8",
            )
            chain, errors = check_reports.check_repo(
                reports_dir=reports_dir,
                repo="unpolar-inference",
                source=src_repo,
                covers_sha=head_sha,
            )
            self.assertEqual(len(chain), 1, chain)
            self.assertEqual(errors, [], f"R2 report failed check_reports --source: {errors}")

    def test_r2_record_rejects_udid_identifier_leak(self) -> None:
        bad = {
            "commit_sha": "e" * 40,
            "device_id": "00008130-0011223344556677",
            "metrics": {"engine_peak_mib": 90.0},
        }
        with self.assertRaises(ValueError):
            report_metrics.rows_from_record(
                repo="unpolar-inference",
                range_from="root",
                range_to="e" * 40,
                author_date_utc="2027-02-02T10:00:00Z",
                record_path="perf/perf-matrix-records/bad.json",
                record=bad,
                start_index=1,
            )


class R2DocsAntiDriftTests(unittest.TestCase):
    def test_all_src_pages_avoid_stale_r2_drift_and_keep_mod01_markers(self) -> None:
        all_src = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "src").glob("*.html"))}
        combined = "\n".join(all_src.values())
        for required in ("MOD-01", "crates/unpolar-arena", "unpolar-ggml-spi", "ENG-04c", "formal/hardware-tcb.yaml", "module_tree_sha256", "covered_tree_sha256", "AtomicU8"):
            self.assertIn(required, combined, f"Missing required R2 marker: {required}")
        for fname, text in all_src.items():
            for forbidden in ("contract/hardware-tcb.yaml", "sync_commit", "native-alloc-audit", "worst_case_3x313_pl_ms"):
                self.assertNotIn(forbidden, text, f"Found stale drifted marker '{forbidden}' in src/{fname}")


if __name__ == "__main__":
    unittest.main()
