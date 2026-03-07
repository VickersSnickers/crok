import datetime
import io
import os
import sys
from pathlib import Path

from flask import Flask, render_template, request, jsonify, send_file, abort

# Project root (crok): discovery, entropy, risk_scorer
_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)
from discovery.discovery import run_scan
from git_history import analyze_repo, get_repo_root, get_commits_list
app = Flask(__name__)

scan_history = []
last_scan_path = None
last_scan_files = []

def collect_project_files(root_path):
    root = Path(root_path).expanduser().resolve()
    if not root.is_dir():
        return []

    skip = ('.git', '.idea', '.venv', 'venv', 'env', '__pycache__')

    files = []
    for file_path in root.rglob('*'):
        if file_path.is_file() and not any(part.startswith(skip)  for part in file_path.parts):
            rel_path = file_path.relative_to(root).as_posix()
            files.append(rel_path)

    return sorted(files)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/docs/<path:file_path>')
def doc_file(file_path):
    if not last_scan_path:
        abort(404, description='Scan repository first')

    repo_root = Path(last_scan_path).expanduser().resolve()
    target = (repo_root / file_path).resolve()

    if repo_root not in target.parents and target != repo_root:
        abort(400, description='Invalid path')
    if not target.is_file() or file_path not in last_scan_files:
        abort(404, description='File is not available in last scan')
    try:
        content = target.read_text(encoding='utf-8')
    except UnicodeDecodeError:
        content = target.read_text(encoding='utf-8', errors='replace')

    return render_template('docs.html', title=file_path, content=content)


# --- API ---


# from internal_service import get_project_metadata
    
@app.route('/api/scan', methods=['POST'])
def start_scan():
    data = request.json
    path = data.get('path', '')
    if not path: return jsonify({"error": "No path"}), 400
    
    results = run_scan(path)
    
    # Собираем статистику рисков
    risk_summary = {
        "Critical": sum(1 for r in results if r.get("risk_level") == "Critical"),
        "High": sum(1 for r in results if r.get("risk_level") == "High"),
        "Medium": sum(1 for r in results if r.get("risk_level") == "Medium"),
        "Low": sum(1 for r in results if r.get("risk_level") == "Low"),
    }

    # Получаем уникальный список всех просканированных файлов из результатов
    project_files = sorted(list(set(f.get('file') for f in results if f.get('file'))))

    scan_history.append({
        "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "path": path,
        "found": len(results),
        "risk_summary": risk_summary,
        "details": results,
        "project_files": project_files
    })
    
    return jsonify({
        "findings": results, 
        "risk_summary": risk_summary,
        "project_files": project_files
    })
@app.route('/api/history')
def get_history():
    return jsonify(scan_history)

@app.route('/api/docs/view')
def view_file_report():
    file_path = request.args.get('path')
    if not scan_history:
        return "Сначала выполните сканирование", 404
    
    last_scan = scan_history[-1]
    # Фильтруем находки только для этого файла
    file_findings = [f for f in last_scan.get('details', []) if f.get('file') == file_path]
    
    # Считаем аналитику точно так же, как для всего проекта
    file_risk_summary = {
        "Critical": sum(1 for r in file_findings if r.get("risk_level") == "Critical"),
        "High": sum(1 for r in file_findings if r.get("risk_level") == "High"),
        "Medium": sum(1 for r in file_findings if r.get("risk_level") == "Medium"),
        "Low": sum(1 for r in file_findings if r.get("risk_level") == "Low"),
    }

    scan_path = last_scan.get('path', '') or ''
    return render_template('docs.html',
                           title=os.path.basename(file_path),
                           full_path=file_path,
                           scan_path=scan_path,
                           risk_summary=file_risk_summary,
                           findings=file_findings)


@app.route('/api/stats/by-author')
def stats_by_author():
    """Vulnerabilities per author (from commit history, added/changed lines)."""
    repo_path = request.args.get('path', '').strip()
    if not repo_path:
        return jsonify({"error": "Missing query parameter: path"}), 400
    limit = request.args.get('limit', type=int, default=500)
    limit = max(1, min(limit, 2000))
    repo_path = Path(repo_path).expanduser().resolve()
    if not repo_path.is_dir():
        return jsonify({"error": "Path is not a directory"}), 400
    data = analyze_repo(str(repo_path), limit=limit)
    if data.get("error"):
        return jsonify({"error": data["error"], "by_author": {}, "repo_root": None}), 200
    commits_by_hash = {c["hash"]: c for c in data["commits"]}
    out = {
        "repo_root": data["repo_root"],
        "by_author": {
            email: {
                "name": info["name"],
                "total": info["total"],
                "commits": [
                    {
                        "hash": h,
                        "count": c,
                        "risk_breakdown": commits_by_hash.get(h, {}).get("risk_breakdown", {}),
                        "files_touched": commits_by_hash.get(h, {}).get("files_touched", 0),
                        "lines_added": commits_by_hash.get(h, {}).get("lines_added", 0),
                        "avg_risk_score": commits_by_hash.get(h, {}).get("avg_risk_score", 0),
                    }
                    for h, c in info["commits"]
                ],
            }
            for email, info in data["by_author"].items()
        },
        "commits": data["commits"],
        "commits_scanned": len(data["commits"]),
    }
    return jsonify(out)


@app.route('/api/report/export')
def export_report():
    if not scan_history: return "No data", 404
    last = scan_history[-1]
    lines = [
        "CROK REPORT",
        f"Date  : {last['date']}",
        f"Path  : {last['path']}",
        f"Found : {last['found']}",
        "",
    ]
    if last.get("risk_summary"):
        lines.extend([
            "Risk summary:",
            f"  Critical: {last['risk_summary'].get('Critical', 0)}",
            f"  High    : {last['risk_summary'].get('High', 0)}",
            f"  Medium  : {last['risk_summary'].get('Medium', 0)}",
            f"  Low     : {last['risk_summary'].get('Low', 0)}",
            "",
        ])

    for f in last.get('details', []):
        lines.append(
            f"  [{f.get('type','?')}] {f.get('file','')}:{f.get('line','?')} — "
            f"{f.get('match', f.get('token',''))} | "
            f"risk={f.get('risk_level', '?')} ({f.get('risk_score', 0):.2f})"
        )
        if f.get('entropy') is not None:
            lines.append(f"      entropy={f.get('entropy'):.4f}")
        if f.get('justification'):
            lines.append(f"      justification: {f.get('justification')}")
        if f.get('remediation_steps'):
            lines.append(f"      remediation: {f.get('remediation_steps')[:200]}")
        lines.append("")

    scan_path_abs = str(Path(last.get("path", "") or "").expanduser().resolve())
    try:
        from embeddings.search import chunk_counts_by_file
        if scan_path_abs:
            chunks = chunk_counts_by_file(scan_path_abs)
            if chunks:
                lines.extend(["", "Semantic index (chunks per file):", ""])
                for path, count in sorted(chunks.items(), key=lambda x: -x[1]):
                    lines.append(f"  {path}: {count}")
                lines.append("")
    except Exception:
        pass

    try:
        from embeddings.readHit import collect_hits_for_repo
        if scan_path_abs:
            hit_matches = collect_hits_for_repo(scan_path_abs)
            if hit_matches:
                lines.extend(["", "HIT semantic matches:", ""])
                for h in hit_matches[:30]:
                    lines.append(
                        f"  [{h.get('severity', 'Unknown')}] score={h.get('score', 0.0):.3f} "
                        f"{h.get('file_rel', h.get('file', ''))}:{h.get('line', 0)}"
                    )
                if len(hit_matches) > 30:
                    lines.append(f"  ... and {len(hit_matches) - 30} more")
                lines.append("")
    except Exception:
        pass

    mem = io.BytesIO("\n".join(lines).encode("utf-8"))
    return send_file(mem, as_attachment=True, download_name="report.txt", mimetype="text/plain")


@app.route('/api/scan/embedding-stats')
def embedding_stats():
    """Chunk counts per file from Qdrant for the given repo path. Returns {} if Qdrant unavailable."""
    path = request.args.get('path', '').strip()
    if not path:
        return jsonify({"chunks_by_file": {}, "total_chunks": 0, "error": "Missing path"}), 400
    path = str(Path(path).expanduser().resolve())
    try:
        from embeddings.search import chunk_counts_by_file
        counts = chunk_counts_by_file(path)
    except Exception as e:
        return jsonify({"chunks_by_file": {}, "total_chunks": 0, "error": str(e)})
    total = sum(counts.values())
    return jsonify({"chunks_by_file": counts, "total_chunks": total})


@app.route('/report')
def show_report():
    """Full report page: risk summary, entropy, all findings (requires prior scan)."""
    if not scan_history:
        return "Сначала выполните сканирование.", 404
    last = scan_history[-1]
    details = last.get("details", [])
    entropies = [f["entropy"] for f in details if f.get("entropy") is not None]
    avg_entropy = sum(entropies) / len(entropies) if entropies else None
    buckets = [3.5, 4, 4.5, 5, 5.5, 6]
    entropy_bucket_list = []
    for i, high in enumerate(buckets):
        lo = buckets[i - 1] if i else 0
        cnt = sum(1 for e in entropies if lo <= e < high)
        entropy_bucket_list.append({"low": lo, "high": high, "count": cnt})
    chunks_by_file = {}
    total_chunks = 0
    scan_path_abs = str(Path(last.get("path", "") or "").expanduser().resolve())
    try:
        from embeddings.search import chunk_counts_by_file
        if scan_path_abs:
            chunks_by_file = chunk_counts_by_file(scan_path_abs)
            total_chunks = sum(chunks_by_file.values())
    except Exception:
        pass

    hit_matches = []
    try:
        from embeddings.readHit import collect_hits_for_repo
        if scan_path_abs:
            hit_matches = collect_hits_for_repo(scan_path_abs)
    except Exception:
        pass
    hit_summary = {
        "total": len(hit_matches),
        "critical": sum(1 for h in hit_matches if str(h.get("severity", "")).lower() == "critical"),
        "high": sum(1 for h in hit_matches if str(h.get("severity", "")).lower() == "high"),
        "medium": sum(1 for h in hit_matches if str(h.get("severity", "")).lower() == "medium"),
        "low": sum(1 for h in hit_matches if str(h.get("severity", "")).lower() == "low"),
    }

    chunks_sorted = sorted(chunks_by_file.items(), key=lambda x: -x[1]) if chunks_by_file else []
    return render_template(
        "report.html",
        scan=last,
        risk_summary=last.get("risk_summary") or {},
        details=details,
        avg_entropy=avg_entropy,
        entropy_buckets=entropy_bucket_list,
        scan_path=last.get("path", ""),
        chunks_by_file=chunks_by_file,
        chunks_sorted=chunks_sorted,
        total_chunks=total_chunks,
        hit_matches=hit_matches,
        hit_summary=hit_summary,
    )


@app.route('/commits')
def show_commits():
    project_path = request.args.get('path')
    if not project_path:
        return "Путь к проекту не указан", 400
    repo_root = get_repo_root(str(Path(project_path).expanduser().resolve()))
    if not repo_root:
        return "Указанный путь не является git-репозиторием", 400
    limit = request.args.get('limit', type=int, default=100)
    limit = max(1, min(limit, 500))
    with_metrics = request.args.get('metrics', '').lower() in ('1', 'true', 'yes')
    if with_metrics:
        limit_metrics = min(limit, 50)
        data = analyze_repo(str(repo_root), limit=limit_metrics)
        if data.get("error"):
            commits_data = get_commits_list(repo_root, limit=limit)
            metrics_by_hash = {}
        else:
            metrics_by_hash = {c["hash"]: c for c in data["commits"]}
            commits_list = get_commits_list(repo_root, limit=limit_metrics)
            for c in commits_list:
                full_sha = c.get("full_sha") or c.get("sha")
                m = metrics_by_hash.get(full_sha) or {}
                c["count"] = m.get("count", 0)
                c["risk_breakdown"] = m.get("risk_breakdown", {"Critical": 0, "High": 0, "Medium": 0, "Low": 0})
                c["files_touched"] = m.get("files_touched", 0)
                c["lines_added"] = m.get("lines_added", 0)
                c["avg_risk_score"] = m.get("avg_risk_score", 0)
            commits_data = commits_list
    else:
        commits_data = get_commits_list(repo_root, limit=limit)
    return render_template('commits.html', commits=commits_data, path=project_path, with_metrics=with_metrics)

if __name__ == '__main__':
    app.run(host="0.0.0.0", port=5000, debug=os.environ.get("FLASK_DEBUG", "0") == "1")
