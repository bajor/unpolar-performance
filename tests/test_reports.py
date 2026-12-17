"""Behavioral (@task-P01a @agent) and architecture tests for PERF-12 multi-repo reports."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build
import check_reports
import check_site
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


def _git(repo_dir: Path, *args: str, date_iso: str | None = None) -> str:
    env = dict(GIT_ENV)
    if date_iso is not None:
        env["GIT_AUTHOR_DATE"] = date_iso
        env["GIT_COMMITTER_DATE"] = date_iso
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout.strip()


def _init_git_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    _git(repo_dir, "init", "-b", "main")


def _commit_files(repo_dir: Path, files: dict[str, str], message: str, date_iso: str) -> str:
    for rel, content in files.items():
        target = repo_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(repo_dir, "add", "-A")
    _git(repo_dir, "commit", "-m", message, date_iso=date_iso)
    return _git(repo_dir, "rev-parse", "HEAD")


def _build_fixture_repo(repo_dir: Path) -> dict[str, str]:
    """Create a 3-commit fixture 'unpolar' checkout with baseline, code change, regression, and improvement."""
    _init_git_repo(repo_dir)
    c1 = _commit_files(
        repo_dir,
        {
            "src/scroll.swift": "func loadPage() {\n    let limit = 20\n    fetch(limit: limit)\n}\n",
            "performance/measurements/2026-12-01-base.json": json.dumps(
                {
                    "measured_commit": "0" * 40,
                    "device_or_host": "floor-ipad",
                    "workload": "scroll-x",
                    "outcome": "pass",
                    "values": [
                        {
                            "metric": "item_latency_p95_ms",
                            "statistic": "p95",
                            "unit": "ms",
                            "value": 100.0,
                            "command": "make perf-scroll",
                            "threshold_pct": 10,
                        }
                    ],
                },
                indent=2,
            )
            + "\n",
        },
        message="Initial scroll baseline\n\nEntire-Checkpoint: cp-0001",
        date_iso="2026-12-01T10:00:00Z",
    )
    base_rec_text = (
        json.dumps(
            {
                "measured_commit": c1,
                "device_or_host": "floor-ipad",
                "workload": "scroll-x",
                "outcome": "pass",
                "values": [
                    {
                        "metric": "item_latency_p95_ms",
                        "statistic": "p95",
                        "unit": "ms",
                        "value": 100.0,
                        "command": "make perf-scroll",
                        "threshold_pct": 10,
                    },
                    {
                        "metric": "peak_footprint_mb",
                        "statistic": "peak",
                        "unit": "MB",
                        "value": 120.0,
                        "command": "make perf-scroll",
                        "threshold_pct": 5,
                    },
                ],
            },
            indent=2,
        )
        + "\n"
    )
    c2 = _commit_files(
        repo_dir,
        {"performance/measurements/2026-12-01-base.json": base_rec_text},
        message="Fix baseline commit SHA in record",
        date_iso="2026-12-02T10:00:00Z",
    )
    c3 = _commit_files(
        repo_dir,
        {
            "src/scroll.swift": "func loadPage() {\n    let limit = 2000\n    fetch(limit: limit)\n}\n",
            "performance/profiles/2026-12-05-scroll.txt": "62.4% ScrollFeed.loadPage (UnpolarCore)\n18.1% JSONDecoder.decode (Foundation)\n",
            "perf/budgets.yaml": "decision_runtime:\n  item_latency_p95_max_ms:\n    value: 5000\n    cites: performance/measurements/2026-12-05-run.json\n",
            "performance/measurements/2026-12-05-run.json": json.dumps(
                {
                    "measured_commit": "PENDING",
                    "device_or_host": "floor-ipad",
                    "workload": "scroll-x",
                    "outcome": "fail",
                    "cause": {
                        "commit": "PENDING",
                        "method": "rerun at parent commit",
                        "finding": "paging read 2000 items instead of 20",
                        "profile": "performance/profiles/2026-12-05-scroll.txt",
                    },
                    "values": [
                        {
                            "metric": "item_latency_p95_ms",
                            "statistic": "p95",
                            "unit": "ms",
                            "value": 125.0,
                            "command": "make perf-scroll",
                            "threshold_pct": 10,
                            "baseline_record": "performance/measurements/2026-12-01-base.json",
                            "baseline_value": 100.0,
                        },
                        {
                            "metric": "peak_footprint_mb",
                            "statistic": "peak",
                            "unit": "MB",
                            "value": 100.0,
                            "command": "make perf-scroll",
                            "threshold_pct": 5,
                            "baseline_record": "performance/measurements/2026-12-01-base.json",
                            "baseline_value": 120.0,
                        },
                    ],
                },
                indent=2,
            )
            + "\n",
        },
        message="Increase scroll paging window",
        date_iso="2026-12-05T10:00:00Z",
    )
    # Record a final commit where measured_commit points at c3 accurately.
    run_rec = json.loads((repo_dir / "performance/measurements/2026-12-05-run.json").read_text(encoding="utf-8"))
    run_rec["measured_commit"] = c3
    run_rec["cause"]["commit"] = c3
    c4 = _commit_files(
        repo_dir,
        {"performance/measurements/2026-12-05-run.json": json.dumps(run_rec, indent=2) + "\n"},
        message="Record run measured commit",
        date_iso="2026-12-05T11:00:00Z",
    )
    return {"c1": c1, "c2": c2, "c3": c3, "c4": c4}


def _make_simple_report(
    *,
    reports_dir: Path,
    repo: str,
    date: str,
    range_from: str,
    range_to: str,
    rows: list[dict[str, str]],
    extra_sections: str = "",
    path_body: str = "- **[verified]** Range recorded.",
    changes_body: str = "",
    regressions_body: str = "None",
    improvements_body: str = "None",
    failed_body: str = "None",
    charts_body: str = "None",
    write_csv: bool = True,
) -> Path:
    if write_csv:
        report_metrics.upsert_range_rows(
            reports_dir=reports_dir,
            repo=repo,
            range_from=range_from,
            range_to=range_to,
            new_rows=rows,
        )
    distinct_recs = {
        r["record_path"] for r in rows if report_schema.parse_special_record_path(r.get("record_path", ""))[0] is None
    }
    changes_text = changes_body or f"- `{range_to[:7]}` Fixture commit (**[verified]** `{range_to[:7]}`): rows recorded."
    report_text = (
        f"# {date}: {repo} fixture report\n\n"
        f"- Range: {repo} {range_from}..{range_to}\n"
        f"- Records: {len(distinct_recs)} records, {len(rows)} rows\n\n"
        f"## Path\n\n{path_body}\n\n"
        f"## Changes\n\n{changes_text}\n\n"
        f"## Regressions\n\n{regressions_body}\n\n"
        f"## Improvements\n\n{improvements_body}\n\n"
        f"## Failed and blocked\n\n{failed_body}\n\n"
        f"## Charts\n\n{charts_body}\n"
        f"{extra_sections}"
    )
    target = reports_dir / repo / f"{date}-{range_to[:7]}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report_text, encoding="utf-8")
    return target


def _row(
    *,
    repo: str,
    range_from: str,
    range_to: str,
    idx: int = 1,
    record_path: str = "performance/measurements/r1.json",
    measured_commit: str | None = None,
    device: str = "floor-ipad",
    workload: str = "scroll-x",
    metric: str = "item_latency_p95_ms",
    statistic: str = "p95",
    unit: str = "ms",
    direction: str = "lower",
    value: str = "100.0",
    baseline_value: str = "",
    baseline_record: str = "",
    delta_pct: str = "",
    threshold_pct: str = "10",
    outcome: str = "pass",
    verdict: str = "new baseline",
) -> dict[str, str]:
    return {
        "row_id": f"{repo}:{range_to[:7]}:{idx}",
        "range_from": range_from,
        "range_to": range_to,
        "author_date_utc": "2026-12-05T10:00:00Z",
        "record_path": record_path,
        "measured_commit": measured_commit if measured_commit is not None else range_to,
        "device_or_host": device,
        "workload_or_command": workload,
        "metric": metric,
        "statistic": statistic,
        "unit": unit,
        "direction": direction,
        "value": value,
        "baseline_value": baseline_value,
        "baseline_record": baseline_record,
        "delta_pct": delta_pct,
        "threshold_pct": threshold_pct,
        "outcome": outcome,
        "verdict": verdict,
    }


class ReportsBehaviorTest(unittest.TestCase):
    """@task-P01a @agent behavioral checks B1-B8 and architecture checks A1-A2."""

    def test_b1_gap_in_repo_a_fails_only_repo_a_and_passes_repo_b(self) -> None:
        """@task-P01a @agent B1: Gap in A's chain fails --covers A naming gap while --covers B passes."""
        a1, a2, a3 = "a" * 40, "b" * 40, "c" * 40
        b1, b2 = "d" * 40, "e" * 40
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-01",
                range_from="root",
                range_to=a1,
                rows=[_row(repo="unpolar", range_from="root", range_to=a1)],
            )
            # Intentional gap: starts at a2 instead of a1.
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from=a2,
                range_to=a3,
                rows=[_row(repo="unpolar", range_from=a2, range_to=a3)],
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar-inference",
                date="2026-12-01",
                range_from="root",
                range_to=b1,
                rows=[_row(repo="unpolar-inference", range_from="root", range_to=b1, record_path="docs/measurements/history/h1.json")],
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar-inference",
                date="2026-12-05",
                range_from=b1,
                range_to=b2,
                rows=[_row(repo="unpolar-inference", range_from=b1, range_to=b2, record_path="docs/measurements/history/h2.json")],
            )

            _, errs_a = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", covers_sha=a3)
            _, errs_b = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar-inference", covers_sha=b2)
            _, errs_uncovered = check_reports.check_repo(
                reports_dir=reports_dir, repo="unpolar-inference", covers_sha="f" * 40
            )
            cli_a = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "check_reports.py"), "--reports-dir", str(reports_dir), "--covers", "unpolar", a3],
                capture_output=True,
                text=True,
                check=False,
            )
            cli_b = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "check_reports.py"), "--reports-dir", str(reports_dir), "--covers", "unpolar-inference", b2],
                capture_output=True,
                text=True,
                check=False,
            )
            cli_last = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "check_reports.py"), "--reports-dir", str(reports_dir), "--last-end", "unpolar-inference"],
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertTrue(any("unpolar" in e and "gap" in e for e in errs_a), errs_a)
        self.assertEqual(errs_b, [])
        self.assertTrue(any("unpolar-inference" in e and "not covered" in e for e in errs_uncovered), errs_uncovered)
        self.assertEqual(cli_a.returncode, 1)
        self.assertIn("gap", cli_a.stdout)
        self.assertEqual(cli_b.returncode, 0, cli_b.stdout + cli_b.stderr)
        self.assertEqual(cli_last.returncode, 0, cli_last.stderr)
        self.assertEqual(cli_last.stdout.strip(), b2)

    def test_b2_report_without_metrics_rows_fails_naming_report(self) -> None:
        """@task-P01a @agent B2: Report with zero metrics rows fails naming the report."""
        sha = "1" * 40
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[],
                write_csv=False,
            )
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")

        self.assertTrue(any("2026-12-05-1111111.md" in e and "no metrics rows" in e for e in errs), errs)

    def test_b3_extra_section_and_extra_column_each_fail_naming_them(self) -> None:
        """@task-P01a @agent B3: ## Cost section and tokens CSV column each fail naming them."""
        sha = "2" * 40
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[_row(repo="unpolar", range_from="root", range_to=sha)],
                extra_sections="\n## Cost\n\nAgent cost: 123 tokens.\n",
            )
            _, errs_sec = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")

        self.assertTrue(any("Cost" in e for e in errs_sec), errs_sec)

        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[_row(repo="unpolar", range_from="root", range_to=sha)],
            )
            csv_path = reports_dir / "metrics" / "unpolar.csv"
            lines = csv_path.read_text(encoding="utf-8").splitlines()
            lines[0] = lines[0] + ",tokens"
            lines[1] = lines[1] + ",500"
            csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            _, errs_col = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")

        self.assertTrue(any("tokens" in e for e in errs_col), errs_col)

    def test_b4_contradictory_verdict_missing_regression_and_wrong_section_fail(self) -> None:
        """@task-P01a @agent B4: Bad verdict, unlisted regression row, and cross-verdict write-up fail."""
        sha = "3" * 40
        reg_row = _row(
            repo="unpolar",
            range_from="root",
            range_to=sha,
            idx=1,
            value="120.0",
            baseline_value="100.0",
            baseline_record="performance/measurements/base.json",
            delta_pct="+20.0",
            threshold_pct="10",
            verdict="regression",
        )
        # 1) Contradictory verdict (120 vs 100 with threshold 10 is regression, not improvement)
        bad_verdict_row = dict(reg_row, verdict="improvement")
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[bad_verdict_row],
            )
            _, errs_verdict = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
        self.assertTrue(any("unpolar:3333333:1" in e and "contradicts" in e for e in errs_verdict), errs_verdict)

        # 2) Regression row missing from ## Regressions
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[reg_row],
                regressions_body="None",
            )
            _, errs_missing = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
        self.assertTrue(any("unpolar:3333333:1" in e and "missing" in e for e in errs_missing), errs_missing)

        # 3) ## Improvements write-up naming a regression row
        wrong_wu = (
            "### Wrong section\n\n"
            "- Rows: unpolar:3333333:1\n"
            f"- Commits: `{sha[:7]}` **[verified]**\n"
            "- Why: test **[interpretation]**\n"
            f"- Reproduce: `git checkout {sha[:7]} && make perf-scroll`\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[reg_row],
                regressions_body=wrong_wu,
                improvements_body=wrong_wu,
            )
            _, errs_cross = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
        self.assertTrue(
            any("unpolar:3333333:1" in e and "Improvements" in e and "regression" in e for e in errs_cross),
            errs_cross,
        )

    def test_b5_blocked_no_record_and_unclassified_rows_pass(self) -> None:
        """@task-P01a @agent B5: blocked/no record with reason and unclassified (threshold none) pass."""
        s1, s2 = "4" * 40, "5" * 40
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            no_rec_row = _row(
                repo="unpolar",
                range_from="root",
                range_to=s1,
                idx=1,
                record_path="no record: evidence-only range",
                measured_commit="",
                device="",
                workload="",
                metric="",
                statistic="",
                unit="",
                direction="none",
                value="",
                threshold_pct="none",
                outcome="none",
                verdict="none",
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-01",
                range_from="root",
                range_to=s1,
                rows=[no_rec_row],
            )
            blocked_row = _row(
                repo="unpolar",
                range_from=s1,
                range_to=s2,
                idx=1,
                record_path="blocked: floor-ipad offline during run",
                value="",
                threshold_pct="none",
                outcome="blocked",
                verdict="none",
            )
            unclassified_row = _row(
                repo="unpolar",
                range_from=s1,
                range_to=s2,
                idx=2,
                record_path="performance/measurements/r2.json",
                metric="thermal_state",
                statistic="max",
                unit="state",
                direction="none",
                value="1",
                baseline_value="1",
                baseline_record="performance/measurements/r1.json",
                delta_pct="",
                threshold_pct="none",
                outcome="pass",
                verdict="unclassified",
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from=s1,
                range_to=s2,
                rows=[blocked_row, unclassified_row],
                failed_body="- `unpolar:5555555:1`: blocked: floor-ipad offline during run.",
            )
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")

        self.assertEqual(errs, [])

    def test_b6_site_build_lists_reports_newest_first_with_charts_and_main_links_raporty(self) -> None:
        """@task-P01a @agent B6: raporty.html lists each repo newest first with file and chart links; index links it."""
        u1, u2, i1 = "a" * 40, "b" * 40, "c" * 40
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            site_out = Path(tmp) / "site"
            r1 = [_row(repo="unpolar", range_from="root", range_to=u1)]
            r2 = [_row(repo="unpolar", range_from=u1, range_to=u2, value="95.0")]
            ri = [_row(repo="unpolar-inference", range_from="root", range_to=i1, record_path="docs/measurements/history/h1.json")]

            report_metrics.upsert_range_rows(reports_dir=reports_dir, repo="unpolar", range_from="root", range_to=u1, new_rows=r1)
            report_metrics.upsert_range_rows(reports_dir=reports_dir, repo="unpolar", range_from=u1, range_to=u2, new_rows=r2)
            report_metrics.upsert_range_rows(reports_dir=reports_dir, repo="unpolar-inference", range_from="root", range_to=i1, new_rows=ri)
            u_charts = report_charts.write_charts(repo="unpolar", reports_dir=reports_dir)
            i_charts = report_charts.write_charts(repo="unpolar-inference", reports_dir=reports_dir)

            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-01",
                range_from="root",
                range_to=u1,
                rows=r1,
                charts_body=f"![unpolar latency](charts/{u_charts[0].name})",
                write_csv=False,
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-06",
                range_from=u1,
                range_to=u2,
                rows=r2,
                charts_body=f"![unpolar latency](charts/{u_charts[0].name})",
                write_csv=False,
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar-inference",
                date="2026-12-04",
                range_from="root",
                range_to=i1,
                rows=ri,
                charts_body=f"![inference latency](charts/{i_charts[0].name})",
                write_csv=False,
            )

            build.build(out=site_out, reports=reports_dir)
            raporty_html = (site_out / "raporty.html").read_text(encoding="utf-8")
            index_html = (site_out / "index.html").read_text(encoding="utf-8")
            site_problems = check_site.check(site_out)

        self.assertEqual(site_problems, [])
        self.assertIn('href="raporty.html"', index_html)
        self.assertLess(raporty_html.index("2026-12-06-bbbbbbb.md"), raporty_html.index("2026-12-01-aaaaaaa.md"))
        self.assertIn(f"reports/unpolar/charts/{u_charts[0].name}", raporty_html)
        self.assertIn("reports/unpolar-inference/2026-12-04-ccccccc.md", raporty_html)
        self.assertIn(f"reports/unpolar-inference/charts/{i_charts[0].name}", raporty_html)

    def test_b7_source_verification_catches_missing_record_mismatch_commit_excerpt_reproduce(self) -> None:
        """@task-P01a @agent B7: --source fails missing record, value drift, omitted commit, bad excerpt, bad Reproduce."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "src_repo"
            reports_dir = tmp_path / "reports"
            shas = _build_fixture_repo(checkout)

            # Report 1: root..c2 (baseline)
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
                    f"- `{shas['c1'][:7]}` Initial scroll baseline (checkpoint `cp-0001`, **[verified]** `{shas['c1'][:7]}`): `{r1_rows[0]['row_id']}`.\n"
                    f"- `{shas['c2'][:7]}` Fix baseline commit SHA (**[verified]** `{shas['c2'][:7]}`): `{r1_rows[0]['row_id']}`."
                ),
                write_csv=False,
            )

            # Report 2: c2..c4 (regression + improvement + profile excerpt + budget-cited record)
            _, r2_rows = report_metrics.write_metrics(
                repo="unpolar", checkout=checkout, reports_dir=reports_dir, range_from=shas["c2"], range_to=shas["c4"]
            )
            written_charts = report_charts.write_charts(repo="unpolar", reports_dir=reports_dir)
            reg_id = next(r["row_id"] for r in r2_rows if r["verdict"] == "regression")
            imp_id = next(r["row_id"] for r in r2_rows if r["verdict"] == "improvement")
            repro_good = (
                f"`git checkout {shas['c1'][:7]} && make perf-scroll`; "
                f"`git checkout {shas['c3'][:7]} && make perf-scroll`"
            )
            valid_reg_wu = (
                "### Scroll paging slowed item latency\n\n"
                f"- Rows: {reg_id}\n"
                f"- Commits: `{shas['c3'][:7]}` **[verified]**\n"
                "- Why: paging read 2000 items instead of 20 **[verified]**\n"
                f"- Reproduce: {repro_good}\n\n"
                f"Source: git show {shas['c3'][:7]} -- src/scroll.swift\n"
                "```diff\n"
                "-    let limit = 20\n"
                "+    let limit = 2000\n"
                "```\n\n"
                "Source: profile performance/profiles/2026-12-05-scroll.txt\n"
                "```log\n"
                "62.4% ScrollFeed.loadPage (UnpolarCore)\n"
                "```\n"
            )
            valid_imp_wu = (
                "### Peak memory dropped\n\n"
                f"- Rows: {imp_id}\n"
                f"- Commits: `{shas['c3'][:7]}` **[verified]**\n"
                "- Why: lower retained buffers **[verified]**\n"
                f"- Reproduce: {repro_good}\n"
            )
            rep2_path = _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from=shas["c2"],
                range_to=shas["c4"],
                rows=r2_rows,
                path_body=(
                    f"- **[verified]** `{shas['c3'][:7]}` increased scroll latency (`{reg_id}`), "
                    f"reduced memory (`{imp_id}`), and added budget-cited record "
                    "`performance/measurements/2026-12-05-run.json`."
                ),
                changes_body=(
                    f"- `{shas['c3'][:7]}` Increase scroll paging window (**[verified]** `{shas['c3'][:7]}`): `{reg_id}`, `{imp_id}`.\n"
                    f"- `{shas['c4'][:7]}` Record run measured commit (**[verified]** `{shas['c4'][:7]}`): no record measured it."
                ),
                regressions_body=valid_reg_wu,
                improvements_body=valid_imp_wu,
                failed_body=f"- `{reg_id}` (`performance/measurements/2026-12-05-run.json`, fail): fixed later.",
                charts_body="\n".join(f"![chart](charts/{p.name})" for p in written_charts),
                write_csv=False,
            )

            # Baseline valid check with --source MUST pass cleanly.
            _, errs_ok = check_reports.check_repo(
                reports_dir=reports_dir, repo="unpolar", source=checkout, covers_sha=shas["c4"]
            )
            self.assertEqual(errs_ok, [])

            orig_rep2 = rep2_path.read_text(encoding="utf-8")
            csv_path = reports_dir / "metrics" / "unpolar.csv"
            orig_csv = csv_path.read_text(encoding="utf-8")

            # (a) Commit missing from ## Changes
            rep2_path.write_text(
                orig_rep2.replace(f"- `{shas['c4'][:7]}` Record run measured commit (**[verified]** `{shas['c4'][:7]}`): no record measured it.", ""),
                encoding="utf-8",
            )
            _, errs_commit = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", source=checkout)
            self.assertTrue(any(shas["c4"][:7] in e and "Changes" in e for e in errs_commit), errs_commit)

            # (b) Excerpt not contiguous in source
            rep2_path.write_text(orig_rep2.replace("+    let limit = 2000", "+    let limit = 9999"), encoding="utf-8")
            _, errs_ex = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", source=checkout)
            self.assertTrue(any("contiguous" in e for e in errs_ex), errs_ex)

            # (c) Reproduce omits baseline measured commit (c1)
            rep2_path.write_text(
                orig_rep2.replace(f"git checkout {shas['c1'][:7]} && make perf-scroll", "make perf-scroll"),
                encoding="utf-8",
            )
            _, errs_repro = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", source=checkout)
            self.assertTrue(any(shas["c1"][:7] in e and "Reproduce" in e for e in errs_repro), errs_repro)

            # (d) Row whose value differs from cited record
            rep2_path.write_text(orig_rep2, encoding="utf-8")
            csv_path.write_text(orig_csv.replace(",125.0,", ",130.0,"), encoding="utf-8")
            _, errs_val = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", source=checkout)
            self.assertTrue(any(reg_id in e and "differs" in e for e in errs_val), errs_val)

            # (e) Added performance record with no rows in CSV
            csv_path.write_text(orig_csv, encoding="utf-8")
            extra_rec = _commit_files(
                checkout,
                {
                    "performance/measurements/2026-12-05-uncited.json": json.dumps(
                        {
                            "measured_commit": shas["c4"],
                            "device_or_host": "floor-ipad",
                            "outcome": "pass",
                            "values": [
                                {
                                    "metric": "launch_ms",
                                    "statistic": "p95",
                                    "unit": "ms",
                                    "value": 50.0,
                                    "command": "make perf-launch",
                                    "threshold_pct": 10,
                                }
                            ],
                        }
                    )
                },
                message="Add uncited record",
                date_iso="2026-12-05T12:00:00Z",
            )
            # Create a report covering c4..extra_rec that claims 'no record' instead of citing the added record.
            nr_row = _row(
                repo="unpolar",
                range_from=shas["c4"],
                range_to=extra_rec,
                record_path="no record: falsely omitted",
                measured_commit="",
                device="",
                workload="",
                metric="",
                statistic="",
                unit="",
                direction="none",
                value="",
                threshold_pct="none",
                outcome="none",
                verdict="none",
            )
            _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from=shas["c4"],
                range_to=extra_rec,
                rows=[nr_row],
                changes_body=f"- `{extra_rec[:7]}` Add uncited record (**[verified]** `{extra_rec[:7]}`): no record measured it.",
            )
            _, errs_uncited = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar", source=checkout)
            self.assertTrue(
                any("2026-12-05-uncited.json" in e and "no metrics rows" in e for e in errs_uncited),
                errs_uncited,
            )

    def test_b8_writeup_fields_duplicates_excerpts_identifiers_screenshots_and_unknown_pass(self) -> None:
        """@task-P01a @agent B8: Missing Why/Reproduce, dup rows, >20 lines, missing source, PII, PNG fail; valid passes."""
        sha = "7" * 40
        reg_row = _row(
            repo="unpolar",
            range_from="root",
            range_to=sha,
            idx=1,
            value="120.0",
            baseline_value="100.0",
            baseline_record="performance/measurements/base.json",
            delta_pct="+20.0",
            threshold_pct="10",
            verdict="regression",
        )
        imp_row = _row(
            repo="unpolar",
            range_from="root",
            range_to=sha,
            idx=2,
            metric="peak_footprint_mb",
            statistic="peak",
            unit="MB",
            value="90.0",
            baseline_value="110.0",
            baseline_record="performance/measurements/base.json",
            delta_pct="-18.2",
            threshold_pct="5",
            verdict="improvement",
        )
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            report_metrics.upsert_range_rows(
                reports_dir=reports_dir, repo="unpolar", range_from="root", range_to=sha, new_rows=[reg_row, imp_row]
            )
            charts = report_charts.write_charts(repo="unpolar", reports_dir=reports_dir)

            # 1) Valid complete report with 20-line excerpt containing full SHA, helper SVG, and unknown Commits/Why -> PASS
            lines_20 = "\n".join([f"let sha_{i} = \"{sha}\"" for i in range(20)])
            good_reg = (
                "### Unknown regression cause\n\n"
                "- Rows: unpolar:7777777:1\n"
                f"- Commits: unknown ({sha[:7]}..{sha[:7]})\n"
                "- Why: unknown (tried rerun at parent commit)\n"
                f"- Reproduce: `git checkout {sha[:7]} && make perf-scroll`\n\n"
                f"Source: src/app.swift at {sha[:7]}\n"
                f"```swift\n{lines_20}\n```\n"
            )
            good_imp = (
                "### Footprint drop\n\n"
                "- Rows: unpolar:7777777:2\n"
                f"- Commits: `{sha[:7]}` **[verified]**\n"
                "- Why: trimmed buffer **[verified]**\n"
                f"- Reproduce: `git checkout {sha[:7]} && make perf-scroll`\n"
            )
            rep_path = _make_simple_report(
                reports_dir=reports_dir,
                repo="unpolar",
                date="2026-12-05",
                range_from="root",
                range_to=sha,
                rows=[reg_row, imp_row],
                regressions_body=good_reg,
                improvements_body=good_imp,
                charts_body=f"![chart](charts/{charts[0].name})",
                write_csv=False,
            )
            _, errs_good = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertEqual(errs_good, [])
            good_text = rep_path.read_text(encoding="utf-8")

            # 2) Regression write-up without - Why:
            rep_path.write_text(good_text.replace("- Why: unknown (tried rerun at parent commit)\n", ""), encoding="utf-8")
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertTrue(any("- Why:" in e and "Unknown regression cause" in e for e in errs), errs)

            # 3) Improvement write-up without - Reproduce:
            rep_path.write_text(
                good_text.replace(
                    "- Why: trimmed buffer **[verified]**\n"
                    f"- Reproduce: `git checkout {sha[:7]} && make perf-scroll`\n",
                    "- Why: trimmed buffer **[verified]**\n",
                ),
                encoding="utf-8",
            )
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertTrue(any("- Reproduce:" in e and "Footprint drop" in e for e in errs), errs)

            # 4) Regression row on Rows lines of two write-ups
            dup_reg = good_reg + "\n### Duplicate write-up\n\n- Rows: unpolar:7777777:1\n- Commits: unknown\n- Why: unknown\n- Reproduce: `make perf`\n"
            rep_path.write_text(good_text.replace(good_reg, dup_reg), encoding="utf-8")
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertTrue(any("unpolar:7777777:1" in e and "multiple" in e for e in errs), errs)

            # 5) 21-line excerpt
            rep_path.write_text(good_text.replace(lines_20, lines_20 + "\nlet extra = 21"), encoding="utf-8")
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertTrue(any("21 lines" in e for e in errs), errs)

            # 6) Excerpt without Source: line
            rep_path.write_text(good_text.replace(f"Source: src/app.swift at {sha[:7]}\n", ""), encoding="utf-8")
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertTrue(any("Source:" in e for e in errs), errs)

            # 7) Excerpt with /Users/<name>/ path
            rep_path.write_text(good_text.replace(f'let sha_0 = "{sha}"', 'let p = "/Users/alice/project"'), encoding="utf-8")
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertTrue(any("home directory path" in e for e in errs), errs)

            # 8) Excerpt with UUID
            rep_path.write_text(
                good_text.replace(f'let sha_0 = "{sha}"', 'let id = "123e4567-e89b-12d3-a456-426614174000"'),
                encoding="utf-8",
            )
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertTrue(any("UUID" in e for e in errs), errs)

            # 9) PNG screenshot image
            rep_path.write_text(good_text.replace(f"charts/{charts[0].name}", "instruments.png"), encoding="utf-8")
            _, errs = check_reports.check_repo(reports_dir=reports_dir, repo="unpolar")
            self.assertTrue(any("instruments.png" in e for e in errs), errs)

    def test_a1_helpers_run_from_other_checkout_and_write_only_inside_unpolar_performance(self) -> None:
        """@task-P01a @agent A1: Helpers invoked from another checkout write exclusively into unpolar-performance."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "other_repo"
            perf_reports = tmp_path / "unpolar-performance" / "reports"
            shas = _build_fixture_repo(checkout)

            for script, extra_args in (
                ("report_facts.py", ["--repo", "unpolar", "--source", str(checkout), "--from", "root", "--to", shas["c2"], "--reports-dir", str(perf_reports)]),
                ("report_metrics.py", ["--repo", "unpolar", "--source", str(checkout), "--from", "root", "--to", shas["c2"], "--reports-dir", str(perf_reports)]),
                ("report_charts.py", ["--repo", "unpolar", "--reports-dir", str(perf_reports)]),
            ):
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS_DIR / script), *extra_args],
                    cwd=str(checkout),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

            # Source checkout must have zero untracked or modified files.
            self.assertEqual(_git(checkout, "status", "--porcelain"), "")
            written = [p for p in perf_reports.rglob("*") if p.is_file()]
            self.assertTrue(any(p.name == "unpolar.csv" for p in written), written)
            self.assertTrue(any(p.suffix == ".svg" for p in written), written)

    def test_a2_metrics_helper_is_idempotent_across_repeated_runs(self) -> None:
        """@task-P01a @agent A2: Running the metrics helper twice on the same range writes equal rows."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "src_repo"
            reports_dir = tmp_path / "reports"
            shas = _build_fixture_repo(checkout)

            csv_path, rows1 = report_metrics.write_metrics(
                repo="unpolar", checkout=checkout, reports_dir=reports_dir, range_from="root", range_to=shas["c2"]
            )
            first_bytes = csv_path.read_bytes()

            _, rows2 = report_metrics.write_metrics(
                repo="unpolar", checkout=checkout, reports_dir=reports_dir, range_from="root", range_to=shas["c2"]
            )
            second_bytes = csv_path.read_bytes()

        self.assertEqual(rows1, rows2)
        self.assertEqual(first_bytes, second_bytes)

    def test_readme_metric_directions_and_meta_source_commits_schema(self) -> None:
        """@task-P01a: reports/README.md documents every canonical metric direction and meta.json supports source_commits."""
        readme = (Path(__file__).resolve().parent.parent / "reports" / "README.md").read_text(encoding="utf-8")
        for metric in report_schema.METRIC_DIRECTIONS:
            self.assertIn(f"`{metric}`", readme)

        build.validate_meta({"as_of": "2026-12-10", "source_commit": "c644f59", "source_commits": {"unpolar": "abc1234"}})
        with self.assertRaises(SystemExit):
            build.validate_meta({"as_of": "2026-12-10", "source_commit": "c644f59", "source_commits": "invalid"})


if __name__ == "__main__":
    unittest.main()
