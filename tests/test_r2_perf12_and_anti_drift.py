"""Tests for R2 PERF-12 perf-matrix-record schema ingestion and R2 docs anti-drift."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import report_metrics
import report_schema


class R2PerfMatrixSchemaTests(unittest.TestCase):
    def test_supported_repos_include_unpolar_post_training(self) -> None:
        self.assertIn("unpolar-post-training", report_schema.SUPPORTED_REPOS)
        self.assertIn("perf/perf-matrix-records/", report_schema.REPO_RECORD_PREFIXES["unpolar-inference"])

    def test_rows_from_r2_scored_perf_matrix_record_with_nullable_tcb_and_phase_timings(self) -> None:
        record = {
            "schema_version": 1,
            "record_stage": "scored",
            "commit_sha": "a" * 40,
            "configuration_id": "ios-decision-qwen35-cpu",
            "language": "pl",
            "device_id": "floor-ipad",
            "device_model": "iPad15,3",
            "verdict": "regressed",
            "dual_baseline_verdict": "cumulative-drift",
            "baseline_record": "perf/perf-matrix-baselines/ios-decision-qwen35-cpu.pl.json",
            "baseline_values": {
                "item_latency_p95_ms": 1200.0,
                "engine_peak_mib": 108.0,
                "prompt_fit_headroom_tokens": 123,
            },
            "thresholds_pct": {
                "item_latency_p95_ms": 5.0,
                "engine_peak_mib": 1.0,
                "prompt_fit_headroom_tokens": 0.0,
            },
            "metrics": {
                "state_prefill_p95_ms": 820.0,
                "item_latency_p50_ms": 1180.0,
                "item_latency_p95_ms": 1320.0,
                "item_latency_p99_ms": 1410.0,
                "worst_case_3x313_pl_ms": 1650.0,
                "model_load_ms": 420.0,
                "cold_to_warm_ratio": 1.12,
                "engine_peak_mib": 108.5,
                "certified_arena_mib": 60.25,
                "measured_residual_mib": 41.61,
                "total_tcb_mib": 44.0,
                "wired_memory_delta_mib": None,
                "ru_majflt": 0,
                "post_tokens_at_storage_char_limit": 551,
                "prompt_fit_headroom_tokens": 123,
                "post_token_allowance_headroom_tokens": 49,
                "phase_timings_us": {
                    "tokenize_us": 340,
                    "graph_bind_us": 190,
                    "prefill_compute_us": 790000,
                },
            },
            "native_alloc_stability": {
                "malloc_zones_delta_bytes": 16384,
                "phys_footprint_delta_mib": 0.12,
                "vbuffer_realloc_count": 0,
            },
        }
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
        self.assertIn("item_latency_p95_ms", by_metric)
        self.assertEqual(by_metric["item_latency_p95_ms"]["workload_or_command"], "ios-decision-qwen35-cpu:pl")
        self.assertEqual(by_metric["item_latency_p95_ms"]["device_or_host"], "floor-ipad")
        self.assertEqual(by_metric["item_latency_p95_ms"]["verdict"], "regression")
        self.assertEqual(by_metric["item_latency_p95_ms"]["outcome"], "fail")
        self.assertEqual(by_metric["engine_peak_mib"]["verdict"], "within threshold")
        self.assertEqual(by_metric["prompt_fit_headroom_tokens"]["direction"], "higher")
        self.assertIn("phase_graph_bind_us", by_metric)
        self.assertIn("malloc_zones_delta_bytes", by_metric)
        self.assertIn("vbuffer_realloc_count", by_metric)
        self.assertNotIn("wired_memory_delta_mib", by_metric)

    def test_r2_raw_non_tcb_record_and_blocked_record(self) -> None:
        raw_rec = {
            "record_stage": "raw",
            "commit_sha": "c" * 40,
            "configuration_id": "linux-cpu-portable",
            "language": "en",
            "device_id": "ci-linux",
            "metrics": {
                "engine_peak_mib": 95.0,
                "certified_arena_mib": None,
                "measured_residual_mib": None,
                "total_tcb_mib": None,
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
        self.assertEqual(rows[0]["verdict"], "new baseline")

        blocked_rec = {
            "record_stage": "scored",
            "commit_sha": "d" * 40,
            "configuration_id": "windows-cuda",
            "language": "en",
            "device_id": "build-only",
            "verdict": "unmeasured-build-only",
            "metrics": {},
        }
        b_rows = report_metrics.rows_from_record(
            repo="unpolar-inference",
            range_from="root",
            range_to="d" * 40,
            author_date_utc="2027-02-02T10:00:00Z",
            record_path="perf/perf-matrix-records/blocked.json",
            record=blocked_rec,
            start_index=1,
        )
        self.assertEqual(len(b_rows), 1)
        self.assertEqual(b_rows[0]["outcome"], "blocked")
        self.assertIn("blocked: unmeasured-build-only", b_rows[0]["record_path"])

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
    def test_r2_pages_keep_mod01_unpolar_arena_and_formal_tcb_without_stale_drift(self) -> None:
        silnik = (ROOT / "src/silnik-r2.html").read_text(encoding="utf-8")
        bezp = (ROOT / "src/bezpieczenstwo-r2.html").read_text(encoding="utf-8")
        combined = silnik + "\n" + bezp
        for required in ("MOD-01", "crates/unpolar-arena", "formal/hardware-tcb.yaml", "covered_tree_sha256", "AtomicU8"):
            self.assertIn(required, combined, f"Missing required R2 marker: {required}")
        for forbidden in ("contract/hardware-tcb.yaml", "sync_commit"):
            self.assertNotIn(forbidden, combined, f"Found stale drifted marker: {forbidden}")


if __name__ == "__main__":
    unittest.main()
