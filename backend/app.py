from flask import Flask, render_template, request, jsonify, send_file
import datetime
import io
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'discovery'))
from discovery import run_scan
app = Flask(__name__)

scan_history = []

@app.route('/')
def index():
    return render_template('index.html')

# Эндпоинты для страниц документации
@app.route('/docs/algorithm')
def doc_algorithm():
    return render_template('docs.html', title="algorithm.py", content="Описание алгоритмов поиска и анализа.")

@app.route('/docs/discovery')
def doc_discovery():
    return render_template('docs.html', title="discovery.py", content="Логика обнаружения путей и обхода файловой системы.")

@app.route('/docs/app')
def doc_app():
    return render_template('docs.html', title="app.py", content="Документация ядра Flask-приложения и API.")

# --- API ---
@app.route('/api/scan', methods=['POST'])
def start_scan():
    data = request.json
    path = data.get('path', '')
    if not path: return jsonify({"error": "No path"}), 400
    
    results = run_scan(path)
    risk_summary = {
        "Critical": sum(1 for r in results if r.get("risk_level") == "Critical"),
        "High": sum(1 for r in results if r.get("risk_level") == "High"),
        "Medium": sum(1 for r in results if r.get("risk_level") == "Medium"),
        "Low": sum(1 for r in results if r.get("risk_level") == "Low"),
    }

    scan_history.append({
        "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "path": path,
        "found": len(results),
        "risk_summary": risk_summary,
        "details": results,
    })
    return jsonify({"findings": results, "risk_summary": risk_summary})

@app.route('/api/history')
def get_history():
    return jsonify(scan_history)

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
