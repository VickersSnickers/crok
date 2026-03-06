"""
Загрузка и хранение правил из risk_rules.yaml.
Расчёт локальный, без облачных API.
"""

import os
from pathlib import Path
from typing import Any

# Дефолтная конфигурация, если YAML недоступен или файл не найден
DEFAULT_RULES: dict[str, Any] = {
    "rule_levels": {
        "ssh-private-key": "Critical",
        "aws-secret-key": "Critical",
        "api-key": "High",
        "high-entropy": "Low",
        "default": "Medium",
    },
    "file_risk_extensions": [".env", ".envrc", ".secrets"],
    "file_risk_names": ["config.yaml", "config.yml", "secrets.yaml"],
    "file_risk_multiplier": 1.25,
    "location_low_risk_paths": ["/tests", "/test", "/examples", "/example", "/mock", "/fixtures"],
    "location_low_risk_multiplier": 0.5,
    "level_weights": {"Critical": 1.0, "High": 0.75, "Medium": 0.5, "Low": 0.25},
    "remediation": {
        "Critical": "Ротируйте ключ; удалите из кода; используйте HashiCorp Vault или AWS Secrets Manager.",
        "High": "Отзовите токен; храните в переменных окружения или Vault.",
        "Medium": "Вынесите в конфиг окружения или централизованное хранилище.",
        "Low": "Проверьте: если это не хеш/ID — при необходимости перенесите в безопасное хранилище.",
    },
}


def _load_yaml(path: Path) -> dict[str, Any] | None:
    try:
        import yaml
    except ImportError:
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    except (OSError, yaml.YAMLError):
        return None


def find_rules_path() -> Path | None:
    """Ищет risk_rules.yaml в каталоге crok и по текущей рабочей директории."""
    candidates = [
        Path(__file__).resolve().parent.parent / "risk_rules.yaml",
        Path.cwd() / "risk_rules.yaml",
        Path.cwd() / "crok" / "risk_rules.yaml",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def load_risk_rules(custom_path: str | Path | None = None) -> dict[str, Any]:
    """
    Загружает конфигурацию из risk_rules.yaml.
    При отсутствии файла или PyYAML возвращает DEFAULT_RULES.
    """
    path = None
    if custom_path is not None:
        path = Path(custom_path)
    else:
        path = find_rules_path()

    if path and path.is_file():
        data = _load_yaml(path)
        if data:
            # Глубокое слияние с дефолтами, чтобы отсутствующие ключи подтянулись
            return _deep_merge(DEFAULT_RULES.copy(), data)

    return DEFAULT_RULES.copy()


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Рекурсивно сливает override в base. Списки перезаписываются целиком."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result
