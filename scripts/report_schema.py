"""Shared schema, verdict rules, identifier checks, and record parsing for PERF-12 reports."""

from __future__ import annotations

import csv
import json
import math
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPORTS_DIR = ROOT / "reports"

SUPPORTED_REPOS: tuple[str, ...] = (
    "unpolar",
    "unpolar-inference",
    "unpolar-training",
    "unpolar-post-training",
)

REPO_RECORD_PREFIXES: dict[str, tuple[str, ...]] = {
    "unpolar": ("performance/measurements/",),
    "unpolar-inference": ("docs/measurements/history/", "perf/perf-matrix-records/"),
    "unpolar-training": ("docs/measurements/history/",),
    "unpolar-post-training": ("docs/measurements/history/",),
}

REPO_BUDGET_FILES: dict[str, tuple[str, ...]] = {
    "unpolar": ("perf/budgets.yaml",),
    "unpolar-inference": ("contract/profiles.yaml", "formal/hardware-tcb.yaml"),
    "unpolar-training": (),
    "unpolar-post-training": (),
}

CSV_COLUMNS: tuple[str, ...] = (
    "row_id",
    "range_from",
    "range_to",
    "author_date_utc",
    "record_path",
    "measured_commit",
    "device_or_host",
    "workload_or_command",
    "metric",
    "statistic",
    "unit",
    "direction",
    "value",
    "baseline_value",
    "baseline_record",
    "delta_pct",
    "threshold_pct",
    "outcome",
    "verdict",
)

REQUIRED_SECTIONS: tuple[str, ...] = (
    "Path",
    "Changes",
    "Regressions",
    "Improvements",
    "Failed and blocked",
    "Charts",
)

METRIC_DIRECTIONS: dict[str, str] = {
    # Time and latency (lower is better)
    "app_launch_cold_ms": "lower",
    "app_launch_warm_ms": "lower",
    "item_latency_ms": "lower",
    "item_latency_p50_ms": "lower",
    "item_latency_p95_ms": "lower",
    "item_latency_p99_ms": "lower",
    "worst_case_3x313_pl_p95_ms": "lower",
    "worst_case_3x313_pl_p99_ms": "lower",
    "state_prefill_p95_ms": "lower",
    "batch_latency_ms": "lower",
    "batch_latency_p50_ms": "lower",
    "batch_latency_p95_ms": "lower",
    "model_load_ms": "lower",
    "model_load_cold_ms": "lower",
    "model_load_warm_ms": "lower",
    "first_load_ms": "lower",
    "cold_load_ms": "lower",
    "warm_load_ms": "lower",
    "cold_to_warm_ratio": "lower",
    "prefill_ms": "lower",
    "decode_ms": "lower",
    "phase_tokenize_us": "lower",
    "phase_graph_bind_us": "lower",
    "phase_prefill_compute_us": "lower",
    "phase_state_copy_us": "lower",
    "phase_question_compute_us": "lower",
    "phase_readout_us": "lower",
    "phase_sync_us": "lower",
    "frame_gap_ms": "lower",
    "frame_gaps_over_threshold_per_minute": "lower",
    "raf_gap_ms": "lower",
    "scroll_latency_ms": "lower",
    "redaction_ms": "lower",
    "launch_ms": "lower",
    "time_ms": "lower",
    "latency_ms": "lower",
    # Memory (lower is better)
    "app_idle_memory_mib": "lower",
    "extension_peak_memory_mib": "lower",
    "xpc_service_peak_memory_mib": "lower",
    "phys_footprint_peak_mib": "lower",
    "engine_peak_mib": "lower",
    "mtl_current_allocated_mib": "lower",
    "certified_arena_mib": "lower",
    "measured_residual_mib": "lower",
    "wired_memory_delta_mib": "lower",
    "malloc_zones_delta_10_to_200_kib": "lower",
    "malloc_zones_delta_100_to_200_kib": "lower",
    "phys_footprint_delta_10_to_200_kib": "lower",
    "phys_footprint_delta_100_to_200_kib": "lower",
    "jitter_kib": "lower",
    "hot_path_rust_alloc_violations": "lower",
    "ru_majflt": "lower",
    "post_tokens_at_storage_char_limit": "lower",
    "peak_mib": "lower",
    "peak_handler_footprint_mib": "lower",
    "peak_service_footprint_mib": "lower",
    "peak_footprint_mb": "lower",
    "ledger_phys_footprint_peak_mb": "lower",
    "ledger_phys_footprint_peak_bytes": "lower",
    "peak_memory_mb": "lower",
    "footprint_after_load_mb": "lower",
    "wired_pages_mb": "lower",
    "memory_mb": "lower",
    "rss_mb": "lower",
    # CPU time (lower is better)
    "cpu_time_ms": "lower",
    "cpu_time_per_100_items_ms": "lower",
    "cpu_seconds_per_100_items": "lower",
    "cpu_ms": "lower",
    # Energy (lower is better)
    "energy_mj": "lower",
    "energy_mwh": "lower",
    "power_mw": "lower",
    "battery_drain_pct": "lower",
    "session_energy_delta_pct": "lower",
    # Bytes and file growth (lower is better)
    "artifact_bytes": "lower",
    "bundle_bytes": "lower",
    "extension_bytes": "lower",
    "file_growth_bytes": "lower",
    "cache_bytes": "lower",
    "storage_bytes": "lower",
    "size_bytes": "lower",
    "size_mb": "lower",
    # Counts of work (lower is better)
    "native_messages": "lower",
    "dom_queries": "lower",
    "decode_calls": "lower",
    "prompt_count": "lower",
    "reclassifications": "lower",
    "work_count": "lower",
    # Terminations and relaunches (lower is better)
    "terminations": "lower",
    "memorystatus_terminations": "lower",
    "relaunches_per_min": "lower",
    "handler_relaunches_per_min": "lower",
    "handler_cold_loads_per_minute": "lower",
    # Numerical divergence (lower is better)
    "trim_divergence": "lower",
    "state_reuse_delta": "lower",
    "max_prob_delta": "lower",
    "max_dp": "lower",
    "reference_delta": "lower",
    "divergence": "lower",
    "model05_max_abs_prob_diff": "lower",
    "model05_max_abs_centered_option_logit_diff": "lower",
    # Throughput and headroom (higher is better)
    "throughput": "higher",
    "throughput_tok_s": "higher",
    "tokens_per_sec": "higher",
    "prefill_tok_s": "higher",
    "decode_tok_s": "higher",
    "items_per_sec": "higher",
    "items_per_min": "higher",
    "cap_headroom_mib": "higher",
    "jetsam_headroom_mib": "higher",
    "tcb_headroom_mib": "higher",
    "prompt_fit_headroom_tokens": "higher",
    "post_token_allowance_headroom_tokens": "higher",
}

R2_MATRIX_METRIC_META: dict[str, tuple[str, str]] = {
    "model_load_cold_ms": ("median", "ms"),
    "model_load_warm_ms": ("median", "ms"),
    "cold_to_warm_ratio": ("ratio", "ratio"),
    "state_prefill_p95_ms": ("p95", "ms"),
    "item_latency_p95_ms": ("p95", "ms"),
    "item_latency_p99_ms": ("p99", "ms"),
    "worst_case_3x313_pl_p95_ms": ("p95", "ms"),
    "worst_case_3x313_pl_p99_ms": ("p99", "ms"),
    "engine_peak_mib": ("peak", "MiB"),
    "mtl_current_allocated_mib": ("peak", "MiB"),
    "wired_memory_delta_mib": ("peak", "MiB"),
    "certified_arena_mib": ("exact", "MiB"),
    "measured_residual_mib": ("peak", "MiB"),
    "tcb_headroom_mib": ("min", "MiB"),
    "ru_majflt": ("max", "count"),
    "post_tokens_at_storage_char_limit": ("exact", "tokens"),
    "prompt_fit_headroom_tokens": ("min", "tokens"),
    "post_token_allowance_headroom_tokens": ("min", "tokens"),
    "model05_max_abs_prob_diff": ("max", "prob"),
    "model05_max_abs_centered_option_logit_diff": ("max", "logit"),
    "malloc_zones_delta_10_to_200_kib": ("delta", "KiB"),
    "malloc_zones_delta_100_to_200_kib": ("delta", "KiB"),
    "phys_footprint_delta_10_to_200_kib": ("delta", "KiB"),
    "phys_footprint_delta_100_to_200_kib": ("delta", "KiB"),
    "jitter_kib": ("max", "KiB"),
    "hot_path_rust_alloc_violations": ("max", "count"),
}

R2_VERDICT_TO_OUTCOME: dict[str, str] = {
    "pass": "pass",
    "reported": "pass",
    "regressed": "fail",
    "cumulative-drift": "fail",
    "over-budget": "fail",
    "tcb-exceeded": "fail",
    "tail-cap-exceeded": "fail",
    "parity-failed": "fail",
    "missing-anchor": "fail",
    "missing": "blocked",
    "no-baseline": "blocked",
    "no-tolerance": "blocked",
    "not measured": "blocked",
}


def _norm_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def record_measured_commit(record: dict[str, Any]) -> str:
    """Extract the measured commit SHA from an R1 or R2 performance record."""
    return _norm_str(record.get("measured_commit") or record.get("commit_sha") or record.get("commit"))


def record_device_or_host(record: dict[str, Any]) -> str:
    """Extract the logical device/host class from an R1 or R2 performance record."""
    return _norm_str(
        record.get("device_or_host")
        or record.get("device_id")
        or record.get("device_class")
        or record.get("host_class")
        or record.get("device_model")
        or record.get("device")
    )


def _r2_effective_verdict(record: dict[str, Any]) -> str:
    verdict = _norm_str(record.get("verdict"))
    if verdict:
        return verdict
    dual = record.get("dual_baseline_verdict")
    if isinstance(dual, dict):
        status = _norm_str(dual.get("status"))
        if status and status != "skipped_pre_anchor":
            return status
    elif isinstance(dual, str) and dual.strip():
        return dual.strip()
    return ""


def normalize_record_values(
    record: dict[str, Any],
    record_path: str,
) -> tuple[list[dict[str, Any]], str, str]:
    """Normalize either an R1 values-list record or an R2 perf-matrix-record dict."""
    if "values" in record:
        raw_values = record.get("values")
        if not isinstance(raw_values, list) or not raw_values:
            raise ValueError(f"{record_path}: performance record must contain a non-empty 'values' list")
        return raw_values, _norm_str(record.get("workload")), (_norm_str(record.get("outcome"), default="none") or "none")

    metrics_obj = record.get("metrics")
    if not isinstance(metrics_obj, dict):
        if isinstance(metrics_obj, list) and metrics_obj:
            return metrics_obj, _norm_str(record.get("workload")), (_norm_str(record.get("outcome"), default="none") or "none")
        raise ValueError(f"{record_path}: performance record must contain a non-empty 'values' list or 'metrics' object")

    stage = _norm_str(record.get("record_stage"))
    if stage and stage not in ("raw", "scored"):
        raise ValueError(f"{record_path}: invalid record_stage '{stage}' (expected 'raw' or 'scored')")

    effective_verdict = _r2_effective_verdict(record)
    if effective_verdict:
        if effective_verdict not in R2_VERDICT_TO_OUTCOME:
            raise ValueError(f"{record_path}: unsupported R2 verdict '{effective_verdict}'")
        outcome = R2_VERDICT_TO_OUTCOME[effective_verdict]
    else:
        outcome = "none"

    config_id = _norm_str(record.get("configuration_id"))
    language = _norm_str(record.get("language"))
    workload = f"{config_id}:{language}" if config_id and language else (config_id or _norm_str(record.get("workload")))

    baseline_record = _norm_str(record.get("baseline_record"))
    baseline_values = record.get("baseline_values") if isinstance(record.get("baseline_values"), dict) else {}
    thresholds_pct = record.get("thresholds_pct") if isinstance(record.get("thresholds_pct"), dict) else {}

    def _entry(metric_name: str, stat_name: str, unit_name: str, val: Any) -> dict[str, Any]:
        return {
            "metric": metric_name,
            "statistic": stat_name,
            "unit": unit_name,
            "value": val,
            "workload": workload,
            "outcome": outcome,
            "baseline_record": baseline_record,
            "baseline_value": baseline_values.get(metric_name),
            "threshold_pct": thresholds_pct.get(metric_name, "none"),
        }

    entries: list[dict[str, Any]] = []
    for key, val in metrics_obj.items():
        if key == "phase_timings_us" and isinstance(val, dict):
            for phase_key, phase_val in val.items():
                if phase_val is None or isinstance(phase_val, bool) or not isinstance(phase_val, (int, float)):
                    continue
                entries.append(_entry(f"phase_{phase_key}", "median", "us", phase_val))
            continue
        if val is None or isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        stat_name, unit_name = R2_MATRIX_METRIC_META.get(key, ("value", "none"))
        entries.append(_entry(key, stat_name, unit_name, val))

    native_stab = record.get("native_alloc_stability")
    if isinstance(native_stab, dict):
        for stab_key in (
            "malloc_zones_delta_10_to_200_kib",
            "malloc_zones_delta_100_to_200_kib",
            "phys_footprint_delta_10_to_200_kib",
            "phys_footprint_delta_100_to_200_kib",
            "jitter_kib",
            "hot_path_rust_alloc_violations",
        ):
            stab_val = native_stab.get(stab_key)
            if stab_val is None or isinstance(stab_val, bool) or not isinstance(stab_val, (int, float)):
                continue
            stat_name, unit_name = R2_MATRIX_METRIC_META[stab_key]
            entries.append(_entry(stab_key, stat_name, unit_name, stab_val))

    if not entries and outcome == "blocked":
        reason = _norm_str(record.get("blocked_reason")) or effective_verdict or "blocked"
        entries.append({"metric": "engine_peak_mib", "statistic": "peak", "unit": "MiB", "workload": workload, "status": "blocked", "reason": reason})
    if not entries:
        raise ValueError(f"{record_path}: R2 perf-matrix record contains no numeric metrics")
    return entries, workload, outcome

VALID_DIRECTIONS = frozenset({"lower", "higher", "none"})
VALID_VERDICTS = frozenset(
    {"none", "new baseline", "unclassified", "regression", "improvement", "within threshold"}
)
VALID_OUTCOMES = frozenset({"pass", "fail", "blocked", "none"})

MAX_PATH_BULLETS = 8
MAX_EXCERPT_LINES = 20
DELTA_TOLERANCE_PCT = 0.15

FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
HEX_SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
REPORT_FILENAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-([0-9a-f]{7})\.md$")
RANGE_LINE_RE = re.compile(r"^- Range:\s+(\S+)\s+(root|[0-9a-f]{40})\.\.([0-9a-f]{40})\s*$")
RECORDS_LINE_RE = re.compile(r"^- Records:\s+(\d+)\s+records?,\s+(\d+)\s+rows?\s*$")

IDENTIFIER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("email address", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("home directory path", re.compile(r"(?:/Users/|/home/)[^\s'\"`)]+")),
    (
        "UUID",
        re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),
    ),
    ("device identifier", re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{16}\b")),
)


@dataclass(frozen=True)
class ChainEntry:
    """One report file in a repository's report chain."""

    repo: str
    path: Path
    date: str
    range_from: str
    range_to: str


def direction_for(metric: str) -> str:
    """Return the canonical direction for a metric name, or 'none' if unlisted."""
    return METRIC_DIRECTIONS.get(metric.strip(), "none")


def parse_special_record_path(record_path: str) -> tuple[str | None, str]:
    """Classify 'no record: <reason>' or 'blocked: <reason>' rows."""
    stripped = record_path.strip()
    for prefix in ("no record", "blocked"):
        if stripped == prefix:
            return prefix, ""
        if stripped.startswith(f"{prefix}:"):
            return prefix, stripped[len(prefix) + 1 :].strip()
    return None, stripped


def parse_finite_float(raw: str) -> float | None:
    """Parse a finite floating-point number, returning None for empty/non-numeric strings."""
    text = raw.strip()
    if not text or text.lower() in ("none", "null", "nan", "inf", "-inf"):
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    return num if math.isfinite(num) else None


def compute_verdict(
    *,
    direction: str,
    value: str,
    baseline_value: str,
    baseline_record: str,
    threshold_pct: str,
    record_path: str,
) -> tuple[str, str]:
    """Compute (delta_pct, verdict) using P01a's four-step decision order."""
    special, _ = parse_special_record_path(record_path)
    if special is not None:
        return "", "none"

    base_rec = baseline_record.strip()
    if not base_rec or base_rec.lower() == "none":
        return "", "new baseline"

    norm_dir = direction.strip()
    val = parse_finite_float(value)
    base = parse_finite_float(baseline_value)
    thr = parse_finite_float(threshold_pct)
    if norm_dir not in ("lower", "higher") or val is None or base is None or base == 0.0 or thr is None or thr < 0.0:
        return "", "unclassified"

    delta = (val - base) / abs(base) * 100.0
    delta_str = f"{delta:+.1f}"
    if norm_dir == "lower":
        verdict = "regression" if delta > thr else "improvement" if delta < -thr else "within threshold"
    else:
        verdict = "regression" if delta < -thr else "improvement" if delta > thr else "within threshold"
    return delta_str, verdict


def find_identifiers(text: str) -> list[str]:
    """Return descriptions of any forbidden identifiers found in text."""
    hits: list[str] = []
    for label, pattern in IDENTIFIER_PATTERNS:
        match = pattern.search(text)
        if match:
            hits.append(f"{label} ({match.group(0)})")
    return hits


def run_git(checkout: Path, args: list[str]) -> str:
    """Run a git command in checkout and return stdout, raising RuntimeError on failure."""
    proc = try_git(checkout=checkout, args=args)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {checkout}: {proc.stderr.strip()}")
    return proc.stdout


GIT_LOCAL_ENV_VARS: frozenset[str] = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_CONFIG",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_PARAMETERS",
        "GIT_DIR",
        "GIT_GRAFT_FILE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PREFIX",
        "GIT_REPLACE_REF_BASE",
        "GIT_SHALLOW_FILE",
        "GIT_WORK_TREE",
    }
)


def clean_git_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Return an environment stripped of repository-scoped git hook variables."""
    source = os.environ if base_env is None else base_env
    return {k: v for k, v in source.items() if k not in GIT_LOCAL_ENV_VARS}


def try_git(checkout: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a git command in checkout without raising on non-zero exit."""
    return subprocess.run(
        ["git", "-C", str(checkout), *args],
        capture_output=True,
        text=True,
        env=clean_git_env(),
        check=False,
    )


def read_csv_rows(csv_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read header columns and rows from a metrics CSV file."""
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, restkey="__extra__")
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    return fieldnames, rows


def write_csv_rows(csv_path: Path, rows: list[dict[str, str]]) -> None:
    """Write metrics rows with the fixed CSV_COLUMNS header and LF line endings."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_COLUMNS), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in CSV_COLUMNS})


def is_record_path_for_repo(repo: str, rel_path: str) -> bool:
    """Return True when rel_path is a performance record path owned by repo."""
    norm = rel_path.lstrip("./")
    prefixes = REPO_RECORD_PREFIXES.get(repo, ())
    if not any(norm.startswith(prefix) for prefix in prefixes):
        return False
    suffix = Path(norm).suffix.lower()
    return suffix in (".json", ".yaml", ".yml")


def _parse_yaml_scalar(raw: str) -> Any:
    """Parse a simple YAML scalar value without third-party dependencies."""
    val = raw.strip()
    if not val or val in ("null", "~"):
        return None
    if val == "true":
        return True
    if val == "false":
        return False
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        return [] if not inner else [_parse_yaml_scalar(part) for part in inner.split(",")]
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        return val


def _strip_yaml_comment(line: str) -> str:
    """Remove trailing unquoted # comments from a YAML line."""
    in_quote: str | None = None
    for idx, ch in enumerate(line):
        if ch in ("'", '"'):
            in_quote = None if in_quote == ch else (ch if in_quote is None else in_quote)
        elif ch == "#" and in_quote is None and (idx == 0 or line[idx - 1].isspace()):
            return line[:idx].rstrip()
    return line.rstrip()


def _parse_yaml_block(lines: list[tuple[int, str]], start: int, min_indent: int) -> tuple[Any, int]:
    """Parse an indented YAML mapping or sequence block."""
    if start >= len(lines):
        return None, start
    indent, content = lines[start]
    if content.startswith("- "):
        return _parse_yaml_list(lines=lines, start=start, base_indent=indent)
    return _parse_yaml_map(lines=lines, start=start, base_indent=indent, min_indent=min_indent)


def _parse_yaml_list(lines: list[tuple[int, str]], start: int, base_indent: int) -> tuple[list[Any], int]:
    items: list[Any] = []
    idx = start
    while idx < len(lines):
        indent, content = lines[idx]
        if indent < base_indent or not content.startswith("- "):
            break
        rest = content[2:].strip()
        idx += 1
        if ":" in rest and not rest.startswith(('"', "'")):
            key, _, val = rest.partition(":")
            entry: dict[str, Any] = {}
            val_s = val.strip()
            if val_s:
                entry[key.strip()] = _parse_yaml_scalar(val_s)
            elif idx < len(lines) and lines[idx][0] > indent:
                entry[key.strip()], idx = _parse_yaml_block(lines=lines, start=idx, min_indent=indent + 1)
            else:
                entry[key.strip()] = None
            if idx < len(lines) and lines[idx][0] > indent:
                extra, idx = _parse_yaml_map(lines=lines, start=idx, base_indent=lines[idx][0], min_indent=indent + 1)
                entry.update(extra)
            items.append(entry)
        elif rest:
            items.append(_parse_yaml_scalar(rest))
        elif idx < len(lines) and lines[idx][0] > indent:
            nested, idx = _parse_yaml_block(lines=lines, start=idx, min_indent=indent + 1)
            items.append(nested)
        else:
            items.append(None)
    return items, idx


def _parse_yaml_map(
    lines: list[tuple[int, str]], start: int, base_indent: int, min_indent: int
) -> tuple[dict[str, Any], int]:
    mapping: dict[str, Any] = {}
    idx = start
    while idx < len(lines):
        indent, content = lines[idx]
        if indent < min_indent or indent < base_indent or content.startswith("- "):
            break
        if indent > base_indent or ":" not in content:
            break
        key, _, val = content.partition(":")
        key_s = key.strip().strip('"').strip("'")
        val_s = val.strip()
        idx += 1
        if val_s:
            mapping[key_s] = _parse_yaml_scalar(val_s)
        elif idx < len(lines) and lines[idx][0] > indent:
            mapping[key_s], idx = _parse_yaml_block(lines=lines, start=idx, min_indent=indent + 1)
        else:
            mapping[key_s] = None
    return mapping, idx


def load_record_text(text: str, path: str) -> dict[str, Any]:
    """Parse a performance record in JSON or YAML into a dictionary."""
    suffix = Path(path).suffix.lower()
    if suffix == ".json":
        parsed = json.loads(text)
    else:
        raw_lines: list[tuple[int, str]] = []
        for raw in text.splitlines():
            cleaned = _strip_yaml_comment(raw)
            if not cleaned.strip():
                continue
            raw_lines.append((len(cleaned) - len(cleaned.lstrip(" ")), cleaned.strip()))
        parsed, _ = _parse_yaml_block(lines=raw_lines, start=0, min_indent=0) if raw_lines else ({}, 0)
    if not isinstance(parsed, dict):
        raise TypeError(f"{path}: expected mapping at root of performance record")
    return parsed


def _clean_budget_ref(token: str) -> str:
    return token.strip().strip("'\"").strip("[]{},").lstrip("./")


def extract_budget_cited_records(text: str) -> set[str]:
    """Find dated measurement record paths cited in budgets/profiles YAML (scalar, inline map/list, block list)."""
    found: set[str] = set()
    lines = text.splitlines()
    inline_list_re = re.compile(r"\b(?:cites|record|measurement)\s*:\s*\[([^\]]*)\]")
    scalar_re = re.compile(r"\b(?:cites|record|measurement)\s*:\s*([^\s,}\]#\[]+)")
    block_key_re = re.compile(r"^(\s*)(?:-\s+)?(?:cites|record|measurement)\s*:\s*(?:#.*)?$")

    for idx, line in enumerate(lines):
        cleaned = _strip_yaml_comment(line)
        for list_match in inline_list_re.finditer(cleaned):
            for part in list_match.group(1).split(","):
                ref = _clean_budget_ref(part)
                if "measurements/" in ref:
                    found.add(ref)
        for scalar_match in scalar_re.finditer(cleaned):
            ref = _clean_budget_ref(scalar_match.group(1))
            if "measurements/" in ref:
                found.add(ref)
        block_match = block_key_re.match(cleaned)
        if block_match:
            key_indent = len(block_match.group(1))
            j = idx + 1
            while j < len(lines):
                sub = _strip_yaml_comment(lines[j])
                if not sub.strip():
                    j += 1
                    continue
                sub_indent = len(sub) - len(sub.lstrip(" "))
                stripped = sub.strip()
                if sub_indent <= key_indent or not stripped.startswith("- "):
                    break
                ref = _clean_budget_ref(stripped[2:])
                if "measurements/" in ref:
                    found.add(ref)
                j += 1
    return found


def parse_report_range(report_path: Path, expected_repo: str) -> tuple[ChainEntry | None, list[str]]:
    """Parse filename and - Range: header line from one report file."""
    errors: list[str] = []
    fname_match = REPORT_FILENAME_RE.match(report_path.name)
    if not fname_match:
        errors.append(
            f"{expected_repo}/{report_path.name}: filename must match <YYYY-MM-DD>-<to7>.md"
        )
        return None, errors
    date_part, to7 = fname_match.group(1), fname_match.group(2)

    lines = report_path.read_text(encoding="utf-8").splitlines()
    range_line = next((line for line in lines[:6] if line.startswith("- Range:")), None)
    if range_line is None:
        errors.append(f"{expected_repo}/{report_path.name}: missing '- Range:' header line")
        return None, errors
    match = RANGE_LINE_RE.match(range_line)
    if not match:
        errors.append(
            f"{expected_repo}/{report_path.name}: invalid '- Range:' format (expected '<repo> <from>..<to>')"
        )
        return None, errors
    repo_name, range_from, range_to = match.group(1), match.group(2), match.group(3)
    if repo_name != expected_repo:
        errors.append(
            f"{expected_repo}/{report_path.name}: Range repo '{repo_name}' does not match folder '{expected_repo}'"
        )
    if not range_to.startswith(to7):
        errors.append(
            f"{expected_repo}/{report_path.name}: filename short SHA '{to7}' does not match Range end '{range_to[:7]}'"
        )
    return ChainEntry(repo=expected_repo, path=report_path, date=date_part, range_from=range_from, range_to=range_to), errors


def resolve_chain(reports_dir: Path, repo: str) -> tuple[list[ChainEntry], list[str]]:
    """Order reports in a repository chain from 'root' and report any gaps or forks."""
    repo_dir = reports_dir / repo
    if not repo_dir.exists():
        return [], []
    report_files = sorted(repo_dir.glob("*.md"))
    if not report_files:
        return [], []

    entries: list[ChainEntry] = []
    errors: list[str] = []
    for path in report_files:
        entry, parse_errs = parse_report_range(report_path=path, expected_repo=repo)
        errors.extend(parse_errs)
        if entry is not None:
            entries.append(entry)

    by_from: dict[str, list[ChainEntry]] = {}
    for entry in entries:
        by_from.setdefault(entry.range_from, []).append(entry)

    ordered: list[ChainEntry] = []
    visited: set[Path] = set()
    if "root" not in by_from:
        first_from = entries[0].range_from if entries else "none"
        errors.append(f"{repo}: chain gap — first report must start at root (found {first_from})")
        return entries, errors

    cursor = "root"
    seen_ends: set[str] = set()
    while cursor in by_from:
        candidates = by_from[cursor]
        if len(candidates) > 1:
            names = ", ".join(c.path.name for c in candidates)
            errors.append(f"{repo}: chain fork at {cursor} ({names})")
            break
        current = candidates[0]
        if current.range_to in seen_ends:
            errors.append(f"{repo}: chain cycle at {current.range_to} ({current.path.name})")
            break
        seen_ends.add(current.range_to)
        ordered.append(current)
        visited.add(current.path)
        cursor = current.range_to

    remaining = [entry for entry in entries if entry.path not in visited]
    for entry in remaining:
        errors.append(
            f"{repo}: chain gap — {entry.path.name} starts at {entry.range_from}, expected {cursor}"
        )
    return ordered, errors
