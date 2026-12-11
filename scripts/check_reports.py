"""Validate PERF-12 performance report chains, metrics rows, excerpts, and charts.

Usage:
  python3 scripts/check_reports.py [--reports-dir <path>]
  python3 scripts/check_reports.py --covers <repo> <sha> [--source <checkout>] [--reports-dir <path>]
  python3 scripts/check_reports.py --last-end <repo> [--reports-dir <path>]
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from report_charts import GENERATOR_ID, render_charts
from report_schema import (
    CSV_COLUMNS,
    DEFAULT_REPORTS_DIR,
    DELTA_TOLERANCE_PCT,
    MAX_EXCERPT_LINES,
    MAX_PATH_BULLETS,
    RECORDS_LINE_RE,
    REQUIRED_SECTIONS,
    SUPPORTED_REPOS,
    VALID_DIRECTIONS,
    VALID_OUTCOMES,
    VALID_VERDICTS,
    ChainEntry,
    compute_verdict,
    direction_for,
    find_identifiers,
    parse_finite_float,
    parse_special_record_path,
    read_csv_rows,
    resolve_chain,
    try_git,
)
from report_source_check import check_report_against_source, extract_commit_shas

FENCE_OPEN_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
SHORT_OR_FULL_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
HTML_IMG_RE = re.compile(r"""<img\b[^>]*\bsrc=["']([^"']+)["']""", re.IGNORECASE)
WRITEUP_LABELS = ("- Rows:", "- Commits:", "- Why:", "- Reproduce:")


def _match_fence_open(line: str) -> tuple[str, int, str] | None:
    """Return (fence_char, fence_len, info_token) for a CommonMark opening fence, else None."""
    match = FENCE_OPEN_RE.match(line)
    if not match:
        return None
    marker, rest = match.group(1), match.group(2)
    if marker[0] == "`" and "`" in rest:
        return None
    stripped = rest.strip()
    info = stripped.split()[0] if stripped else ""
    return marker[0], len(marker), info


def _is_fence_close(line: str, fence_char: str, fence_len: int) -> bool:
    """Return True if line is a CommonMark closing fence matching fence_char and >= fence_len."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > 3:
        return False
    tail = stripped.rstrip()
    return len(tail) >= fence_len and set(tail) == {fence_char}


@dataclass(frozen=True)
class Excerpt:
    """One fenced code block inside a report."""

    line_no: int
    info: str
    source_line: str
    lines: list[str]


@dataclass(frozen=True)
class Writeup:
    """One ### write-up inside ## Regressions or ## Improvements."""

    section: str
    title: str
    rows_line: str
    commits_line: str
    why_line: str
    reproduce_line: str
    row_ids: list[str]


@dataclass(frozen=True)
class ParsedReport:
    """Parsed structure of a single report Markdown file."""

    entry: ChainEntry
    records_count: int | None
    rows_count: int | None
    sections: dict[str, list[str]]
    section_order: list[str]
    excerpts: list[Excerpt]
    images: list[str]
    header_errors: list[str]


def parse_report_file(entry: ChainEntry) -> ParsedReport:
    """Parse header, sections, fenced excerpts, and image references from a report."""
    raw_lines = entry.path.read_text(encoding="utf-8").splitlines()
    header_errors: list[str] = []
    sections: dict[str, list[str]] = {}
    section_order: list[str] = []
    excerpts: list[Excerpt] = []
    images: list[str] = []

    current_section: str | None = None
    header_lines: list[str] = []
    in_fence = False
    fence_char = "`"
    fence_len = 3
    fence_start = 0
    fence_info = ""
    fence_source = ""
    fence_lines: list[str] = []

    for idx, line in enumerate(raw_lines):
        if in_fence:
            if _is_fence_close(line=line, fence_char=fence_char, fence_len=fence_len):
                excerpts.append(
                    Excerpt(line_no=fence_start + 1, info=fence_info, source_line=fence_source, lines=fence_lines)
                )
                in_fence = False
            else:
                fence_lines.append(line)
            if current_section is not None:
                sections[current_section].append(line)
            continue

        fence_open = _match_fence_open(line)
        if fence_open is not None:
            in_fence = True
            fence_char, fence_len, fence_info = fence_open
            fence_start = idx
            fence_source = raw_lines[idx - 1].strip() if idx > 0 else ""
            fence_lines = []
            if current_section is not None:
                sections[current_section].append(line)
            continue

        for img_match in MD_IMAGE_RE.finditer(line):
            images.append(img_match.group(1).strip().split()[0])
        for img_match in HTML_IMG_RE.finditer(line):
            images.append(img_match.group(1).strip())

        if line.startswith("## "):
            name = line[3:].strip()
            current_section = name
            section_order.append(name)
            sections.setdefault(name, [])
            continue

        if current_section is None:
            if line.strip():
                header_lines.append(line)
        else:
            sections[current_section].append(line)

    if in_fence:
        header_errors.append(f"{entry.repo}/{entry.path.name}: unclosed fenced excerpt at line {fence_start + 1}")

    records_count, rows_count = _validate_header_lines(
        label=f"{entry.repo}/{entry.path.name}", header_lines=header_lines, errors=header_errors
    )
    return ParsedReport(
        entry=entry,
        records_count=records_count,
        rows_count=rows_count,
        sections=sections,
        section_order=section_order,
        excerpts=excerpts,
        images=images,
        header_errors=header_errors,
    )


def _validate_header_lines(label: str, header_lines: list[str], errors: list[str]) -> tuple[int | None, int | None]:
    if not header_lines or not header_lines[0].startswith("# "):
        errors.append(f"{label}: report must start with an H1 heading")
        return None, None
    rest = header_lines[1:]
    if len(rest) != 2:
        extra = [ln for ln in rest if not ln.startswith(("- Range:", "- Records:"))]
        detail = f" (unexpected header line: {extra[0]!r})" if extra else ""
        errors.append(f"{label}: expected exactly '- Range:' and '- Records:' header lines{detail}")
    range_ok = len(rest) >= 1 and rest[0].startswith("- Range:")
    if not range_ok:
        errors.append(f"{label}: first header line after H1 must be '- Range:'")
    records_line = rest[1] if len(rest) >= 2 else ""
    rec_match = RECORDS_LINE_RE.match(records_line)
    if not rec_match:
        errors.append(f"{label}: second header line after H1 must match '- Records: <N> records, <M> rows'")
        return None, None
    return int(rec_match.group(1)), int(rec_match.group(2))


def _check_csv_rows(
    *,
    repo: str,
    reports_dir: Path,
    chain: list[ChainEntry],
    seen_row_ids: set[str],
) -> tuple[list[dict[str, str]], list[str]]:
    csv_path = reports_dir / "metrics" / f"{repo}.csv"
    if not csv_path.exists():
        if not chain:
            return [], []
        return [], [f"{repo}/{entry.path.name}: report has no metrics rows (missing metrics/{repo}.csv)" for entry in chain]

    fieldnames, rows = read_csv_rows(csv_path)
    errors: list[str] = []
    expected_cols = list(CSV_COLUMNS)
    extra_cols = [c for c in fieldnames if c not in CSV_COLUMNS]
    missing_cols = [c for c in CSV_COLUMNS if c not in fieldnames]
    for col in extra_cols:
        errors.append(f"metrics/{repo}.csv: unexpected column '{col}' outside fixed format")
    for col in missing_cols:
        errors.append(f"metrics/{repo}.csv: missing required column '{col}'")
    if not extra_cols and not missing_cols and fieldnames != expected_cols:
        errors.append(f"metrics/{repo}.csv: columns are out of order")

    known_ranges = {(e.range_from, e.range_to) for e in chain}
    row_id_re = re.compile(rf"^{re.escape(repo)}:([0-9a-f]{{7}}):([1-9]\d*)$")

    for idx, row in enumerate(rows, start=2):
        rid = (row.get("row_id") or "").strip()
        label = f"metrics/{repo}.csv:{idx} ({rid or 'missing-id'})"
        if row.get("__extra__"):
            errors.append(f"{label}: extra unlabelled column value {row['__extra__']!r}")
        if not rid or not row_id_re.match(rid):
            errors.append(f"{label}: invalid row_id '{rid}' (expected <repo>:<to7>:<n>)")
        elif rid in seen_row_ids:
            errors.append(f"{label}: duplicate row_id '{rid}'")
        else:
            seen_row_ids.add(rid)

        r_from = (row.get("range_from") or "").strip()
        r_to = (row.get("range_to") or "").strip()
        if (r_from, r_to) not in known_ranges:
            errors.append(f"{label}: row range {r_from}..{r_to} matches no report in {repo}")
        elif rid and not rid.startswith(f"{repo}:{r_to[:7]}:"):
            errors.append(f"{label}: row_id short SHA does not match range_to {r_to[:7]}")

        _validate_single_row(label=label, row=row, errors=errors)
    return rows, errors


def _validate_single_row(*, label: str, row: dict[str, str], errors: list[str]) -> None:
    record_path = (row.get("record_path") or "").strip()
    special, reason = parse_special_record_path(record_path)
    if special is not None:
        if not reason:
            errors.append(f"{label}: '{special}' row requires a non-empty reason")
    else:
        if not record_path or record_path.startswith("/") or ".." in Path(record_path).parts:
            errors.append(
                f"{label}: record_path must be a relative path, 'no record: <reason>', or 'blocked: <reason>'"
            )

    device = (row.get("device_or_host") or "").strip()
    for bad in find_identifiers(device):
        errors.append(f"{label}: device_or_host contains forbidden {bad}")

    direction = (row.get("direction") or "").strip()
    metric = (row.get("metric") or "").strip()
    if direction not in VALID_DIRECTIONS:
        errors.append(f"{label}: invalid direction '{direction}'")
    elif special is None and metric:
        expected_dir = direction_for(metric)
        if direction != expected_dir:
            errors.append(f"{label}: direction '{direction}' disagrees with metric '{metric}' ({expected_dir})")

    outcome = (row.get("outcome") or "").strip()
    if outcome not in VALID_OUTCOMES:
        errors.append(f"{label}: invalid outcome '{outcome}'")

    verdict = (row.get("verdict") or "").strip()
    delta_str = (row.get("delta_pct") or "").strip()
    expected_delta, expected_verdict = compute_verdict(
        direction=direction,
        value=row.get("value") or "",
        baseline_value=row.get("baseline_value") or "",
        baseline_record=row.get("baseline_record") or "",
        threshold_pct=row.get("threshold_pct") or "",
        record_path=record_path,
    )
    if verdict not in VALID_VERDICTS or verdict != expected_verdict:
        errors.append(
            f"{label}: verdict '{verdict}' contradicts row values (expected '{expected_verdict}')"
        )
    if not expected_delta:
        if delta_str:
            errors.append(f"{label}: delta_pct must be empty for verdict '{expected_verdict}' (got '{delta_str}')")
    else:
        parsed_delta = parse_finite_float(delta_str.rstrip("%"))
        expected_num = parse_finite_float(expected_delta)
        if parsed_delta is None or expected_num is None or abs(parsed_delta - expected_num) > DELTA_TOLERANCE_PCT:
            errors.append(f"{label}: delta_pct '{delta_str}' disagrees with expected '{expected_delta}'")


def _parse_writeups(
    *, label: str, repo: str, section_name: str, lines: list[str], errors: list[str]
) -> list[Writeup]:
    writeups: list[Writeup] = []
    blocks: list[tuple[str, list[str]]] = []
    current_title: str | None = None
    current_lines: list[str] = []
    in_fence = False
    fence_char = "`"
    fence_len = 3

    for line in lines:
        if in_fence:
            if _is_fence_close(line=line, fence_char=fence_char, fence_len=fence_len):
                in_fence = False
            if current_title is not None:
                current_lines.append(line)
            continue
        fence_open = _match_fence_open(line)
        if fence_open is not None:
            in_fence = True
            fence_char, fence_len, _ = fence_open
            if current_title is not None:
                current_lines.append(line)
            continue
        if line.startswith("### "):
            if current_title is not None:
                blocks.append((current_title, current_lines))
            current_title = line[4:].strip()
            current_lines = []
        elif current_title is not None:
            current_lines.append(line)
    if current_title is not None:
        blocks.append((current_title, current_lines))

    row_id_pat = re.compile(rf"\b{re.escape(repo)}:[0-9a-f]{{7}}:[1-9]\d*\b")
    for title, body in blocks:
        non_empty = [ln.strip() for ln in body if ln.strip()]
        found: dict[str, str] = {}
        for idx, expected_prefix in enumerate(WRITEUP_LABELS):
            if idx < len(non_empty) and non_empty[idx].startswith(expected_prefix):
                val = non_empty[idx][len(expected_prefix) :].strip()
                if val:
                    found[expected_prefix] = val
                else:
                    errors.append(f"{label} [{section_name} / {title}]: empty '{expected_prefix}' line")
            else:
                errors.append(f"{label} [{section_name} / {title}]: missing required '{expected_prefix}' line")
        rows_text = found.get("- Rows:", "")
        row_ids = row_id_pat.findall(rows_text)
        if "- Rows:" in found and not row_ids:
            errors.append(f"{label} [{section_name} / {title}]: '- Rows:' lists no valid row IDs")
        writeups.append(
            Writeup(
                section=section_name,
                title=title,
                rows_line=rows_text,
                commits_line=found.get("- Commits:", ""),
                why_line=found.get("- Why:", ""),
                reproduce_line=found.get("- Reproduce:", ""),
                row_ids=row_ids,
            )
        )
    return writeups


def _check_verdict_section(
    *,
    label: str,
    repo: str,
    section_name: str,
    target_verdict: str,
    lines: list[str],
    report_rows: list[dict[str, str]],
    errors: list[str],
) -> list[Writeup]:
    writeups = _parse_writeups(label=label, repo=repo, section_name=section_name, lines=lines, errors=errors)
    verdict_by_id = {r["row_id"]: r["verdict"] for r in report_rows if r.get("row_id")}
    expected_ids = {rid for rid, v in verdict_by_id.items() if v == target_verdict}

    seen_counts: dict[str, int] = {}
    for wu in writeups:
        for rid in wu.row_ids:
            if rid not in verdict_by_id:
                errors.append(f"{label} [{section_name} / {wu.title}]: unknown row '{rid}' on '- Rows:'")
                continue
            actual_v = verdict_by_id[rid]
            if actual_v != target_verdict:
                errors.append(
                    f"{label} [{section_name} / {wu.title}]: row '{rid}' has verdict '{actual_v}', "
                    f"not '{target_verdict}'"
                )
            seen_counts[rid] = seen_counts.get(rid, 0) + 1
            if seen_counts[rid] == 2:
                errors.append(f"{label} [{section_name}]: row '{rid}' appears on '- Rows:' of multiple write-ups")

    for rid in sorted(expected_ids):
        if seen_counts.get(rid, 0) == 0:
            errors.append(
                f"{label} [{section_name}]: {target_verdict} row '{rid}' is missing from '- Rows:'"
            )
    return writeups


def _check_report_sections_and_content(
    *,
    parsed: ParsedReport,
    report_rows: list[dict[str, str]],
    expected_svgs: dict[str, str],
) -> tuple[list[Writeup], list[str]]:
    entry = parsed.entry
    label = f"{entry.repo}/{entry.path.name}"
    errors = list(parsed.header_errors)

    if not report_rows:
        errors.append(f"{label}: report has no metrics rows in metrics/{entry.repo}.csv")

    distinct_records = {
        r["record_path"] for r in report_rows if parse_special_record_path(r.get("record_path", ""))[0] is None
    }
    if parsed.records_count is not None and parsed.records_count != len(distinct_records):
        errors.append(
            f"{label}: '- Records:' states {parsed.records_count} record(s), CSV cites {len(distinct_records)}"
        )
    if parsed.rows_count is not None and parsed.rows_count != len(report_rows):
        errors.append(f"{label}: '- Records:' states {parsed.rows_count} row(s), CSV has {len(report_rows)}")

    seen_sections: set[str] = set()
    for sec in parsed.section_order:
        if sec in seen_sections:
            errors.append(f"{label}: duplicate section '## {sec}'")
        seen_sections.add(sec)
        if sec not in REQUIRED_SECTIONS:
            errors.append(f"{label}: unexpected section '## {sec}' outside report format")
    for req in REQUIRED_SECTIONS:
        if req not in parsed.section_order:
            errors.append(f"{label}: missing required section '## {req}'")
    known_unique = list(dict.fromkeys(s for s in parsed.section_order if s in REQUIRED_SECTIONS))
    if len(known_unique) == len(REQUIRED_SECTIONS) and known_unique != list(REQUIRED_SECTIONS):
        errors.append(f"{label}: sections are out of order (got {known_unique}, expected {list(REQUIRED_SECTIONS)})")

    path_lines = parsed.sections.get("Path", [])
    path_bullets = [ln for ln in path_lines if ln.startswith("- ") and ln.strip() != "- None"]
    if len(path_bullets) > MAX_PATH_BULLETS:
        errors.append(f"{label}: ## Path has {len(path_bullets)} bullets (max {MAX_PATH_BULLETS})")

    writeups: list[Writeup] = []
    writeups.extend(
        _check_verdict_section(
            label=label,
            repo=entry.repo,
            section_name="Regressions",
            target_verdict="regression",
            lines=parsed.sections.get("Regressions", []),
            report_rows=report_rows,
            errors=errors,
        )
    )
    writeups.extend(
        _check_verdict_section(
            label=label,
            repo=entry.repo,
            section_name="Improvements",
            target_verdict="improvement",
            lines=parsed.sections.get("Improvements", []),
            report_rows=report_rows,
            errors=errors,
        )
    )

    fb_text = "\n".join(parsed.sections.get("Failed and blocked", []))
    for row in report_rows:
        special, _ = parse_special_record_path(row.get("record_path", ""))
        if row.get("outcome") in ("fail", "blocked") or special == "blocked":
            rid = row.get("row_id", "")
            rpath = row.get("record_path", "")
            if (rid and rid not in fb_text) and (rpath and rpath not in fb_text):
                errors.append(f"{label}: ## Failed and blocked omits failed/blocked row '{rid}'")

    _check_excerpts(label=label, excerpts=parsed.excerpts, errors=errors)
    _check_images(label=label, entry=entry, images=parsed.images, expected_svgs=expected_svgs, errors=errors)
    return writeups, errors


def _check_excerpts(*, label: str, excerpts: list[Excerpt], errors: list[str]) -> None:
    for ex in excerpts:
        ex_label = f"{label}: excerpt at line {ex.line_no}"
        if not ex.info or ex.info.lower() == "text":
            errors.append(f"{ex_label}: invalid fenced info string {ex.info!r} (must name language, never 'text')")
        if len(ex.lines) > MAX_EXCERPT_LINES:
            errors.append(f"{ex_label}: {len(ex.lines)} lines exceeds maximum {MAX_EXCERPT_LINES}")
        if not ex.source_line.startswith("Source:") or not ex.source_line[len("Source:") :].strip():
            errors.append(f"{ex_label}: missing 'Source: ...' line immediately above excerpt")
        joined = "\n".join(ex.lines)
        for bad in find_identifiers(joined):
            errors.append(f"{ex_label}: contains forbidden {bad}")


def _check_images(
    *,
    label: str,
    entry: ChainEntry,
    images: list[str],
    expected_svgs: dict[str, str],
    errors: list[str],
) -> None:
    charts_root = (entry.path.parent / "charts").resolve()
    for ref in images:
        if ref.startswith(("http://", "https://", "//")) or not ref.lower().endswith(".svg"):
            errors.append(f"{label}: image '{ref}' is not a helper-drawn SVG chart")
            continue
        resolved = (entry.path.parent / ref).resolve()
        if charts_root not in resolved.parents or not resolved.exists():
            errors.append(f"{label}: chart image '{ref}' does not exist under charts/")
            continue
        fname = resolved.name
        actual_text = resolved.read_text(encoding="utf-8")
        if GENERATOR_ID not in actual_text or fname not in expected_svgs or actual_text != expected_svgs[fname]:
            errors.append(f"{label}: chart image '{ref}' does not match scripts/report_charts.py output")


def check_repo(
    *,
    reports_dir: Path,
    repo: str,
    source: Path | None = None,
    covers_sha: str | None = None,
    seen_row_ids: set[str] | None = None,
) -> tuple[list[ChainEntry], list[str]]:
    """Validate one repository's report chain, metrics CSV, excerpts, charts, and optional coverage."""
    chain, errors = resolve_chain(reports_dir=reports_dir, repo=repo)
    row_id_set = seen_row_ids if seen_row_ids is not None else set()
    all_rows, csv_errors = _check_csv_rows(
        repo=repo, reports_dir=reports_dir, chain=chain, seen_row_ids=row_id_set
    )
    errors.extend(csv_errors)

    expected_svgs = render_charts(repo=repo, rows=all_rows) if all_rows else {}
    changes_shas_all: set[str] = set()

    for entry in chain:
        parsed = parse_report_file(entry)
        report_rows = [
            r for r in all_rows if r.get("range_from") == entry.range_from and r.get("range_to") == entry.range_to
        ]
        writeups, rep_errors = _check_report_sections_and_content(
            parsed=parsed, report_rows=report_rows, expected_svgs=expected_svgs
        )
        errors.extend(rep_errors)
        changes_shas_all.update(extract_commit_shas("\n".join(parsed.sections.get("Changes", []))))
        if source is not None:
            errors.extend(
                check_report_against_source(
                    checkout=source,
                    entry=entry,
                    sections=parsed.sections,
                    excerpts=parsed.excerpts,
                    report_rows=report_rows,
                    writeups=writeups,
                )
            )

    if covers_sha is not None:
        errors.extend(
            _check_covers(
                repo=repo,
                chain=chain,
                covers_sha=covers_sha,
                source=source,
                changes_shas=changes_shas_all,
            )
        )
    return chain, errors


def _check_covers(
    *,
    repo: str,
    chain: list[ChainEntry],
    covers_sha: str,
    source: Path | None,
    changes_shas: set[str],
) -> list[str]:
    if not chain:
        return [f"{repo}: no reports cover commit {covers_sha}"]
    if source is not None:
        rev = try_git(checkout=source, args=["rev-parse", "--verify", f"{covers_sha}^{{commit}}"])
        if rev.returncode != 0:
            return [f"{repo}: commit '{covers_sha}' does not exist in {source}"]
        target_sha = rev.stdout.strip()
        last_to = chain[-1].range_to
        anc = try_git(checkout=source, args=["merge-base", "--is-ancestor", target_sha, last_to])
        if anc.returncode != 0:
            return [f"{repo}: commit {target_sha[:7]} ({target_sha}) is not covered by report chain ending at {last_to[:7]}"]
        return []

    target = covers_sha.strip()
    if not SHORT_OR_FULL_SHA_RE.match(target):
        return [f"{repo}: commit '{target}' is not a valid 7-40 hex commit SHA"]
    covered_tokens = {e.range_to for e in chain} | changes_shas
    if any(tok.startswith(target) or target.startswith(tok) for tok in covered_tokens if len(tok) >= 7):
        return []
    return [f"{repo}: commit {target} is not covered by report chain ending at {chain[-1].range_to[:7]}"]


def discover_repos(reports_dir: Path) -> list[str]:
    """List every repository present in reports/ or reports/metrics/."""
    repos: set[str] = set()
    if reports_dir.exists():
        for child in reports_dir.iterdir():
            if child.is_dir() and child.name != "metrics" and (
                child.name in SUPPORTED_REPOS or any(child.glob("*.md"))
            ):
                repos.add(child.name)
        metrics_dir = reports_dir / "metrics"
        if metrics_dir.exists():
            for csv_file in metrics_dir.glob("*.csv"):
                repos.add(csv_file.stem)
    return sorted(repos)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate PERF-12 performance report chains.")
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Path to reports/ directory (default: repo reports/)",
    )
    parser.add_argument("--covers", nargs=2, metavar=("REPO", "SHA"), help="Verify REPO's chain covers SHA")
    parser.add_argument("--last-end", metavar="REPO", help="Print the last covered commit SHA (or 'root') for REPO")
    parser.add_argument("--source", type=Path, default=None, help="Source repository checkout for deep verification")
    args = parser.parse_args(argv)

    reports_dir = args.reports_dir.resolve()
    source = args.source.resolve() if args.source is not None else None

    if args.last_end:
        chain, errors = resolve_chain(reports_dir=reports_dir, repo=args.last_end)
        if errors:
            for err in errors:
                print(err, file=sys.stderr)
            return 1
        print(chain[-1].range_to if chain else "root")
        return 0

    if args.covers:
        repo, sha = args.covers
        chain, errors = check_repo(reports_dir=reports_dir, repo=repo, source=source, covers_sha=sha)
        for err in errors:
            print(err)
        if errors:
            return 1
        print(f"ok: {repo} covers {sha} ({len(chain)} report(s))")
        return 0

    repos = discover_repos(reports_dir)
    all_errors: list[str] = []
    seen_row_ids: set[str] = set()
    total_reports = 0
    for repo in repos:
        chain, errors = check_repo(
            reports_dir=reports_dir, repo=repo, source=source, seen_row_ids=seen_row_ids
        )
        total_reports += len(chain)
        all_errors.extend(errors)

    for err in all_errors:
        print(err)
    if all_errors:
        return 1
    print(f"ok: {total_reports} report(s) checked across {len(repos)} repo(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
