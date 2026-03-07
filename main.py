from pathlib import Path

from embeddings.search import embed_repository_and_database


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parent
    database_json_path = repo_root / "embeddings" / "database.json"
    embed_repository_and_database(str(repo_root), str(database_json_path))
