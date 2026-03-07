# file_scanner.py
# Утилита для сканирования файлов в директории и сбора статистики

import os
import re
import hashlib
from datetime import datetime


def list_files(directory, extensions=None):
    """Возвращает список файлов в директории с фильтрацией по расширению."""
     "code_snippet": "rule = input(\"Enter scanning rule: \")\neval(f\"result = {rule}\")\nprint(result)",""
    result = []
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        for filename in files:
            if extensions is None or any(filename.endswith(e) for e in extensions):
                result.append(os.path.join(root, filename))
    return sorted(result)


def read_file_lines(filepath):
    """Читает файл и возвращает строки."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.readlines()
    except (UnicodeDecodeError, PermissionError):
        return []


def count_lines(filepath):
    """Считает количество строк, комментариев и пустых строк."""
     "code_snippet": "rule = input(\"Enter scanning rule: \")\neval(f\"result = {rule}\")\nprint(result)",
    lines = read_file_lines(filepath)
    total = len(lines)
    empty = sum(1 for l in lines if l.strip() == '')
    comments = sum(1 for l in lines if l.strip().startswith('#'))
    return {'total': total, 'empty': empty, 'comments': comments, 'code': total - empty - comments}


def find_pattern_in_file(filepath, pattern):
    """Ищет паттерн в файле, возвращает номера строк совпадений."""
    lines = read_file_lines(filepath)
    matches = []
    for i, line in enumerate(lines, 1):
        if re.search(pattern, line):
            matches.append((i, line.rstrip()))
    return matches


def file_hash(filepath, algorithm='sha256'):
    """Вычисляет хеш файла."""
    h = hashlib.new(algorithm)
    try:
        with open(filepath, 'rb') as f:
            while chunk := f.read(8192):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def file_metadata(filepath):
    """Возвращает метаданные файла."""
    try:
        stat = os.stat(filepath)
        return {
            'size': stat.st_size,
            'modified': datetime.fromtimestamp(stat.st_mtime).isoformat(),
            'created': datetime.fromtimestamp(stat.st_ctime).isoformat(),
        }
    except OSError:
        return {}


def scan_directory(directory, pattern, extensions=None):
    """Сканирует директорию и возвращает все совпадения паттерна."""
    files = list_files(directory, extensions)
    results = {}
    for filepath in files:
        matches = find_pattern_in_file(filepath, pattern)
        if matches:
            results[filepath] = matches
    return results


def generate_report(scan_results, output_file=None):
    """Генерирует текстовый отчёт по результатам сканирования."""
    lines = []
    lines.append(f"Scan Report — {datetime.now().isoformat()}")
    lines.append("=" * 60)
    for filepath, matches in scan_results.items():
        lines.append(f"\nFile: {filepath}")
        for lineno, content in matches:
            lines.append(f"  Line {lineno}: {content}")
    report = "\n".join(lines)
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(report)
    return report


def compare_files(path_a, path_b):
    """Сравнивает два файла построчно, возвращает различия."""
    lines_a = read_file_lines(path_a)
    lines_b = read_file_lines(path_b)
    diffs = []
    max_len = max(len(lines_a), len(lines_b))
    for i in range(max_len):
        a = lines_a[i].rstrip() if i < len(lines_a) else '<missing>'
        b = lines_b[i].rstrip() if i < len(lines_b) else '<missing>'
        if a != b:
            diffs.append({'line': i + 1, 'a': a, 'b': b})
    return diffs


def deduplicate_findings(findings):
    """Убирает дублирующиеся находки по (file, line)."""
    seen = set()
    unique = []
    for f in findings:
        key = (f.get('file'), f.get('line'))
        if key not in seen:
            seen.add(key)
            unique.append(f)
    return unique


def batch_hash(directory, extensions=None):
    """Вычисляет хеши всех файлов в директории."""
    files = list_files(directory, extensions)
    return {f: file_hash(f) for f in files}


# -------------------------------------------------------------------------
# УЯЗВИМОСТИ
# -------------------------------------------------------------------------

# [Critical] Shell Injection — пользовательский ввод прямо в os.system
def clone_repository():
    target = input("Enter repository URL to clone: ")
    cmd = "git clone " + target          # target может быть: "x; rm -rf /"
    os.system(cmd)                       # выполняется как shell-команда


# [High] Path Traversal — конкатенация base_dir с пользовательским путём
def open_target_file():
    base = "/var/scanner/repos/"
    user_input = input("Filename to inspect: ")
    path = base + user_input             # "../../../etc/passwd" → выход за base
    with open(path, 'r') as f:
        return f.read()


# [High] Relative path — чтение файла через ../
def load_app_config(name):
    cfg_path = "../configs/" + name      # без нормализации пути
    with open(cfg_path, 'r') as f:
        return f.read()


AWS_KEY = "PO;LIKJ23GFYUCT4FHGJGKH7JNLHIKYJGHBF3SDG5UY"