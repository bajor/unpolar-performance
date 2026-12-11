"""Extract commit facts, pin moves, and added performance records for one repository range.

Usage:
  python3 scripts/report_facts.py --repo <repo> --source <checkout> [--from <sha|root>] [--to <sha|HEAD>]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from report_schema import (
    DEFAULT_REPORTS_DIR,
    REPO_BUDGET_FILES,
    ROOT,
    SUPPORTED_REPOS,
    extract_budget_cited_records,
    is_record_path_for_repo,
    resolve_chain,
    run_git,
    try_git,
)

CHECKPOINT_RE = re.compile(r"(?im)^Entire-Checkpoint:\s*(\S+)\s*$")
SITES_PKG_RE = re.compile(r"['\"]?@unpolar/sites['\"]?\s*:\s*['\"]?([^'\"\s,}]+)")


def resolve_range_bounds(
    *, checkout: Path, repo: str, reports_dir: Path, range_from: str | None, range_to: str
) -> tuple[str, str]:
    """Resolve canonical (range_from, range_to) full SHAs for a source checkout."""
    resolved_to = run_git(checkout=checkout, args=["rev-parse", "--verify", f"{range_to}^{{commit}}"]).strip()
    if range_from is None:
        ordered, errors = resolve_chain(reports_dir=reports_dir, repo=repo)
        if errors:
            raise RuntimeError(f"cannot determine --from for {repo}: {'; '.join(errors)}")
        resolved_from = ordered[-1].range_to if ordered else "root"
    elif range_from == "root":
        resolved_from = "root"
    else:
        resolved_from = run_git(checkout=checkout, args=["rev-parse", "--verify", f"{range_from}^{{commit}}"]).strip()
    return resolved_from, resolved_to


def list_range_commits(checkout: Path, range_from: str, range_to: str) -> list[dict[str, Any]]:
    """List commits in range (oldest first) with subject, body, changed paths, and checkpoint ID."""
    rev_spec = range_to if range_from == "root" else f"{range_from}..{range_to}"
    raw_shas = run_git(checkout=checkout, args=["rev-list", "--reverse", rev_spec]).splitlines()
    commits: list[dict[str, Any]] = []
    for sha in [s.strip() for s in raw_shas if s.strip()]:
        meta = run_git(
            checkout=checkout,
            args=["show", "-s", "--format=%aI%x1f%s%x1f%B", sha],
        )
        author_date, _, rest = meta.partition("\x1f")
        subject, _, message = rest.partition("\x1f")
        paths = [
            p.strip()
            for p in run_git(checkout=checkout, args=["diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha]).splitlines()
            if p.strip()
        ]
        cp_match = CHECKPOINT_RE.search(message)
        commits.append(
            {
                "sha": sha,
                "short_sha": sha[:7],
                "author_date_utc": _to_utc_iso(author_date.strip()),
                "subject": subject.strip(),
                "message": message.strip(),
                "changed_paths": sorted(set(paths)),
                "checkpoint_id": cp_match.group(1) if cp_match else None,
            }
        )
    return commits


def _to_utc_iso(iso_str: str) -> str:
    """Normalize an ISO-8601 timestamp string to UTC YYYY-MM-DDTHH:MM:SSZ."""
    import datetime as dt

    parsed = dt.datetime.fromisoformat(iso_str)
    utc_dt = parsed.astimezone(dt.UTC)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_blob_at(checkout: Path, rev: str, rel_path: str) -> str | None:
    proc = try_git(checkout=checkout, args=["show", f"{rev}:{rel_path}"])
    return proc.stdout if proc.returncode == 0 else None


def _extract_package_resolved_pins(text: str) -> dict[str, str]:
    """Return {identity: version-or-revision} from a Swift Package.resolved JSON file."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    pins = data.get("pins", [])
    if not isinstance(pins, list):
        return {}
    out: dict[str, str] = {}
    for pin in pins:
        if not isinstance(pin, dict):
            continue
        identity = str(pin.get("identity") or pin.get("package") or "").strip()
        state = pin.get("state", {})
        if not identity or not isinstance(state, dict):
            continue
        ref = str(state.get("version") or state.get("branch") or state.get("revision") or "").strip()
        if ref:
            out[identity] = ref
    return out


def _extract_sites_pin(text: str) -> str | None:
    match = SITES_PKG_RE.search(text)
    return match.group(1).strip() if match else None


def detect_pin_moves(checkout: Path, commits: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Detect DecisionKit, @unpolar/sites, and architecture pin moves across commits."""
    moves: list[dict[str, str]] = []
    for commit in commits:
        sha = str(commit["sha"])
        changed = set(commit["changed_paths"])
        parent_proc = try_git(checkout=checkout, args=["rev-parse", "--verify", f"{sha}^"])
        parent = parent_proc.stdout.strip() if parent_proc.returncode == 0 else None

        for path in sorted(p for p in changed if p.endswith("Package.resolved")):
            before_pins = _extract_package_resolved_pins(_read_blob_at(checkout, parent, path) or "") if parent else {}
            after_pins = _extract_package_resolved_pins(_read_blob_at(checkout, sha, path) or "")
            for identity, after_ref in sorted(after_pins.items()):
                before_ref = before_pins.get(identity, "none")
                if before_ref != after_ref:
                    moves.append(
                        {"commit": sha, "file": path, "name": identity, "from_ref": before_ref, "to_ref": after_ref}
                    )

        for path in sorted(p for p in changed if p.endswith(("package.json", "pnpm-lock.yaml"))):
            before_ref = (_extract_sites_pin(_read_blob_at(checkout, parent, path) or "") or "none") if parent else "none"
            after_ref = _extract_sites_pin(_read_blob_at(checkout, sha, path) or "") or "none"
            if before_ref != after_ref and (before_ref != "none" or after_ref != "none"):
                moves.append(
                    {"commit": sha, "file": path, "name": "@unpolar/sites", "from_ref": before_ref, "to_ref": after_ref}
                )
    return moves


def list_added_files(checkout: Path, range_from: str, range_to: str) -> list[str]:
    """List files added in range_from..range_to (or all files at range_to when range_from == 'root')."""
    if range_from == "root":
        out = run_git(checkout=checkout, args=["ls-tree", "-r", "--name-only", range_to])
    else:
        out = run_git(checkout=checkout, args=["diff", "--diff-filter=A", "--name-only", f"{range_from}..{range_to}"])
    return sorted(p.strip() for p in out.splitlines() if p.strip())


def list_added_records(checkout: Path, repo: str, range_from: str, range_to: str) -> list[str]:
    """List performance record files added in the range for repo."""
    return [
        path
        for path in list_added_files(checkout=checkout, range_from=range_from, range_to=range_to)
        if is_record_path_for_repo(repo=repo, rel_path=path)
    ]


def list_added_budget_cited_records(checkout: Path, repo: str, range_from: str, range_to: str) -> list[str]:
    """Return measurement records added in the range that are cited by repo's budgets/profiles file."""
    added = set(list_added_files(checkout=checkout, range_from=range_from, range_to=range_to))
    cited: set[str] = set()
    for budget_file in REPO_BUDGET_FILES.get(repo, ()):
        blob = _read_blob_at(checkout=checkout, rev=range_to, rel_path=budget_file)
        if blob is not None:
            cited |= extract_budget_cited_records(blob)
    return sorted(path for path in cited if path in added)


def collect_facts(
    *, repo: str, checkout: Path, reports_dir: Path, range_from: str | None, range_to: str
) -> dict[str, Any]:
    """Collect all report facts for a repository range without modifying checkout."""
    resolved_from, resolved_to = resolve_range_bounds(
        checkout=checkout, repo=repo, reports_dir=reports_dir, range_from=range_from, range_to=range_to
    )
    commits = list_range_commits(checkout=checkout, range_from=resolved_from, range_to=resolved_to)
    author_date_utc = commits[-1]["author_date_utc"] if commits else _to_utc_iso(
        run_git(checkout=checkout, args=["show", "-s", "--format=%aI", resolved_to]).strip()
    )
    return {
        "repo": repo,
        "range_from": resolved_from,
        "range_to": resolved_to,
        "author_date_utc": author_date_utc,
        "commits": commits,
        "pin_moves": detect_pin_moves(checkout=checkout, commits=commits),
        "added_records": list_added_records(
            checkout=checkout, repo=repo, range_from=resolved_from, range_to=resolved_to
        ),
        "budget_cited_records": list_added_budget_cited_records(
            checkout=checkout, repo=repo, range_from=resolved_from, range_to=resolved_to
        ),
    }


def _assert_inside_repo(path: Path, allowed_root: Path) -> None:
    resolved = path.resolve()
    root_resolved = allowed_root.resolve()
    if root_resolved != resolved and root_resolved not in resolved.parents:
        raise ValueError(f"refusing to write outside {root_resolved}: {resolved}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect commit, pin, and performance-record facts for a range.")
    parser.add_argument("--repo", required=True, choices=SUPPORTED_REPOS, help="Target repository name")
    parser.add_argument("--source", type=Path, default=Path("."), help="Path to source repository checkout")
    parser.add_argument("--from", dest="range_from", default=None, help="Range start SHA or 'root' (default: last end)")
    parser.add_argument("--to", dest="range_to", default="HEAD", help="Range end commit ref (default: HEAD)")
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Path to unpolar-performance/reports directory",
    )
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output file inside unpolar-performance")
    args = parser.parse_args(argv)

    facts = collect_facts(
        repo=args.repo,
        checkout=args.source.resolve(),
        reports_dir=args.reports_dir.resolve(),
        range_from=args.range_from,
        range_to=args.range_to,
    )
    rendered = json.dumps(facts, indent=2) + "\n"
    if args.out is not None:
        allowed_root = args.reports_dir.resolve().parent if args.reports_dir != DEFAULT_REPORTS_DIR else ROOT
        _assert_inside_repo(path=args.out, allowed_root=allowed_root)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
