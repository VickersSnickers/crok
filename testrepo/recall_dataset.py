import json
import sys
import os
from dataclasses import dataclass, field

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from embeddings.search import recall


@dataclass
class RecallMatch:
    score: float
    payload: dict


@dataclass
class RecallResult:
    query: str
    matches: list[RecallMatch] = field(default_factory=list)
    error: str | None = None

    @property
    def found(self) -> bool:
        return len(self.matches) > 0


@dataclass
class DatasetItemResult:
    name: str
    severity: str
    snippet: str
    recall: RecallResult | None = None


@dataclass
class DatasetRecallReport:
    source_file: str
    items: list[DatasetItemResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.items)

    @property
    def found_count(self) -> int:
        return sum(1 for i in self.items if i.recall and i.recall.found)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.items if i.recall and i.recall.error)

    def print_summary(self):
        print(f"\n{'=' * 60}")
        print(f"  Файл    : {self.source_file}")
        print(f"  Всего   : {self.total}")
        print(f"  Найдено : {self.found_count}")
        print(f"  Ошибок  : {self.error_count}")
        print(f"{'=' * 60}\n")

    def print_full(self):
        for item in self.items:
            print(f"[{item.severity}] {item.name}")
            if item.recall is None:
                print("  → пропущен (нет snippet)")
            elif item.recall.error:
                print(f"  → ошибка: {item.recall.error}")
            elif item.recall.found:
                for m in item.recall.matches:
                    print(f"  → score={m.score:.3f} | {m.payload}")
            else:
                print("  → нет совпадений")
            print()


RECALL_THRESHOLD = 0.9


def run_recall_on_dataset(json_path: str, threshold: float = RECALL_THRESHOLD) -> DatasetRecallReport:
    report = DatasetRecallReport(source_file=json_path)

    with open(json_path, 'r', encoding='utf-8') as f:
        items = json.load(f)

    for i, item in enumerate(items):
        name     = item.get('name', f'item_{i}')
        severity = item.get('severity', 'Unknown')
        snippet  = item.get('code_snippet', '')

        dataset_item = DatasetItemResult(
            name=name,
            severity=severity,
            snippet=snippet,
        )

        if not snippet:
            print(f"[пропущен] {name} — нет code_snippet")
            report.items.append(dataset_item)
            continue

        print(f"[recall] {name}")
        raw = recall(snippet)

        if isinstance(raw, str):
            dataset_item.recall = RecallResult(query=snippet, error=raw if raw.startswith("Error") else None)
        else:
            raw.matches = [m for m in raw.matches if m.score >= threshold]
            dataset_item.recall = raw

        report.items.append(dataset_item)

    return report


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "dataset.json"
    threshold = float(sys.argv[2]) if len(sys.argv) > 2 else RECALL_THRESHOLD
    report = run_recall_on_dataset(path, threshold=threshold)
    report.print_full()
    report.print_summary()


secret = "import subprocess\nbranch = input(\"Enter branch name: \")\nsubprocess.run(f\"git checkout {branch}\", shell=True)"