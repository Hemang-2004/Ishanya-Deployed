# ─── Stage 1: builder ────────────────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /build

# System deps needed by EasyOCR / psycopg2 / pdf2image
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        libgl1 \
        libglib2.0-0 \
        poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ─── Stage 2: runtime ────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

WORKDIR /app

# Runtime-only system libs
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 \
        libgl1 \
        libglib2.0-0 \
        poppler-utils \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder stage
COPY --from=builder /install /usr/local

# Copy application code
COPY . .

# Uploads directory (override with a volume mount in production)
RUN mkdir -p /app/uploads && chmod 777 /app/uploads

# Non-root user for security
RUN useradd -m -u 1001 ishanya && chown -R ishanya /app
USER ishanya

EXPOSE 5000

# Health check used by Docker Compose
HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:5000/health || exit 1

# Gunicorn: 4 workers × 2 threads each — tune via GUNICORN_WORKERS / GUNICORN_THREADS env vars
CMD ["sh", "-c", \
     "gunicorn app:app \
      --bind 0.0.0.0:5000 \
      --workers ${GUNICORN_WORKERS:-4} \
      --threads ${GUNICORN_THREADS:-2} \
      --timeout ${GUNICORN_TIMEOUT:-120} \
      --log-level ${LOG_LEVEL:-info} \
      --access-logfile - \
      --error-logfile -"]