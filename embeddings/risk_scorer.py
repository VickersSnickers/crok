import re
import os

LEVEL_WEIGHTS = {
    "Critical": 1.0,
    "High": 0.75,
    "Medium": 0.5,
    "Low": 0.25
}

RULE_PATTERNS = {
    "ssh-private-key": r"-----BEGIN [A-Z ]+ PRIVATE KEY-----",
    "aws-secret-key": r"(?i)aws_secret_access_key\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{40}['\"]?",
    "aws-access-key": r"AKIA[0-9A-Z]{16}",
    "database-password": r"(?i)(db_password|database_pass|postgres_password)[\s:=]+['\"]?([A-Za-z0-9!@#$%^&*()_+]{8,})['\"]?",
    "github-pat": r"ghp_[a-zA-Z0-9]{36}",
    "slack-token": r"xox[baprs]-[0-9a-zA-Z]{10,48}",
    "api-key": r"(?i)(api_key|apikey|secret_key)[\s:=]+['\"]?([A-Za-z0-9]{16,})['\"]?",
    "internal-ip": r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b|\b192\.168\.\d{1,3}\.\d{1,3}\b",
    "high-entropy": r"[A-Za-z0-9+/]{40,}"
}

RULE_LEVELS = {
    "ssh-private-key": "Critical",
    "root-password": "Critical",
    "aws-secret-key": "Critical",
    "aws-access-key": "Critical",
    "private-key": "Critical",
    "database-password": "Critical",
    "github-pat": "High",
    "github-token": "High",
    "api-key": "High",
    "internal-ip": "Medium",
    "high-entropy": "Low",
    "default": "Medium"
}

def calculate_risk(rule_id, file_path):
    """Рассчитывает финальный риск на основе правила и метаданных файла."""
    base_level = RULE_LEVELS.get(rule_id, RULE_LEVELS["default"])
    score = LEVEL_WEIGHTS[base_level]
    
    high_risk_exts = [".env", ".envrc", ".secrets", ".secret"]
    high_risk_names = ["config.yaml", "config.yml", "secrets.yaml", "credentials"]
    
    file_name = os.path.basename(file_path)
    if any(file_name.endswith(ext) for ext in high_risk_exts) or file_name in high_risk_names:
        score *= 1.25

    low_risk_paths = ["/tests", "/test", "/examples", "/example", "/mock", "/mocks", "/fixtures", "/__tests__"]
    if any(lp in file_path.replace("\\", "/") for lp in low_risk_paths):
        score *= 0.5

    final_score = min(max(score, 0.0), 1.0)

    final_level = base_level
    if final_score >= 0.9: final_level = "Critical"
    elif final_score >= 0.7: final_level = "High"
    elif final_score >= 0.4: final_level = "Medium"
    else: final_level = "Low"
    
    return final_score, final_level

def scan_file(file_path):
    """Проходит по файлу и группирует данные по найденным секретам."""
    findings = []
    
    if not os.path.isfile(file_path):
        return findings

    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            
        for line_num, content in enumerate(lines, 1):
            for rule_id, pattern in RULE_PATTERNS.items():
                matches = re.finditer(pattern, content)
                for match in matches:
                    score, level = calculate_risk(rule_id, file_path)
                    
                    findings.append({
                        "file": file_path,
                        "line": line_num,
                        "rule_id": rule_id,
                        "match": match.group(0)[:50] + "..." if len(match.group(0)) > 50 else match.group(0),
                        "risk_level": level,
                        "risk_score": score,
                        "context": content.strip()
                    })
    except Exception as e:
        print(f"Ошибка при чтении {file_path}: {e}")
        
    return findings