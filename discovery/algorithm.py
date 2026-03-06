"""
algorithm.py — заглушка алгоритма анализа текста файла.

В будущем здесь будет реализован поиск секретов:
API-ключей, паролей, токенов и других чувствительных данных.
"""

KEYWORDS = [
    "password",
    "secret",
    "api_key",
    "token",
]


def analyze(file_path: str, content: str) -> list[dict]:
    """
    Применяет алгоритм к тексту файла.

    Args:
        file_path: путь к файлу относительно корня репозитория
        content:   текстовое содержимое файла

    Returns:
        Список найденных совпадений. Каждое совпадение — словарь вида:
        {
            "file":    str,   # путь к файлу
            "line":    int,   # номер строки (1-based)
            "match":   str,   # найденная строка / фрагмент
            "type":    str,   # тип секрета / находки
        }
    """
    findings = []

    for line_num, line in enumerate(content.splitlines(), start=1):
        line_lower = line.lower()
        for keyword in KEYWORDS:
            if keyword in line_lower:
                findings.append({
                    "file":  file_path,
                    "line":  line_num,
                    "context": line.strip(),
                    "type":  keyword,
                })

    return findings