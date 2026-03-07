import json
import sys
import os
from dataclasses import dataclass, field

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from embeddings.search import recall

THRESHOLD = 0.9
hits = []


def run(json_path: str, threshold: float = THRESHOLD):
    with open(json_path, 'r', encoding='utf-8') as f:
        items = json.load(f)

    for i, item in enumerate(items):
        snippet = item.get('code_snippet', '')
        if not snippet:
            continue

        result = recall(snippet)
        
        for i in result.matches:
            if i.score > THRESHOLD:
                hits.append((i.score, i.payload, snippet, item.get('severity')))

    return hits


def read_hits():
    path = sys.argv[1] if len(sys.argv) > 1 else "embeddings/database.json"
    threshold = float(sys.argv[2]) if len(sys.argv) > 2 else THRESHOLD

    hits = run(path, threshold)
    print(f"\nИтого выше {threshold}: {len(hits)}")