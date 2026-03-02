FROM python:3.11-slim

# System dependencies for arch, scipy, numpy C extensions and cron
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gfortran \
    cron \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create required directories
RUN mkdir -p /app/data /app/output /app/logs

# Make entrypoint executable
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
