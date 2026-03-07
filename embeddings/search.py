import json
import logging
import os
import uuid
from pathlib import Path
from typing import List

import qdrant_client
from llama_index.core import Settings
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from qdrant_client.http import models

logger = logging.getLogger(__name__)

model = HuggingFaceEmbedding(model_name="BAAI/bge-small-en-v1.5")
Settings.node_parser = SentenceSplitter(chunk_size=128, chunk_overlap=50)
Settings.embed_model = model

try:
    client = qdrant_client.QdrantClient(
        host=os.getenv("DATABASE_URL"),
        port=os.getenv("DATABASE_PORT"),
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
                    size=VECTOR_SIZE, distance=models.Distance.COSINE
                ),
            )
            logger.info(f"Collection '{COLLECTION_NAME}' created.")
    except Exception as e:
        logger.error(f"Error checking/creating collection: {e}")


init_collection()


def save_chunk(filepath: str, text: str, line: int) -> str:
    """
    Save a text chunk and its source metadata to the vector database.
    """
    try:
        logger.info("saving chunk")
        vector = model.get_text_embedding(text)
        point_id = str(uuid.uuid4())
        client.upsert(
            collection_name=COLLECTION_NAME,
            points=[
                models.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload={"file": filepath, "content": text, "line": line},
                )
            ],
        )
        return "Block saved successfully."
    except Exception as e:
        return f"Error saving memory: {str(e)}"


def recall(query: str) -> List[str]:
    """
    Retrieve top 3 matching entries for the query.
    """
    try:
        logger.info("tool call recall_memory")
        vector = model.get_text_embedding(query)
        search_result = client.query_points(
            collection_name=COLLECTION_NAME,
            query=vector,
            limit=3,
            with_payload=True,
        )
        memories = str(search_result)

        if not memories:
            return ["No relevant entries found."]

        return memories
    except Exception as e:
        return [f"Error retrieving: {str(e)}"]


def _read_file_with_sliding_window(file_path: str, window_size: int = 10, step: int = 6):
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

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            lines = [line.rstrip("\n\r") for line in file.readlines()]
    except (UnicodeDecodeError, OSError) as exc:
        logger.warning("Skipping non-text or unreadable file %s: %s", file_path, exc)
        return

    i = 0
    while i < len(lines):
        end_idx = min(i + window_size, len(lines))
        window_lines = lines[i:end_idx]

        yield i + 1, window_lines

        if i + window_size >= len(lines):
            break

        i += step


def read_embedding(file_path: str):
    for start_num, window in _read_file_with_sliding_window(file_path):
        save_chunk(filepath=file_path, text=str(window), line=start_num)


def discover_repo_files(repo_root: str) -> List[str]:
    """
    Discover all regular files in a repository except VCS metadata folders.
    """
    root = Path(repo_root)
    file_paths: List[str] = []

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if ".git" in path.parts:
            continue
        file_paths.append(str(path))

    return sorted(file_paths)


def embed_repository_files(repo_root: str):
    """
    Discover all files in the repo and embed them using read_embedding(file_path).
    """
    for file_path in discover_repo_files(repo_root):
        read_embedding(file_path)


def embed_database_json(database_json_path: str):
    """
    Parse database.json and save each entry as an embedding chunk.
    """
    with open(database_json_path, "r", encoding="utf-8") as db_file:
        records = json.load(db_file)

    if not isinstance(records, list):
        raise ValueError("database.json must contain a JSON list")

    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            continue
        save_chunk(filepath=database_json_path, text=json.dumps(record), line=index)


def embed_repository_and_database(repo_root: str, database_json_path: str):
    """
    1) Discover all files in the repository and embed them.
    2) Process database.json and save each record embedding.
    """
    embed_repository_files(repo_root)
    embed_database_json(database_json_path)
