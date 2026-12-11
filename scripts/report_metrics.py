"""Write metrics rows for a repository range into reports/metrics/<repo>.csv.

Usage:
  python3 scripts/report_metrics.py --repo <repo> --source <checkout> [--from <sha|root>] [--to <sha|HEAD>]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from report_facts import list_added_records, resolve_range_bounds
from report_schema import (
    DEFAULT_REPORTS_DIR,
    SUPPORTED_REPOS,
    compute_verdict,
    direction_for,
    find_identifiers,
    load_record_text,
    read_csv_rows,
    run_git,
    write_csv_rows,
)


def _str_field(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def _utc_author_date(checkout: Path, sha: str) -> str:
    import datetime as dt

    raw = run_git(checkout=checkout, args=["show", "-s", "--format=%aI", sha]).strip()
    return dt.datetime.fromisoformat(raw).astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def rows_from_record(
    *,
    repo: str,
    range_from: str,
    range_to: str,
    author_date_utc: str,
    record_path: str,
    record: dict[str, Any],
    start_index: int,
) -> list[dict[str, str]]:
    """Build deterministic CSV rows for every value in one performance record."""
    to7 = range_to[:7]
    measured_commit = _str_field(record.get("measured_commit") or record.get("commit"))
    if not measured_commit:
        raise ValueError(f"{record_path}: missing measured_commit")
    device_or_host = _str_field(
        record.get("device_or_host") or record.get("device_class") or record.get("host_class") or record.get("device")
    )
    if device_or_host:
        bad_ids = find_identifiers(device_or_host)
        if bad_ids:
            raise ValueError(f"{record_path}: device_or_host holds forbidden identifier: {', '.join(bad_ids)}")
    record_outcome = _str_field(record.get("outcome"), default="none") or "none"
    default_workload = _str_field(record.get("workload"))

    raw_values = record.get("values") if "values" in record else record.get("metrics")
    if not isinstance(raw_values, list) or not raw_values:
        raise ValueError(f"{record_path}: performance record must contain a non-empty 'values' list")

    rows: list[dict[str, str]] = []
    idx = start_index
    for item in raw_values:
        if not isinstance(item, dict):
            raise TypeError(f"{record_path}: value entry must be a mapping")
        row_id = f"{repo}:{to7}:{idx}"
        idx += 1
        metric = _str_field(item.get("metric"))
        statistic = _str_field(item.get("statistic"))
        unit = _str_field(item.get("unit"))
        command = _str_field(item.get("command") or item.get("source"))
        workload = _str_field(item.get("workload")) or default_workload or command
        direction = direction_for(metric)
        outcome = _str_field(item.get("outcome"), default=record_outcome) or "none"

        blocked_reason = _str_field(item.get("blocked_reason"))
        if blocked_reason or _str_field(item.get("status")) == "blocked":
            reason = blocked_reason or _str_field(item.get("reason"))
            if not reason:
                raise ValueError(f"{record_path}: blocked value for '{metric}' requires a reason")
            rows.append(
                {
                    "row_id": row_id,
                    "range_from": range_from,
                    "range_to": range_to,
                    "author_date_utc": author_date_utc,
                    "record_path": f"blocked: {reason}",
                    "measured_commit": measured_commit,
                    "device_or_host": device_or_host,
                    "workload_or_command": workload,
                    "metric": metric,
                    "statistic": statistic,
                    "unit": unit,
                    "direction": direction,
                    "value": "",
                    "baseline_value": "",
                    "baseline_record": "",
                    "delta_pct": "",
                    "threshold_pct": _str_field(item.get("threshold_pct"), default="none") or "none",
                    "outcome": "blocked",
                    "verdict": "none",
                }
            )
            continue

        value_s = _str_field(item.get("value"))
        baseline_rec = _str_field(item.get("baseline_record"))
        baseline_val = _str_field(item.get("baseline_value"))
        threshold_s = _str_field(item.get("threshold_pct"), default="none") or "none"
        delta_pct, verdict = compute_verdict(
            direction=direction,
            value=value_s,
            baseline_value=baseline_val,
            baseline_record=baseline_rec,
            threshold_pct=threshold_s,
            record_path=record_path,
        )
        rows.append(
            {
                "row_id": row_id,
                "range_from": range_from,
                "range_to": range_to,
                "author_date_utc": author_date_utc,
                "record_path": record_path,
                "measured_commit": measured_commit,
                "device_or_host": device_or_host,
                "workload_or_command": workload,
                "metric": metric,
                "statistic": statistic,
                "unit": unit,
                "direction": direction,
                "value": value_s,
                "baseline_value": baseline_val,
                "baseline_record": baseline_rec,
                "delta_pct": delta_pct,
                "threshold_pct": threshold_s,
                "outcome": outcome,
                "verdict": verdict,
            }
        )
    return rows


def build_range_rows(
    *,
    repo: str,
    checkout: Path,
    range_from: str,
    range_to: str,
    no_record_reason: str = "no performance record added in range",
) -> list[dict[str, str]]:
    """Generate all metrics rows for range_from..range_to from source checkout."""
    author_date_utc = _utc_author_date(checkout=checkout, sha=range_to)
    record_paths = list_added_records(checkout=checkout, repo=repo, range_from=range_from, range_to=range_to)
    if not record_paths:
        reason = no_record_reason.strip()
        if not reason:
            raise ValueError("no_record_reason must be non-empty")
        return [
            {
                "row_id": f"{repo}:{range_to[:7]}:1",
                "range_from": range_from,
                "range_to": range_to,
                "author_date_utc": author_date_utc,
                "record_path": f"no record: {reason}",
                "measured_commit": "",
                "device_or_host": "",
                "workload_or_command": "",
                "metric": "",
                "statistic": "",
                "unit": "",
                "direction": "none",
                "value": "",
                "baseline_value": "",
                "baseline_record": "",
                "delta_pct": "",
                "threshold_pct": "none",
                "outcome": "none",
                "verdict": "none",
            }
        ]

    rows: list[dict[str, str]] = []
    next_index = 1
    for record_path in sorted(record_paths):
        raw_text = run_git(checkout=checkout, args=["show", f"{range_to}:{record_path}"])
        record = load_record_text(text=raw_text, path=record_path)
        record_rows = rows_from_record(
            repo=repo,
            range_from=range_from,
            range_to=range_to,
            author_date_utc=author_date_utc,
            record_path=record_path,
            record=record,
            start_index=next_index,
        )
        rows.extend(record_rows)
        next_index += len(record_rows)
    return rows


def upsert_range_rows(
    *,
    reports_dir: Path,
    repo: str,
    range_from: str,
    range_to: str,
    new_rows: list[dict[str, str]],
) -> Path:
    """Idempotently write or replace rows for (range_from, range_to) in reports/metrics/<repo>.csv."""
    csv_path = reports_dir / "metrics" / f"{repo}.csv"
    existing: list[dict[str, str]] = []
    if csv_path.exists():
        _, existing = read_csv_rows(csv_path)

    merged: list[dict[str, str]] = []
    inserted = False
    for row in existing:
        if row.get("range_from") == range_from and row.get("range_to") == range_to:
            if not inserted:
                merged.extend(new_rows)
                inserted = True
            continue
        merged.append(row)
    if not inserted:
        merged.extend(new_rows)

    write_csv_rows(csv_path=csv_path, rows=merged)
    return csv_path


def write_metrics(
    *,
    repo: str,
    checkout: Path,
    reports_dir: Path,
    range_from: str | None = None,
    range_to: str = "HEAD",
    no_record_reason: str = "no performance record added in range",
) -> tuple[Path, list[dict[str, str]]]:
    """Compute and idempotently persist metrics rows for a repository range."""
    resolved_from, resolved_to = resolve_range_bounds(
        checkout=checkout, repo=repo, reports_dir=reports_dir, range_from=range_from, range_to=range_to
    )
    rows = build_range_rows(
        repo=repo,
        checkout=checkout,
        range_from=resolved_from,
        range_to=resolved_to,
        no_record_reason=no_record_reason,
    )
    csv_path = upsert_range_rows(
        reports_dir=reports_dir,
        repo=repo,
        range_from=resolved_from,
        range_to=resolved_to,
        new_rows=rows,
    )
    return csv_path, rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write metrics CSV rows for one repository range.")
    parser.add_argument("--repo", required=True, choices=SUPPORTED_REPOS, help="Target repository name")
    parser.add_argument("--source", type=Path, default=Path("."), help="Path to source repository checkout")
    parser.add_argument("--from", dest="range_from", default=None, help="Range start SHA or 'root' (default: last end)")
    parser.add_argument("--to", dest="range_to", default="HEAD", help="Range end commit ref (default: HEAD)")
    parser.add_argument(
        "--no-record-reason",
        default="no performance record added in range",
        help="Reason recorded when the range added no performance record",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Path to unpolar-performance/reports directory",
    )
    args = parser.parse_args(argv)

    csv_path, rows = write_metrics(
        repo=args.repo,
        checkout=args.source.resolve(),
        reports_dir=args.reports_dir.resolve(),
        range_from=args.range_from,
        range_to=args.range_to,
        no_record_reason=args.no_record_reason,
    )
    print(f"wrote {len(rows)} row(s) to {csv_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
