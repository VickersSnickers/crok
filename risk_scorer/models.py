"""
Модели входных и выходных данных Risk Scorer.

Match — объект от Detection Engine.
Finding — объект для передачи в Reporter.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RiskLevel(str, Enum):
    """Уровень критичности находки."""
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


@dataclass
class FileMetadata:
    """Метаданные файла с находкой."""
    path: str
    extension: str = ""
    size_bytes: int = 0

    @classmethod
    def from_path(cls, path: str, size_bytes: int = 0) -> "FileMetadata":
        ext = ""
        if "." in path:
            ext = "." + path.rsplit(".", 1)[-1].lower()
        return cls(path=path, extension=ext, size_bytes=size_bytes)


@dataclass
class Match:
    """
    Входные данные от Detection Engine.

    raw_match: найденная строка (замаскированная для безопасности).
    rule_id: идентификатор сработавшего правила (например, aws-secret-key).
    file_context: 3–5 строк кода до и после находки.
    file_metadata: путь, расширение и размер файла.
    embedding_vector: семантический вектор фрагмента (опционально, при ИИ-слое).
    """
    raw_match: str
    rule_id: str
    file_context: str = ""
    file_metadata: FileMetadata | None = None
    embedding_vector: list[float] | None = None

    # Дополнительные поля для совместимости с discovery (line, type и т.д.)
    line: int | None = None
    type: str = ""

    # Совместимость с Eresult (entropy.py): энтропия токена при создании из outlier
    entropy: float | None = None

    # Косинусная близость из embedding-поиска (0.0-1.0)
    semantic_score: float | None = None

    @classmethod
    def from_entropy_outlier(
        cls,
        file_path: str,
        line_num: int,
        token: str,
        entropy: float,
        *,
        mask_token: bool = True,
        file_context: str = "",
        size_bytes: int = 0,
    ) -> "Match":
        """
        Создаёт Match из одного outlier Eresult / FastEntropyScanner.scan_file.

        Поля Eresult: file, total_tokens, mean_entropy, zscore_cut, outliers.
        Каждый outlier: {"line_num": int, "token": str, "entropy": float}.
        """
        raw = token
        if mask_token and len(token) > 8:
            raw = token[:4] + "***" + token[-2:] if len(token) > 10 else "***"
        metadata = FileMetadata.from_path(file_path, size_bytes)
        return cls(
            raw_match=raw,
            rule_id="high-entropy",
            file_context=file_context,
            file_metadata=metadata,
            line=line_num,
            type="high-entropy",
            entropy=entropy,
        )

    @classmethod
    def from_discovery_finding(
        cls,
        file_path: str,
        line: int,
        match: str,
        rule_type: str,
        file_context: str = "",
        size_bytes: int = 0,
        semantic_score: float | None = None,
    ) -> "Match":
        """Создаёт Match из результата discovery.algorithm (file, line, match, type)."""
        rule_id = rule_type.replace(" ", "-").lower() if rule_type else "unknown"
        metadata = FileMetadata.from_path(file_path, size_bytes)
        return cls(
            raw_match=match,
            rule_id=rule_id,
            file_context=file_context,
            file_metadata=metadata,
            line=line,
            type=rule_type,
            semantic_score=semantic_score,
        )


@dataclass
class Finding:
    """
    Результат оценки риска для передачи в Reporter.

    risk_score: число 0.0–1.0.
    risk_level: категория Critical | High | Medium | Low.
    justification: краткое обоснование.
    remediation_steps: инструкция по устранению.
    """
    risk_score: float
    risk_level: RiskLevel
    justification: str
    remediation_steps: str
    # Ссылка на исходный Match для отчёта
    match: Match | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_score": self.risk_score,
            "risk_level": self.risk_level.value,
            "justification": self.justification,
            "remediation_steps": self.remediation_steps,
        }
