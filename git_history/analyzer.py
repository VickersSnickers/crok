"""
Per-commit vulnerability count: for each commit get author and added lines,
run entropy scan on file content at that commit, filter findings to added lines only,
score and count; aggregate by author.
"""

import os
import sys

# Ensure project root (parent of crok) is on path for "from crok.entropy import ..."
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _root not in sys.path:
    sys.path.insert(0, _root)

from crok.entropy import Eresult
from crok.risk_scorer.scorer import score_entropy_result

from .git_commits import (
    get_repo_root,
    iter_commits,
    get_diff_added_lines,
    get_file_at_commit,
)

# Text extensions to scan (skip binary-like paths)
DEFAULT_TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx",
    ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".h",
    ".rb", ".php", ".swift", ".cs",
    ".sh", ".bash", ".zsh", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
    ".json", ".xml", ".env", ".envrc", ".tf", ".hcl",
    ".md", ".txt", ".rst", ".dockerfile", ".gitignore", ".gitattributes",
    "",
}


def _is_text_path(path: str, extensions: set[str]) -> bool:
    if not path or path.startswith("\0"):
        return False
    ext = os.path.splitext(path)[1].lower()
    return ext in extensions


def _commit_metrics(findings: list[dict], lines_added: int) -> dict:
    """Build core metrics from findings and lines_added."""
    risk_breakdown = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for f in findings:
        level = f.get("risk_level") or "Low"
        if level in risk_breakdown:
            risk_breakdown[level] += 1
    files_touched = len(set(f.get("file") for f in findings if f.get("file")))
    scores = [f.get("risk_score") for f in findings if f.get("risk_score") is not None]
    avg_risk_score = sum(scores) / len(scores) if scores else 0.0
    return {
        "risk_breakdown": risk_breakdown,
        "files_touched": files_touched,
        "lines_added": lines_added,
        "avg_risk_score": round(avg_risk_score, 4),
    }


def analyze_commit(
    repo_root: str,
    commit_hash: str,
    author_email: str,
    author_name: str,
    extensions: set[str] | None = None,
    rules_path: str | None = None,
) -> tuple[int, list[dict], dict]:
    """
    For one commit: get diff added lines, fetch file contents at commit,
    run entropy scan, keep only findings on added lines, score and count.

    Returns (finding_count, list of finding dicts, metrics_dict).
    metrics_dict: risk_breakdown, files_touched, lines_added, avg_risk_score.
    """
    ext_set = extensions or DEFAULT_TEXT_EXTENSIONS
    added_per_file = get_diff_added_lines(repo_root, commit_hash)
    if not added_per_file:
        return 0, [], _commit_metrics([], 0)

    lines_added = sum(len(s) for s in added_per_file.values())
    eresult = Eresult()
    all_findings: list[dict] = []
    total_count = 0

    for path, added_lines in added_per_file.items():
        if not added_lines or not _is_text_path(path, ext_set):
            continue
        content = get_file_at_commit(repo_root, commit_hash, path)
        if content is None or "\0" in content:
            continue
        try:
            result = eresult.scan_content(content, path)
        except Exception:
            continue
        if result is None:
            continue
        _path_hint, _entropies, mean_e, threshold, outliers = result
        filtered = [o for o in outliers if o.get("line_num") in added_lines]
        if not filtered:
            continue
        findings = score_entropy_result(path, float(mean_e), float(threshold), filtered, rules_path)
        total_count += len(findings)
        for f in findings:
            all_findings.append({
                "file": path,
                "line": getattr(f.match, "line", None) if f.match else None,
                "risk_level": f.risk_level.value,
                "risk_score": f.risk_score,
                "justification": f.justification,
                "commit": commit_hash,
                "author_email": author_email,
                "author_name": author_name,
            })

    metrics = _commit_metrics(all_findings, lines_added)
    return total_count, all_findings, metrics


def analyze_repo(
    repo_path: str,
    limit: int = 500,
    extensions: set[str] | None = None,
    rules_path: str | None = None,
) -> dict:
    """
    Walk commits, count added-line vulnerabilities per commit, aggregate by author.

    Returns:
      - by_author: { author_email: { "name": str, "total": int, "commits": [ (hash, count), ... ] } }
      - commits: [ { "hash", "author_email", "author_name", "count", "findings": [...] }, ... ]
      - repo_root: str or None if not a git repo
    """
    repo_root = get_repo_root(repo_path)
    if not repo_root:
        return {
            "by_author": {},
            "commits": [],
            "repo_root": None,
            "error": "Not a git repository",
        }

    by_author: dict[str, dict] = {}
    commits_list: list[dict] = []
    ext_set = extensions or DEFAULT_TEXT_EXTENSIONS

    for commit_hash, author_email, author_name in iter_commits(repo_root, limit=limit):
        count, findings, metrics = analyze_commit(
            repo_root, commit_hash, author_email, author_name,
            extensions=ext_set, rules_path=rules_path,
        )
        commits_list.append({
            "hash": commit_hash,
            "author_email": author_email,
            "author_name": author_name,
            "count": count,
            "findings": findings,
            "risk_breakdown": metrics["risk_breakdown"],
            "files_touched": metrics["files_touched"],
            "lines_added": metrics["lines_added"],
            "avg_risk_score": metrics["avg_risk_score"],
        })
        if author_email not in by_author:
            by_author[author_email] = {"name": author_name, "total": 0, "commits": []}
        by_author[author_email]["total"] += count
        by_author[author_email]["commits"].append((commit_hash, count))

    return {
        "by_author": by_author,
        "commits": commits_list,
        "repo_root": repo_root,
        "error": None,
    }
