# API image for deployment experiments. NOTE: the sandbox needs the host Docker daemon, which is deliberately NOT
# available inside this container (never mount the Docker socket into it). For local use run the backend on the host.
FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY migrations ./migrations
RUN useradd -m appuser
RUN mkdir -p /app/data && chown -R appuser:appuser /app/data
USER appuser
CMD ["sh", "-c", "python -m app.database.migrate && uvicorn app.main:app_factory --factory --host 0.0.0.0 --port ${PORT:-8000}"]
