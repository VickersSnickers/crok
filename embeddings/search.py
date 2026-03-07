import os
import uuid
import logging
from typing import List
import qdrant_client
from qdrant_client.http import models
from llama_index.core import Settings
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from dataclasses import dataclass, field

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

logger = logging.getLogger(__name__)

model = HuggingFaceEmbedding(model_name="BAAI/bge-small-en-v1.5")
Settings.node_parser = SentenceSplitter(chunk_size=128, chunk_overlap=50)
Settings.embed_model = model

try:
    client = qdrant_client.QdrantClient(
        host="127.0.0.1", 
        port="6333"
    )
except Exception as e:
    logger.error(f"Failed to init Qdrant client: {e}")
    raise e

VECTOR_SIZE = 384
COLLECTION_NAME = "code"

logger.info(f"initializing the collection {COLLECTION_NAME}")
def init_collection():
    try:
        if not client.collection_exists(collection_name=COLLECTION_NAME):
            client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=models.VectorParams(
                    size=VECTOR_SIZE, 
                    distance=models.Distance.COSINE
                ),
            )
            logger.info(f"Collection '{COLLECTION_NAME}' created.")
    except Exception as e:
        logger.error(f"Error checking/creating collection: {e}")

init_collection()


def save_chunk(filepath: str, text: str, line: int) -> str:
    """
    Useful for storing important information, facts, or context for later retrieval.
    Input should be a string containing the memory to be saved.

    Args:
        text: str to memorize
    """
    try:
        logger.info(f"saving chunk ")
        vector = model.get_text_embedding(text)
        point_id = str(uuid.uuid4())
        client.upsert(
            collection_name=COLLECTION_NAME,
            points=[
                models.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload={"file": filepath,"content": text, "line":line}
                )
            ]
        )
        return "Block saved successfully."
    except Exception as e:
        return f"Error saving memory: {str(e)}"


def recall(query: str, limit: int = 3) -> RecallResult:
    try:
        logger.info(f"tool call recall_memory")
        vector = model.get_text_embedding(query)
        search_result = client.query_points(
            collection_name=COLLECTION_NAME,
            query=vector,
            limit=limit,
            with_payload=True
        )

        matches = [
            RecallMatch(
                score=point.score,
                payload=point.payload,
            )
            for point in search_result.points
        ]

        return RecallResult(query=query, matches=matches)

    except Exception as e:
        return RecallResult(query=query, error=str(e))


# Эталонные запросы для поиска фрагментов, похожих на секреты/ошибки
DEFAULT_SECRET_LIKE_QUERIES = [
    "hardcoded secret password API key credential token",
    "password credential secret key in source code",
    "API key token authentication secret",
    "error exception stack trace debug message",
]


def recall_similar_to_secrets(
    file_path: str,
    queries: list[str] | None = None,
    limit_per_query: int = 15,
    score_threshold: float = 0.5,
) -> list[RecallMatch]:
    """
    Ищет в индексе чанки из файла file_path, семантически похожие на эталонные запросы
    (секреты, пароли, ошибки). Возвращает дедуплицированный список по (file, line).
    """
    queries = queries or DEFAULT_SECRET_LIKE_QUERIES
    file_path = os.path.normpath(os.path.abspath(file_path))
    seen: dict[tuple[str, int], RecallMatch] = {}  # (file, line) -> best match

    for q in queries:
        result = recall(q, limit=limit_per_query)
        if result.error:
            logger.warning(f"recall_similar_to_secrets: recall failed for query {q!r}: {result.error}")
            continue
        for m in result.matches:
            if m.score < score_threshold:
                continue
            path = (m.payload or {}).get("file") or ""
            path = os.path.normpath(os.path.abspath(path))
            if path != file_path:
                continue
            line = (m.payload or {}).get("line") or 0
            key = (path, line)
            if key not in seen or seen[key].score < m.score:
                seen[key] = m

    return list(seen.values())

def _read_file_with_sliding_window(file_path, window_size=10, step=6):
    """
    Read a file with a sliding window approach.
    
    Args:
        file_path (str): Path to the file to read
        window_size (int): Size of the sliding window (number of lines)
        step (int): Step size for moving the window
    
    Yields:
        tuple: (start_line_num, list_of_lines) - starting line number and list of lines in the window
    """
    if window_size <= 0:
        raise ValueError("Window size must be positive")
    if step <= 0:
        raise ValueError("Step size must be positive")
    
    with open(file_path, 'r', encoding='utf-8') as file:
        lines = [line.rstrip('\n\r') for line in file.readlines()]
    
    i = 0
    while i < len(lines):
        end_idx = min(i + window_size, len(lines))
        window_lines = lines[i:end_idx]
        
        yield i + 1, window_lines  # Line numbers start from 1
        
        if i + window_size >= len(lines):
            break
            
        i += step


def has_embeddings_for_file(file_path: str) -> bool:
    """Return True if at least one embedding chunk already exists for file_path."""
    normalized_path = os.path.normpath(os.path.abspath(file_path))
    try:
        points, _ = client.scroll(
            collection_name=COLLECTION_NAME,
            limit=1,
            with_payload=True,
            with_vectors=False,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="file",
                        match=models.MatchValue(value=normalized_path),
                    )
                ]
            ),
        )
    except Exception as e:
        logger.warning(f"has_embeddings_for_file failed for {normalized_path}: {e}")
        return False
    return bool(points)

def read_embedding(file_path: str):
    file_path = os.path.normpath(os.path.abspath(file_path))
    if has_embeddings_for_file(file_path):
        logger.info(f"Embedding already exists for {file_path}, skipping")
        return
    for start_num, window in _read_file_with_sliding_window(file_path):
        save_chunk(filepath=file_path, text=str(window), line=start_num)


def chunk_counts_by_file(repo_root: str) -> dict[str, int]:
    """
    Return chunk counts per file for points whose payload["file"] is under repo_root.
    Uses Qdrant scroll; returns {} on error or if Qdrant is unavailable.
    """
    repo_root = os.path.normpath(os.path.abspath(repo_root))
    counts: dict[str, int] = {}
    try:
        offset = None
        while True:
            result, offset = client.scroll(
                collection_name=COLLECTION_NAME,
                limit=200,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            for point in result:
                path = (point.payload or {}).get("file") or ""
                path = os.path.normpath(os.path.abspath(path))
                if not path.startswith(repo_root):
                    continue
                try:
                    rel = os.path.relpath(path, repo_root)
                except ValueError:
                    rel = path
                counts[rel] = counts.get(rel, 0) + 1
            if offset is None:
                break
    except Exception as e:
        logger.warning(f"chunk_counts_by_file failed: {e}")
        return {}
    return counts
