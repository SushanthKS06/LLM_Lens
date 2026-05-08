# services/ingestion/Dockerfile
# Docker image for ingestion API

FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    librdkafka-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy SDK
COPY sdk/python /app/sdk/python

# Install Python dependencies
COPY services/ingestion/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy service code
COPY services/ingestion /app/services/ingestion

# Set Python path
ENV PYTHONPATH=/app:$PYTHONPATH

# Expose port
EXPOSE 8000

# Run the service
CMD ["python", "-m", "services.ingestion.main"]
