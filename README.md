# CROK

**Repository secret scanner with risk assessment.** CROK scans source code for hardcoded secrets, high-entropy strings, and patterns similar to known credentials, then scores findings by risk level (Critical, High, Medium, Low).

<img width="1280" height="720" alt="image" src="https://github.com/user-attachments/assets/27912987-8c03-464d-b0c8-14dd227a93e9" />


## Features

- **Secret detection** — Finds API keys, tokens, passwords, private keys, and other sensitive patterns
- **Entropy analysis** — Flags high-entropy strings that may be encoded secrets
- **Risk scoring** — Configurable rules in `risk_rules.yaml` (e.g. SSH keys → Critical, GitHub tokens → High)
- **Semantic search** — Optional Qdrant-backed similarity to known secret patterns (when embeddings are available)
- **Git history** — Commit-based stats and per-author risk metrics
- **Web UI** — Flask app to run scans, view reports, browse files, and export findings

<img width="1920" height="1080" alt="image" src="https://github.com/user-attachments/assets/2147e6af-035e-464e-b792-737f6a78a54f" />



<img width="1920" height="1080" alt="image" src="https://github.com/user-attachments/assets/bc324244-5736-4e01-8a90-5ac2d649c9ee" />




<img width="1920" height="1080" alt="image" src="https://github.com/user-attachments/assets/2370faa1-3b33-41a7-85cd-0c589744622b" />



## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/install/)

## Run with Docker Compose

1. **Start the stack** (Qdrant + app):

   ```bash
   docker-compose up -d
   ```

2. **Open the app** in your browser:

   ```
   http://localhost:5000
   ```

3. **Stop the stack** when done:

   ```bash
   docker-compose down
   ```

### Services

| Service   | Image / build      | Ports              | Description                    |
|----------|--------------------|--------------------|--------------------------------|
| **qdrant** | `qdrant/qdrant:latest` | 6333 (HTTP), 6334 (gRPC) | Vector DB for semantic search |
| **app**    | Built from `Dockerfile` | 5000                | Flask web app and scanner      |

The app waits for Qdrant to be healthy before starting. The `risk_rules.yaml` from the project root is mounted read-only into the app container so you can tune risk levels without rebuilding.

### Scanning a repository from Docker

The UI asks for a **path** to the repository. Inside the container, only the path you mount is visible. To scan your repo:

1. Mount it when starting the stack. Edit `docker-compose.yml` and add a volume to the `app` service, for example:

   ```yaml
   app:
     ...
     volumes:
       - ./risk_rules.yaml:/app/risk_rules.yaml:ro
       - /path/on/host/to/your-repo:/scan:ro
   ```

2. Restart: `docker-compose up -d`

3. In the UI, use the path **inside the container**: `/scan` (or whatever mount path you chose).

Alternatively, run the app [locally](#running-locally) and use a path on your machine.

## Running locally

For development or to scan repos without mounting them in Docker:

1. **Python 3.11+** and [uv](https://github.com/astral-sh/uv) (or pip):

   ```bash
   uv sync
   # or: pip install -e .
   ```

2. **Start Qdrant** (for embedding/semantic features):

   ```bash
   docker-compose up -d qdrant
   ```

3. **Run the app**:

   ```bash
   python main.py
   # or: flask run --host=0.0.0.0 --port=5000
   ```

4. Open **http://localhost:5000** and enter a path to a repository on your machine.

## Configuration

- **`risk_rules.yaml`** — Rule IDs and risk levels, file-type multipliers, and paths that lower risk (e.g. tests). Edit this file to match your policy.
- **Environment (Docker)** — The app uses `DATABASE_URL=qdrant`, `DATABASE_PORT=6333`, and `FLASK_ENV=production`; Qdrant is reached at the `qdrant` hostname.

## Project structure (overview)

- **`backend/`** — Flask app, routes, and HTML templates
- **`discovery/`** — Repo traversal and scan orchestration
- **`risk_scorer/`** — Risk levels and scoring logic
- **`entropy/`** — Entropy-based detection
- **`embeddings/`** — Qdrant indexing and semantic search (optional)
- **`git_history/`** — Commit analysis and per-author stats

## License

See repository for license information.
