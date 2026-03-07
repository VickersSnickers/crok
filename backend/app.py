from flask import Flask, render_template, request, jsonify, send_file, abort
import datetime
import io
import os
import sys
from pathlib import Path

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'discovery'))
from discovery import run_scan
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

    return render_template('docs.html', 
                           title=os.path.basename(file_path), 
                           full_path=file_path,
                           risk_summary=file_risk_summary, 
                           findings=file_findings)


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

    mem = io.BytesIO("\n".join(lines).encode("utf-8"))
    return send_file(mem, as_attachment=True, download_name="report.txt", mimetype="text/plain")

if __name__ == '__main__':
    app.run(debug=True, port=5000)
