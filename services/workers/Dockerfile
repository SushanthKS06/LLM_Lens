# services/workers/Dockerfile
# Docker image for workers service

FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy SDK
COPY sdk/python /app/sdk/python

# Install Python dependencies
COPY services/workers/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy service code
COPY services/workers /app/services/workers

# Set Python path
ENV PYTHONPATH=/app:$PYTHONPATH

# Run Celery worker
CMD ["celery", "-A", "services.workers.celery_app", "worker", "--loglevel=info"]
