"""
CLI: python -m crok.git_history.report --repo <path> [--limit N] [--json]
Output: summary of vulnerabilities per author (by commit added lines).
"""

import argparse
import json
import os
import sys

from .analyzer import analyze_repo

DEFAULT_LIMIT = 500


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Count vulnerabilities introduced per author by scanning commit history (added lines)."
    )
    parser.add_argument(
        "--repo",
        default=".",
        metavar="PATH",
        help="Path to repository root (default: current directory).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        metavar="N",
        help=f"Max number of commits to scan (default: {DEFAULT_LIMIT}).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output full report as JSON (by_author, commits).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    repo_path = os.path.abspath(args.repo)
    if not os.path.isdir(repo_path):
        print(f"Error: not a directory: {repo_path}", file=sys.stderr)
        return 2

    data = analyze_repo(repo_path, limit=args.limit)

    if data.get("error"):
        print(f"Error: {data['error']}", file=sys.stderr)
        return 1

    if args.json:
        # JSON: use lists for commits in by_author for serializability
        out = {
            "repo_root": data["repo_root"],
            "by_author": {
                email: {
                    "name": info["name"],
                    "total": info["total"],
                    "commits": [{"hash": h, "count": c} for h, c in info["commits"]],
                }
                for email, info in data["by_author"].items()
            },
            "commits": data["commits"],
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    # Text summary
    print(f"Repository: {data['repo_root']}")
    print(f"Commits scanned: {len(data['commits'])}")
    print("-" * 60)
    print("Vulnerabilities by author (added/changed lines in commits):")
    print()

    by_author = data["by_author"]
    if not by_author:
        print("No vulnerabilities attributed to any author.")
        return 0

    rows = [
        (email, info["name"], info["total"], len(info["commits"]))
        for email, info in by_author.items()
    ]
    rows.sort(key=lambda r: -r[2])

    for email, name, total, num_commits in rows:
        print(f"  {name} <{email}>")
        print(f"    Total: {total}  |  Commits with findings: {num_commits}")
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
