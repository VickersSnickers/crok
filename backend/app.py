from flask import Flask, render_template, request, jsonify, send_file
# from scanner import run_scan
import datetime
import io
import os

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
    
    # results = run_scan(path)
    scan_history.append({
        "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "path": path,
        "found": len(results),
        "details": results
    })
    return jsonify({"findings": results})

@app.route('/api/history')
def get_history():
    return jsonify(scan_history)

@app.route('/api/report/export')
def export_report():
    if not scan_history: return "No data", 404
    last = scan_history[-1]
    output = f"CROC REPORT\nPath: {last['path']}\nFound: {last['found']}\n"
    mem = io.BytesIO(output.encode())
    return send_file(mem, as_attachment=True, download_name="report.txt")

if __name__ == '__main__':
    app.run(debug=True, port=5000)
