"""
Обход файлов репозитория и применение алгоритма:
    python discovery.py [--repo PATH] [--ext .py .js ...]
По умолчанию сканирует текущий каталог и обрабатывает все текстовые файлы.
"""

import argparse
import os

from embeddings.search import read_embedding, recall_similar_to_secrets
from entropy.entropy import Eresult
from risk_scorer import score_entropy_result, score_many
from risk_scorer.models import Match


DEFAULT_TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx",
    ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".h",
    ".rb", ".php", ".swift", ".cs",
    ".sh", ".bash", ".zsh", ".fish",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
    ".json", ".xml", ".env", ".envrc",
    ".tf", ".hcl",
    ".md", ".txt", ".rst",
    ".dockerfile", ".dockerignore",
    ".gitignore", ".gitattributes",
    "",     # no ext files
}

SKIP_DIRS = {
    ".git", ".hg", ".svn",
    "node_modules", "__pycache__", ".mypy_cache", ".pytest_cache",
    "venv", ".venv", "env", ".env", "models",
    "dist", "build", ".next", ".nuxt",
}


def is_text_file(path: str, extensions: set[str]) -> bool:
    """Возвращает True, если файл стоит анализировать."""
    _, ext = os.path.splitext(path)     # ("name", ".ext")
    return ext.lower() in extensions

def iter_files(repo_root: str, extensions: set[str]):
    """
    Обходит дерево репозитория в отсортированном порядке.
    Yields:
        Абсолютный путь к каждому подходящему файлу.
    """
    for dirpath, dirnames, filenames in os.walk(repo_root, topdown=True):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for filename in sorted(filenames):
            filepath = os.path.join(dirpath, filename)
            if is_text_file(filepath, extensions):
                yield filepath

def read_file(filepath: str) -> str | None:
    """
    Читает файл как текст.
    """
    try:
        with open(filepath, encoding="utf-8", errors="strict") as fh:
            return fh.read()
    except (UnicodeDecodeError, PermissionError, OSError):
        return None


def scan(repo_root: str, extensions: set[str]) -> list[dict]:
    """
    Основная функция сканирования.
    Returns:
        Суммарный список всех находок от algorithm.analyze().
    """
    repo_root = os.path.abspath(repo_root)
    all_findings: list[dict] = []
    total_files = 0
    skipped_files = 0
    embedded_files: set[str] = set()

    print(f"[discovery] Корень репозитория : {repo_root}")
    print(f"[discovery] Отслеживаемые расширения: "
          f"{', '.join(sorted(e or '<без расширения>' for e in extensions))}")
    print("-" * 60)

    for filepath in iter_files(repo_root, extensions):
        rel_path = os.path.relpath(filepath, repo_root)
        content = read_file(filepath)

        if content is None:
            print(f"  [пропущен]  {rel_path}  (бинарный или нечитаемый)")
            skipped_files += 1
            continue

        total_files += 1
        print(f"  [анализ]    {rel_path}")

        normalized_path = os.path.normpath(os.path.abspath(filepath))
        if normalized_path not in embedded_files:
            read_embedding(normalized_path)
            embedded_files.add(normalized_path)

        # Семантический поиск: фрагменты, похожие на секреты/ошибки
        try:
            semantic_matches = recall_similar_to_secrets(
                filepath,
                limit_per_query=15,
                score_threshold=0.5,
            )
            if semantic_matches:
                matches_for_scorer = []
                for m in semantic_matches:
                    payload = m.payload or {}
                    line_num = payload.get("line") or 0
                    content = (payload.get("content") or "")[:200]
                    matches_for_scorer.append(
                        Match.from_discovery_finding(
                            rel_path,
                            line_num,
                            content.replace("\n", " ").strip(),
                            "semantic_secret",
                            file_context=content,
                            semantic_score=float(m.score),
                        )
                    )
                for finding in score_many(matches_for_scorer):
                    o = finding.match
                    line = o.line if o else 0
                    print(f"    📍 строка {line}: [{finding.risk_level.value}] (embedding) похоже на секрет/ошибку")
                    all_findings.append({
                        "file": rel_path,
                        "line": line,
                        "match": (o.raw_match if o else "")[:100],
                        "type": "semantic_secret",
                        "entropy": None,
                        "risk_score": finding.risk_score,
                        "risk_level": finding.risk_level.value,
                        "justification": finding.justification,
                        "remediation_steps": finding.remediation_steps,
                    })
        except Exception as e:
            print(f"    [embedding skip] {rel_path}: {e}")

        result = Eresult().scan(filepath)
        if result is None:
            continue
        _, _entropies, _mean, _threshold, outliers = result
        if not outliers:
            continue

        scored = score_entropy_result(rel_path, float(_mean), float(_threshold), outliers)
        for o, finding in zip(outliers, scored):
            print(f"    ⚠  строка {o['line_num']}: [{finding.risk_level.value}] "
                  f"[entropy={o['entropy']:.2f}] {o['token']}")
            all_findings.append({
                "file":              rel_path,
                "line":              o["line_num"],
                "match":             o["token"],
                "type":              "high_entropy",
                "entropy":           round(float(o["entropy"]), 4),
                "risk_score":        finding.risk_score,
                "risk_level":        finding.risk_level.value,
                "justification":     finding.justification,
                "remediation_steps": finding.remediation_steps,
            })

    print("-" * 60)
    print(f"[discovery] Обработано файлов : {total_files}")
    print(f"[discovery] Пропущено файлов  : {skipped_files}")
    print(f"[discovery] Всего находок     : {len(all_findings)}")

    return all_findings

def run_scan(path: str) -> list[dict]:
    """Точка входа для внешних вызовов."""
    return scan(repo_root=path, extensions=DEFAULT_TEXT_EXTENSIONS)

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Сканирует репозиторий и применяет algorithm.analyze() к каждому файлу."
    )
    parser.add_argument(
        "--repo",
        default=".",
        metavar="PATH",
        help="Путь к корню репозитория (по умолчанию: текущий каталог).",
    )
    parser.add_argument(
        "--ext",
        nargs="*",
        metavar="EXT",
        help="Список расширений для анализа, например: .py .js .env  "
             "(по умолчанию используется встроенный список).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    extensions = (
        set(args.ext) if args.ext is not None else DEFAULT_TEXT_EXTENSIONS
    )

    findings = scan(repo_root=args.repo, extensions=extensions)

    # Ненулевой код выхода, если что-то нашли — удобно для CI.
    return 1 if findings else 0

if __name__ == "__main__":
    raise SystemExit(main())
