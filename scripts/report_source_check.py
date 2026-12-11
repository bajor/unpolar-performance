"""Source-checkout verification for PERF-12 performance reports (--source mode)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from report_facts import (
    list_added_budget_cited_records,
    list_added_records,
    list_range_commits,
)
from report_schema import (
    ChainEntry,
    load_record_text,
    parse_finite_float,
    parse_special_record_path,
    try_git,
)

SOURCE_GIT_SHOW_RE = re.compile(r"^git\s+show\s+([0-9a-f]{7,40})\s+--\s+(\S+)\s*$")
SOURCE_FILE_AT_RE = re.compile(r"^(?:file\s+)?(\S+)\s+at\s+([0-9a-f]{7,40})\s*$")
SOURCE_TYPED_RE = re.compile(r"^(record|profile)\s+(\S+)\s*$")
ROW_ID_ANY_RE = re.compile(r"\b[a-z0-9-]+:[0-9a-f]{7}:[1-9]\d*\b")
MD_LINK_DEST_RE = re.compile(r"\]\([^)]+\)")
REPORT_MD_NAME_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}-[0-9a-f]{7}\.md\b")
COMMIT_SHA_TOKEN_RE = re.compile(r"(?<![0-9a-fA-F])([0-9a-f]{7,40})(?![0-9a-fA-F])")


def extract_commit_shas(text: str) -> set[str]:
    """Extract 7-40 hex commit SHAs from prose while ignoring row IDs and linked report filenames."""
    scrubbed = MD_LINK_DEST_RE.sub("]", text)
    scrubbed = REPORT_MD_NAME_RE.sub("", scrubbed)
    scrubbed = ROW_ID_ANY_RE.sub("", scrubbed)
    return set(COMMIT_SHA_TOKEN_RE.findall(scrubbed))


def _str_val(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val).strip()


def _extract_profile_paths_from_cause(cause: Any) -> set[str]:
    paths: set[str] = set()
    if isinstance(cause, dict):
        for key in ("profile", "profile_path", "profile_file"):
            val = cause.get(key)
            if isinstance(val, str) and val.strip():
                paths.add(val.strip().lstrip("./"))
    elif isinstance(cause, str):
        for match in re.finditer(r"((?:performance/profiles|docs/measurements)/\S+)", cause):
            paths.add(match.group(1).rstrip(".,);:`'\""))
    return paths


def check_report_against_source(
    *,
    checkout: Path,
    entry: ChainEntry,
    sections: dict[str, list[str]],
    excerpts: list[Any],
    report_rows: list[dict[str, str]],
    writeups: list[Any],
) -> list[str]:
    """Verify report commits, added records, values, excerpts, and Reproduce commands against git checkout."""
    label = f"{entry.repo}/{entry.path.name}"
    errors: list[str] = []

    commits = list_range_commits(checkout=checkout, range_from=entry.range_from, range_to=entry.range_to)
    changes_text = "\n".join(sections.get("Changes", []))
    changes_shas = extract_commit_shas(changes_text)
    for commit in commits:
        short = str(commit["short_sha"])
        if not any(tok.startswith(short) for tok in changes_shas):
            errors.append(f"{label}: ## Changes omits commit {short} ({commit['subject']})")

    added_records = list_added_records(
        checkout=checkout, repo=entry.repo, range_from=entry.range_from, range_to=entry.range_to
    )
    cited_records = {
        r["record_path"] for r in report_rows if parse_special_record_path(r.get("record_path", ""))[0] is None
    }
    for rec_path in added_records:
        if rec_path not in cited_records and not _added_record_covered_by_blocked_rows(
            checkout=checkout, range_to=entry.range_to, rec_path=rec_path, report_rows=report_rows
        ):
            errors.append(f"{label}: performance record '{rec_path}' added in range has no metrics rows")

    budget_cited = list_added_budget_cited_records(
        checkout=checkout, repo=entry.repo, range_from=entry.range_from, range_to=entry.range_to
    )
    path_text = "\n".join(sections.get("Path", []))
    for b_rec in budget_cited:
        if b_rec not in path_text:
            errors.append(f"{label}: ## Path omits budget-cited record '{b_rec}' added in range")

    commands_by_row, allowed_profiles = _check_cited_records_match_source(
        checkout=checkout,
        label=label,
        range_to=entry.range_to,
        report_rows=report_rows,
        errors=errors,
    )

    named_commits = set(changes_shas)
    for wu in writeups:
        named_commits.update(extract_commit_shas(wu.commits_line))

    _check_excerpts_against_source(
        checkout=checkout,
        label=label,
        range_to=entry.range_to,
        excerpts=excerpts,
        named_commits=named_commits,
        cited_records=cited_records,
        allowed_profiles=allowed_profiles,
        errors=errors,
    )

    _check_reproduce_against_source(
        checkout=checkout,
        label=label,
        range_to=entry.range_to,
        writeups=writeups,
        report_rows=report_rows,
        commands_by_row=commands_by_row,
        errors=errors,
    )
    return errors


def _is_blocked_item(item: dict[str, Any]) -> bool:
    return bool(_str_val(item.get("blocked_reason"))) or _str_val(item.get("status")) == "blocked"


def _item_workload(item: dict[str, Any], default_workload: str) -> str:
    return _str_val(item.get("workload")) or default_workload or _str_val(item.get("command") or item.get("source"))


def _blocked_row_keys(report_rows: list[dict[str, str]]) -> set[tuple[str, str, str, str]]:
    keys: set[tuple[str, str, str, str]] = set()
    for row in report_rows:
        special, _ = parse_special_record_path(row.get("record_path", ""))
        if special == "blocked":
            keys.add(
                (
                    row.get("measured_commit", "").strip(),
                    row.get("metric", "").strip(),
                    row.get("statistic", "").strip(),
                    row.get("workload_or_command", "").strip(),
                )
            )
    return keys


def _added_record_covered_by_blocked_rows(
    *, checkout: Path, range_to: str, rec_path: str, report_rows: list[dict[str, str]]
) -> bool:
    """Return True if rec_path contains only blocked entries and every one has a matching blocked: row."""
    proc = try_git(checkout=checkout, args=["show", f"{range_to}:{rec_path}"])
    if proc.returncode != 0:
        return False
    try:
        record = load_record_text(text=proc.stdout, path=rec_path)
    except (ValueError, TypeError, KeyError):
        return False
    raw_values = record.get("values") if "values" in record else record.get("metrics")
    if not isinstance(raw_values, list) or not raw_values:
        return False
    rec_commit = _str_val(record.get("measured_commit") or record.get("commit"))
    default_workload = _str_val(record.get("workload"))
    blocked_keys = _blocked_row_keys(report_rows)
    for item in raw_values:
        if not isinstance(item, dict) or not _is_blocked_item(item):
            return False
        key = (
            rec_commit,
            _str_val(item.get("metric")),
            _str_val(item.get("statistic")),
            _item_workload(item, default_workload),
        )
        if key not in blocked_keys:
            return False
    return True


def _check_cited_records_match_source(
    *,
    checkout: Path,
    label: str,
    range_to: str,
    report_rows: list[dict[str, str]],
    errors: list[str],
) -> tuple[dict[str, str], set[str]]:
    rows_by_record: dict[str, list[dict[str, str]]] = {}
    for row in report_rows:
        special, _ = parse_special_record_path(row.get("record_path", ""))
        if special is None:
            rows_by_record.setdefault(row["record_path"], []).append(row)

    blocked_keys = _blocked_row_keys(report_rows)
    commands_by_row: dict[str, str] = {}
    allowed_profiles: set[str] = set()

    for rec_path, rec_rows in sorted(rows_by_record.items()):
        proc = try_git(checkout=checkout, args=["show", f"{range_to}:{rec_path}"])
        if proc.returncode != 0:
            errors.append(f"{label}: cited record '{rec_path}' missing at {range_to[:7]}")
            continue
        try:
            record = load_record_text(text=proc.stdout, path=rec_path)
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(f"{label}: cited record '{rec_path}' could not be parsed: {exc}")
            continue

        allowed_profiles |= _extract_profile_paths_from_cause(record.get("cause"))
        rec_commit = _str_val(record.get("measured_commit") or record.get("commit"))
        rec_device = _str_val(
            record.get("device_or_host") or record.get("device_class") or record.get("host_class") or record.get("device")
        )
        rec_outcome = _str_val(record.get("outcome")) or "none"
        default_workload = _str_val(record.get("workload"))
        raw_values = record.get("values") if "values" in record else record.get("metrics")
        if not isinstance(raw_values, list):
            errors.append(f"{label}: cited record '{rec_path}' has no values list")
            continue

        by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        for item in raw_values:
            if not isinstance(item, dict):
                continue
            workload = _item_workload(item, default_workload)
            if _is_blocked_item(item):
                bkey = (rec_commit, _str_val(item.get("metric")), _str_val(item.get("statistic")), workload)
                if bkey not in blocked_keys:
                    errors.append(f"{label}: blocked value {bkey[1:]} in '{rec_path}' has no blocked row")
                continue
            by_key[(_str_val(item.get("metric")), _str_val(item.get("statistic")), workload)] = item

        matched_keys: set[tuple[str, str, str]] = set()
        for row in rec_rows:
            rid = row["row_id"]
            key = (
                row.get("metric", "").strip(),
                row.get("statistic", "").strip(),
                row.get("workload_or_command", "").strip(),
            )
            item = by_key.get(key)
            if item is None:
                errors.append(f"{label}: row '{rid}' cites {key} not found in '{rec_path}'")
                continue
            if key in matched_keys:
                errors.append(f"{label}: duplicate row '{rid}' for {key} in '{rec_path}'")
            matched_keys.add(key)
            commands_by_row[rid] = _str_val(item.get("command") or item.get("source"))
            _compare_row_to_record_item(
                label=label,
                rid=rid,
                rec_path=rec_path,
                rec_commit=rec_commit,
                rec_device=rec_device,
                rec_outcome=rec_outcome,
                row=row,
                item=item,
                errors=errors,
            )

        for missing_key in sorted(by_key.keys() - matched_keys):
            errors.append(f"{label}: value {missing_key} in cited record '{rec_path}' has no metrics row")
    return commands_by_row, allowed_profiles


def _compare_numeric_or_str(expected: str, actual: str) -> bool:
    ef, af = parse_finite_float(expected), parse_finite_float(actual)
    if ef is not None and af is not None:
        return abs(ef - af) <= 1e-6
    return expected == actual


def _compare_row_to_record_item(
    *,
    label: str,
    rid: str,
    rec_path: str,
    rec_commit: str,
    rec_device: str,
    rec_outcome: str,
    row: dict[str, str],
    item: dict[str, Any],
    errors: list[str],
) -> None:
    if rec_commit and row.get("measured_commit", "").strip() != rec_commit:
        errors.append(
            f"{label}: row '{rid}' measured_commit '{row.get('measured_commit')}' != record '{rec_commit}'"
        )
    if rec_device and row.get("device_or_host", "").strip() != rec_device:
        errors.append(
            f"{label}: row '{rid}' device_or_host '{row.get('device_or_host')}' differs from '{rec_path}' ({rec_device})"
        )
    exp_val = _str_val(item.get("value"))
    got_val = row.get("value", "").strip()
    if not _compare_numeric_or_str(exp_val, got_val):
        errors.append(f"{label}: row '{rid}' value '{got_val}' differs from '{rec_path}' ({exp_val})")

    exp_base = _str_val(item.get("baseline_value"))
    got_base = row.get("baseline_value", "").strip()
    if not _compare_numeric_or_str(exp_base, got_base):
        errors.append(f"{label}: row '{rid}' baseline_value '{got_base}' differs from '{rec_path}' ({exp_base})")

    exp_brec = _str_val(item.get("baseline_record"))
    got_brec = row.get("baseline_record", "").strip()
    norm_exp_brec = "" if exp_brec.lower() == "none" else exp_brec
    norm_got_brec = "" if got_brec.lower() == "none" else got_brec
    if norm_exp_brec != norm_got_brec:
        errors.append(
            f"{label}: row '{rid}' baseline_record '{got_brec}' differs from '{rec_path}' ({exp_brec})"
        )

    exp_thr = _str_val(item.get("threshold_pct")) or "none"
    got_thr = row.get("threshold_pct", "").strip() or "none"
    if not _compare_numeric_or_str(exp_thr, got_thr):
        errors.append(
            f"{label}: row '{rid}' threshold_pct '{got_thr}' differs from '{rec_path}' ({exp_thr})"
        )

    exp_unit = _str_val(item.get("unit"))
    if exp_unit != row.get("unit", "").strip():
        errors.append(f"{label}: row '{rid}' unit '{row.get('unit')}' differs from '{rec_path}' ({exp_unit})")

    exp_outcome = _str_val(item.get("outcome")) or rec_outcome
    if exp_outcome != row.get("outcome", "").strip():
        errors.append(f"{label}: row '{rid}' outcome '{row.get('outcome')}' differs from '{rec_path}' ({exp_outcome})")


def _contains_contiguous_lines(haystack: list[str], needle: list[str]) -> bool:
    if not needle:
        return True
    n = len(needle)
    return any(haystack[idx : idx + n] == needle for idx in range(len(haystack) - n + 1))


def _resolve_excerpt_source_text(
    *,
    checkout: Path,
    range_to: str,
    spec: str,
    named_commits: set[str],
    cited_records: set[str],
    allowed_profiles: set[str],
) -> tuple[str | None, str | None]:
    m_show = SOURCE_GIT_SHOW_RE.match(spec)
    if m_show:
        sha, path = m_show.group(1), m_show.group(2)
        if not any(tok.startswith(sha) or sha.startswith(tok) for tok in named_commits):
            return None, f"commit '{sha}' is not named in ## Changes or Commits"
        proc = try_git(checkout=checkout, args=["show", sha, "--", path])
        return (proc.stdout, None) if proc.returncode == 0 else (None, f"git show {sha} -- {path} failed")

    m_file = SOURCE_FILE_AT_RE.match(spec)
    if m_file:
        path, sha = m_file.group(1), m_file.group(2)
        if not any(tok.startswith(sha) or sha.startswith(tok) for tok in named_commits):
            return None, f"commit '{sha}' is not named in ## Changes or Commits"
        proc = try_git(checkout=checkout, args=["show", f"{sha}:{path}"])
        return (proc.stdout, None) if proc.returncode == 0 else (None, f"git show {sha}:{path} failed")

    m_typed = SOURCE_TYPED_RE.match(spec)
    kind, path = (m_typed.group(1), m_typed.group(2)) if m_typed else ("auto", spec)
    norm = path.lstrip("./")
    if kind == "record" or (kind == "auto" and norm in cited_records):
        if norm not in cited_records:
            return None, f"record '{norm}' is not cited by any row of this report"
        proc = try_git(checkout=checkout, args=["show", f"{range_to}:{norm}"])
        return (proc.stdout, None) if proc.returncode == 0 else (None, f"missing record '{norm}' at {range_to[:7]}")

    if kind == "profile" or (kind == "auto" and norm in allowed_profiles):
        if norm not in allowed_profiles:
            return None, f"profile '{norm}' is not named in any cited record's cause"
        proc = try_git(checkout=checkout, args=["show", f"{range_to}:{norm}"])
        return (proc.stdout, None) if proc.returncode == 0 else (None, f"missing profile '{norm}' at {range_to[:7]}")

    return None, f"unrecognized or uncited source '{spec}'"


def _check_excerpts_against_source(
    *,
    checkout: Path,
    label: str,
    range_to: str,
    excerpts: list[Any],
    named_commits: set[str],
    cited_records: set[str],
    allowed_profiles: set[str],
    errors: list[str],
) -> None:
    for ex in excerpts:
        if not ex.source_line.startswith("Source:"):
            continue
        spec = ex.source_line[len("Source:") :].strip()
        if not spec:
            continue
        source_text, err = _resolve_excerpt_source_text(
            checkout=checkout,
            range_to=range_to,
            spec=spec,
            named_commits=named_commits,
            cited_records=cited_records,
            allowed_profiles=allowed_profiles,
        )
        if err is not None or source_text is None:
            errors.append(f"{label}: excerpt at line {ex.line_no}: {err}")
            continue
        if not _contains_contiguous_lines(haystack=source_text.splitlines(), needle=ex.lines):
            errors.append(
                f"{label}: excerpt at line {ex.line_no} is not a contiguous run of lines of '{spec}'"
            )


def _baseline_measured_commit(checkout: Path, range_to: str, baseline_record: str) -> str | None:
    proc = try_git(checkout=checkout, args=["show", f"{range_to}:{baseline_record}"])
    if proc.returncode != 0:
        return None
    try:
        rec = load_record_text(text=proc.stdout, path=baseline_record)
    except (ValueError, TypeError):
        return None
    val = _str_val(rec.get("measured_commit") or rec.get("commit"))
    return val or None


def _check_reproduce_against_source(
    *,
    checkout: Path,
    label: str,
    range_to: str,
    writeups: list[Any],
    report_rows: list[dict[str, str]],
    commands_by_row: dict[str, str],
    errors: list[str],
) -> None:
    rows_by_id = {r["row_id"]: r for r in report_rows if r.get("row_id")}
    for wu in writeups:
        repro = wu.reproduce_line
        wu_label = f"{label} [{wu.section} / {wu.title}]"
        if not repro:
            continue
        for rid in wu.row_ids:
            row = rows_by_id.get(rid)
            if row is None:
                continue
            measured = row.get("measured_commit", "").strip()
            if measured and measured[:7] not in repro:
                errors.append(f"{wu_label}: '- Reproduce:' omits measured commit {measured[:7]} for '{rid}'")
            base_rec = row.get("baseline_record", "").strip()
            if base_rec and base_rec.lower() != "none":
                base_commit = _baseline_measured_commit(checkout=checkout, range_to=range_to, baseline_record=base_rec)
                if base_commit is None:
                    errors.append(
                        f"{wu_label}: baseline record '{base_rec}' is missing or lacks measured_commit"
                    )
                elif base_commit[:7] not in repro:
                    errors.append(
                        f"{wu_label}: '- Reproduce:' omits baseline measured commit {base_commit[:7]} "
                        f"from '{base_rec}'"
                    )
            cmd = commands_by_row.get(rid, "")
            if cmd and cmd not in repro:
                errors.append(f"{wu_label}: '- Reproduce:' omits command '{cmd}' for '{rid}'")

        if not wu.commits_line.lower().startswith("unknown"):
            for sha in extract_commit_shas(wu.commits_line):
                if sha[:7] not in repro:
                    errors.append(f"{wu_label}: '- Reproduce:' omits attributed commit {sha[:7]}")
