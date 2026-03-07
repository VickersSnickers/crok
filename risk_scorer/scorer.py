"""
Алгоритм оценки степени уязвимости (Risk Scorer).

Принимает Match от Detection Engine, применяет веса из risk_rules.yaml,
возвращает Finding для Reporter. Расчёт только локально, без облачных API.
"""

from .config import load_risk_rules
from .models import Finding, Match, RiskLevel


def _normalize_rule_id(rule_id: str) -> str:
    """Приводит rule_id к виду ключа конфига (lowercase, дефисы)."""
    return rule_id.strip().lower().replace(" ", "-").replace("_", "-")


def _get_base_level(rule_id: str, rules: dict) -> str:
    """Возвращает базовый уровень риска по rule_id."""
    levels = rules.get("rule_levels") or {}
    key = _normalize_rule_id(rule_id)
    return levels.get(key) or levels.get("default") or "Medium"


def _level_weight(level: str, rules: dict) -> float:
    """Вес уровня для расчёта risk_score (0.0–1.0)."""
    weights = rules.get("level_weights") or {}
    return float(weights.get(level, 0.5))


def _file_multiplier(match: Match, rules: dict) -> float:
    """
    Множитель по типу файла: .env, .secrets, config.yaml повышают риск.
    """
    meta = match.file_metadata
    if not meta:
        return 1.0
    path = (meta.path or "").replace("\\", "/")
    name = path.split("/")[-1] if "/" in path else path

    ext_risk = rules.get("file_risk_extensions") or []
    name_risk = rules.get("file_risk_names") or []
    mult = float(rules.get("file_risk_multiplier", 1.25))

    if meta.extension and meta.extension.lower() in ext_risk:
        return mult
    if any(part in path for part in name_risk) or name in name_risk:
        return mult
    return 1.0


def _location_multiplier(match: Match, rules: dict) -> float:
    """
    Множитель по местоположению: /tests, /examples понижают риск.
    """
    meta = match.file_metadata
    if not meta:
        return 1.0
    path = (meta.path or "").replace("\\", "/").lower()
    low_paths = rules.get("location_low_risk_paths") or []
    mult = float(rules.get("location_low_risk_multiplier", 0.5))

    for segment in low_paths:
        if segment.lower() in path:
            return mult
    return 1.0


def _semantic_multiplier(match: Match, rules: dict) -> float:
    """
    Множитель по семантике (embedding).

    Использует semantic_score (косинусная близость 0.0–1.0),
    переданный из embedding-поиска. При отсутствии score возвращает 1.0.
    """
    score = match.semantic_score
    if score is None:
        return 1.0

    cfg = rules.get("semantic") or {}
    high_thr = float(cfg.get("high_threshold", 0.70))
    critical_thr = float(cfg.get("critical_threshold", 0.82))
    high_mult = float(cfg.get("high_multiplier", 1.20))
    critical_mult = float(cfg.get("critical_multiplier", 1.45))

    if score >= critical_thr:
        return critical_mult
    if score >= high_thr:
        return high_mult
    return 1.0


def _build_justification(
    match: Match,
    base_level: str,
    file_mult: float,
    loc_mult: float,
    sem_mult: float,
) -> str:
    """Формирует краткое обоснование уровня риска."""
    parts = [f"Rule [{match.rule_id}] -> {base_level}"]
    if match.entropy is not None:
        parts.append(f"entropy={match.entropy:.2f}")
    if file_mult > 1.0:
        parts.append("sensitive file type")
    if loc_mult < 1.0:
        parts.append("test/example path (reduced)")
    if match.semantic_score is not None:
        parts.append(f"semantic_score={match.semantic_score:.2f}")
    if sem_mult > 1.0:
        parts.append("semantic boost")
    return "; ".join(parts)


def _clamp_score(score: float) -> float:
    return max(0.0, min(1.0, score))


def score(match: Match, rules_path: str | None = None) -> Finding:
    """
    Определяет степень уязвимости для одного Match.

    Args:
        match: объект от Detection Engine (raw_match, rule_id, file_context, file_metadata, …).
        rules_path: необязательный путь к risk_rules.yaml.

    Returns:
        Finding с risk_score (0.0–1.0), risk_level, justification, remediation_steps.
    """
    rules = load_risk_rules(rules_path)

    base_level_str = _get_base_level(match.rule_id, rules)
    try:
        base_level = RiskLevel(base_level_str)
    except ValueError:
        base_level = RiskLevel.MEDIUM

    base_weight = _level_weight(base_level_str, rules)
    file_mult = _file_multiplier(match, rules)
    loc_mult = _location_multiplier(match, rules)
    sem_mult = _semantic_multiplier(match, rules)

    raw_score = base_weight * file_mult * loc_mult * sem_mult
    risk_score = _clamp_score(raw_score)

    # Уровень можно оставить по базе или пересчитать по итоговому score
    if risk_score >= 0.85:
        risk_level = RiskLevel.CRITICAL
    elif risk_score >= 0.6:
        risk_level = RiskLevel.HIGH
    elif risk_score >= 0.35:
        risk_level = RiskLevel.MEDIUM
    else:
        risk_level = RiskLevel.LOW

    justification = _build_justification(match, base_level_str, file_mult, loc_mult, sem_mult)
    remediation = (rules.get("remediation") or {}).get(risk_level.value, "").strip()
    if not remediation:
        remediation = (rules.get("remediation") or {}).get("Medium", "").strip()

    return Finding(
        risk_score=risk_score,
        risk_level=risk_level,
        justification=justification,
        remediation_steps=remediation,
        match=match,
    )


def score_many(matches: list[Match], rules_path: str | None = None) -> list[Finding]:
    """Оценивает список Match и возвращает список Finding."""
    return [score(m, rules_path) for m in matches]


def score_entropy_result(
    file_path: str,
    mean_entropy: float,
    zscore_cut: float,
    outliers: list[dict],
    rules_path: str | None = None,
) -> list[Finding]:
    """
    Оценивает риски по результату энтропийного скана (совместимость с Eresult).

    Принимает те же поля, что заполняются у Eresult / FastEntropyScanner.scan_file:
    - file_path: путь к файлу (Eresult.file),
    - mean_entropy: средняя энтропия (Eresult.mean_entropy),
    - zscore_cut: порог по Z-score (Eresult.zscore_cut),
    - outliers: список словарей {"line_num": int, "token": str, "entropy": float}.

    Returns:
        Список Finding по одному на каждый outlier.
    """
    matches: list[Match] = []
    for o in outliers:
        line_num = o.get("line_num", 0)
        token = o.get("token", "")
        entropy = o.get("entropy", 0.0)
        matches.append(
            Match.from_entropy_outlier(file_path, line_num, token, entropy)
        )
    return score_many(matches, rules_path)
