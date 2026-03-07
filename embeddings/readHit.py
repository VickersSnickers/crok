import json
import logging
import os
import sys
from typing import Any

from embeddings.search import recall

logger = logging.getLogger(__name__)

THRESHOLD = 0.9
DEFAULT_DB_PATH = "embeddings/database.json"


def run(json_path: str, threshold: float = THRESHOLD, limit: int = 3) -> list[dict[str, Any]]:
    """Run semantic lookup for snippets from HIT database and return matching points."""
    with open(json_path, 'r', encoding='utf-8') as f:
        items = json.load(f)

    hits: list[dict[str, Any]] = []
    for item in items:
        snippet = item.get('code_snippet', '')
        if not snippet:
            continue

        result = recall(snippet, limit=limit)
        if result.error:
            logger.warning("HIT recall failed: %s", result.error)
            continue

        for match in result.matches:
            if match.score >= threshold:
                payload = match.payload or {}
                hits.append(
                    {
                        "score": float(match.score),
                        "file": payload.get("file") or "",
                        "line": int(payload.get("line") or 0),
                        "content": payload.get("content") or "",
                        "severity": item.get("severity") or "Unknown",
                        "pattern": snippet,
                    }
                )

    return hits


def collect_hits_for_repo(
    repo_root: str,
    json_path: str = DEFAULT_DB_PATH,
    threshold: float = THRESHOLD,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Collect de-duplicated HIT matches for files under repo_root."""
    repo_root = os.path.normpath(os.path.abspath(repo_root))
    hits = run(json_path, threshold=threshold, limit=limit)

    dedup: dict[tuple[str, int], dict[str, Any]] = {}
    for h in hits:
        path = os.path.normpath(os.path.abspath(h.get("file") or ""))
        if not path.startswith(repo_root):
            continue
        line = int(h.get("line") or 0)
        key = (path, line)

        prev = dedup.get(key)
        if not prev or float(prev.get("score", 0.0)) < float(h.get("score", 0.0)):
            row = dict(h)
            try:
                row["file_rel"] = os.path.relpath(path, repo_root)
            except ValueError:
                row["file_rel"] = path
            dedup[key] = row

    return sorted(dedup.values(), key=lambda x: x["score"], reverse=True)


def read_hits() -> list[dict[str, Any]]:
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DB_PATH
    threshold = float(sys.argv[2]) if len(sys.argv) > 2 else THRESHOLD
    return run(path, threshold)


if __name__ == "__main__":
    for hit in read_hits():
        print(
            f"{hit['score']:.3f}\t{hit['severity']}\t"
            f"{hit.get('file', '')}:{hit.get('line', 0)}"
        )
