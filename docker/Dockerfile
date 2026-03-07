# CPU-only image: no CUDA/torch/llama-index/sentence-transformers
FROM python:3.13-slim

WORKDIR /app

# Install uv and increase timeout for slow/unstable networks
RUN pip install --no-cache-dir uv
ENV UV_HTTP_TIMEOUT=300

# CPU-only runtime deps (no torch, no nvidia-*)
COPY requirements-docker.txt .
RUN uv pip install --system -r requirements-docker.txt

# Copy application code
COPY . .

ENV PYTHONUNBUFFERED=1
ENV FLASK_APP=backend/app.py
ENV FLASK_ENV=production
EXPOSE 5000

CMD ["python", "backend/app.py"]
