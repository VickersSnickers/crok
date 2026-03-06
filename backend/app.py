import sys
import os
import datetime
import io
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'discovery'))
from flask import Flask, render_template, request, jsonify, send_file
from discovery import run_scan

app = Flask(__name__)

scan_history = []

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/scan', methods=['POST'])
def start_scan():
    data = request.json
    path = data.get('path')
    if not path:
        return jsonify({"error": "Введите путь"}), 400
    
    results = run_scan(path)
    
    # Сохраняем результат в историю для отчета
    scan_info = {
        "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "path": path,
        "found": len(results) if isinstance(results, list) else 0,
        "details": results # Сохраняем детали для генерации файла
    }
    scan_history.append(scan_info)
    
    return jsonify({"status": "success", "findings": results})

@app.route('/api/report/export', methods=['GET'])
def export_report():
    if not scan_history:
        return "Нет данных для отчета", 404
    
    last_scan = scan_history[-1]
    
    # Формируем текст файла
    output = io.StringIO()
    output.write(f"ОТЧЕТ КРОК ПО БЕЗОПАСНОСТИ\n")
    output.write(f"Дата: {last_scan['date']}\n")
    output.write(f"Путь: {last_scan['path']}\n")
    output.write("-" * 30 + "\n")
    
    for item in last_scan['details']:
        # output.write(f"Файл: {item['file']}\nСтрока: {item['line']}\nТип: {item['type']}\nКонтекст: {item['context']}\n")
        output.write(f"Файл: {item['file']}\nСтрока: {item['line']}\nТип: {item['type']}\n")
        output.write("-" * 20 + "\n")
    
    # Отправляем файл
    mem = io.BytesIO()
    mem.write(output.getvalue().encode('utf-8'))
    mem.seek(0)
    
    return send_file(
        mem,
        as_attachment=True,
        download_name=f"croc_report.txt",
        mimetype='text/plain'
    )

@app.route('/api/history', methods=['GET'])
def get_history():
    return jsonify(scan_history)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
