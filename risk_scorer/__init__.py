"""
Risk Scorer — модуль оценки степени уязвимости (AGENTS.md).

Классифицирует и приоритизирует находки Detection Engine.
Вход: Match. Выход: Finding (risk_score, risk_level, justification, remediation_steps).
Расчёт локальный, конфигурация — risk_rules.yaml.
"""

from .models import Finding, FileMetadata, Match, RiskLevel
from .scorer import score, score_many
from .config import load_risk_rules, find_rules_path

__all__ = [
    "Match",
    "Finding",
    "RiskLevel",
    "FileMetadata",
    "score",
    "score_many",
    "load_risk_rules",
    "find_rules_path",
]
