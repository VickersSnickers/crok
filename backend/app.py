from flask import Flask, render_template, request, jsonify
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'discovery'))
# from scanner import run_scan!!!!!!!!!!!!!!!!!!!!!
from discovery import run_scan

import datetime

app = Flask(__name__)

# Имитация базы данных
scan_history = []
app_settings = {"auto_scan": False, "depth": "High"}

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
    
    # Сохраняем в историю
    scan_info = {
        "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "path": path,
        "found": len(results) if isinstance(results, list) else 0
    }
    scan_history.append(scan_info)
    
    return jsonify({"status": "success", "findings": results})

@app.route('/api/history', methods=['GET'])
def get_history():
    return jsonify(scan_history)

@app.route('/api/settings', methods=['GET'])
def get_settings():
    return jsonify(app_settings)

if __name__ == '__main__':
    app.run(debug=True, port=5000)