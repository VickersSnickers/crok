FROM python:3.11-slim

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy dependency files first for better caching
COPY pyproject.toml uv.lock* ./

# Install dependencies using uv
RUN if [ -f uv.lock ]; then \
        uv sync --frozen; \
    else \
        uv pip install -e .; \
    fi

# Copy application code
COPY . .

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV FLASK_APP=backend/app.py
ENV FLASK_ENV=production

# Expose Flask port
EXPOSE 5000

# Run the application
CMD ["python", "backend/app.py"]
