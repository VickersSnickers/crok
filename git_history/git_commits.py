"""
Git history: list commits (hash, author email, name), parse diff for added line numbers,
fetch file content at a given commit. Uses subprocess + git CLI only.
"""

import subprocess
import os
from typing import Iterator


def get_commits_list(repo_root: str, limit: int = 100) -> list[dict]:
    """
    Return list of commits with sha, full_sha, author (name), date, message for UI.
    Each item: {"sha": short_hash, "full_sha": full_hash, "author": name, "date": "YYYY-MM-DD HH:MM", "message": subject}.
    """
    try:
        out = subprocess.run(
            ["git", "log", "--first-parent", f"-n{limit}", "--format=%H%x09%h%x09%an%x09%ai%x09%s"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
            encoding="utf-8",
            errors="replace",
        )
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return []
    commits = []
    for line in out.stdout.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t", 4)
        if len(parts) < 5:
            continue
        full_sha, short_sha, author, date_iso, message = parts[0], parts[1], parts[2], parts[3], parts[4]
        date_display = date_iso[:16] if len(date_iso) >= 16 else date_iso
        commits.append({
            "sha": short_sha,
            "full_sha": full_sha,
            "author": author,
            "date": date_display,
            "message": message or "(no message)",
        })
    return commits


def get_repo_root(path: str) -> str | None:
    """Return git repo root for path, or None if not in a repo."""
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        path = os.path.dirname(path)
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=path,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        return out.stdout.strip() or None
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return None


def iter_commits(repo_root: str, limit: int = 500) -> Iterator[tuple[str, str, str]]:
    """
    Yield (hash, author_email, author_name) for each commit.
    Uses --first-parent to follow main line; limit to avoid huge history.
    """
    try:
        out = subprocess.run(
            ["git", "log", "--format=%H %ae %an", "--first-parent", f"-n{limit}"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
            encoding="utf-8",
            errors="replace",
        )
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return
    for line in out.stdout.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(" ", 2)
        if len(parts) >= 3:
            yield parts[0], parts[1], parts[2]
        elif len(parts) == 2:
            yield parts[0], parts[1], parts[1]


def get_diff_added_lines(repo_root: str, commit_hash: str) -> dict[str, set[int]]:
    """
    For a commit, get added line numbers per file (in the new version).
    Returns dict: file_path -> set of 1-based line numbers that were added.
    Uses unified diff; only tracks '+' lines and skips binary/deleted-only files.
    """
    try:
        out = subprocess.run(
            ["git", "show", commit_hash, "--no-color", "-p", "-U0", "--format="],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
        )
        if out.returncode != 0:
            return {}
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return {}

    return _parse_unified_diff_added_lines(out.stdout)


def _parse_unified_diff_added_lines(diff_text: str) -> dict[str, set[int]]:
    """
    Parse unified diff output and return for each file the set of new-file line numbers
    that correspond to added lines (+).
    """
    result: dict[str, set[int]] = {}
    current_path: str | None = None
    new_lineno = 0

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            current_path = None
            new_lineno = 0
            parts = line.split()
            if len(parts) >= 4:
                b_path = parts[3]
                if b_path.startswith("b/"):
                    current_path = b_path[2:]
        elif line.startswith("+++ "):
            if line.startswith("+++ /dev/null"):
                current_path = None
            elif current_path is None and len(line) > 4:
                path_part = line[4:].strip()
                if path_part.startswith("b/"):
                    current_path = path_part[2:]
                else:
                    current_path = path_part
        elif line.startswith("@@ "):
            current_path = current_path or ""
            if current_path not in result:
                result[current_path] = set()
            rest = line[3:].strip()
            if " " in rest:
                left, right = rest.split(" ", 1)
                if right.startswith("+"):
                    plus_part = right[1:].split(" ", 1)[0]
                    if "," in plus_part:
                        n, c = plus_part.split(",", 1)
                    else:
                        n, c = plus_part, "1"
                    try:
                        new_lineno = int(n)
                    except ValueError:
                        new_lineno = 0
        elif current_path is not None:
            if line.startswith("+"):
                if not line.startswith("+++"):
                    result.setdefault(current_path, set()).add(new_lineno)
                    new_lineno += 1
            elif line.startswith("-"):
                if not line.startswith("---"):
                    pass
            else:
                new_lineno += 1

    return result


def get_file_at_commit(repo_root: str, commit_hash: str, path: str) -> str | None:
    """
    Return file content at commit (git show <hash>:<path>).
    None if file missing, binary, or error. Path must use forward slashes in repo.
    """
    path = path.replace("\\", "/")
    try:
        out = subprocess.run(
            ["git", "show", f"{commit_hash}:{path}"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=10,
            encoding="utf-8",
            errors="replace",
        )
        if out.returncode != 0:
            return None
        return out.stdout
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return None
