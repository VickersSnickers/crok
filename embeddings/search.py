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


def recall(query: str) -> RecallResult:
    try:
        logger.info(f"tool call recall_memory")
        vector = model.get_text_embedding(query)
        search_result = client.query_points(
            collection_name=COLLECTION_NAME,
            query=vector,
            limit=3,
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

def read_embedding(file_path: str):
    for start_num, window in _read_file_with_sliding_window(file_path):
        save_chunk(filepath=file_path, text=str(window), line=start_num)
