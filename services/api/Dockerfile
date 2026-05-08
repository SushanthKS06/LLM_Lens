# services/api/Dockerfile
# Docker image for API service

FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy SDK
COPY sdk/python /app/sdk/python

# Install Python dependencies
COPY services/api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy service code
COPY services/api /app/services/api

# Set Python path
ENV PYTHONPATH=/app:$PYTHONPATH

# Expose port
EXPOSE 8001

# Run the service
CMD ["python", "-m", "services.api.main"]
