# UAT Gateway Dockerfile
# Epic 6 - Story 6.1: Multi-stage build for optimal image size (< 750MB)

# ============================================
# Stage 1: Builder - Install build dependencies
# ============================================
FROM python:3.11-slim AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js for Playwright
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y nodejs && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Copy package files (must include README for pyproject.toml)
COPY pyproject.toml README.md LICENSE ./
COPY uat_gateway/ ./uat_gateway/

# Install Python dependencies to /install for cleaner copy
RUN pip install --no-cache-dir --target=/install -e .

# Install Playwright browsers (minimal - chromium only)
# Use python -m playwright since playwright binary isn't in PATH
RUN PYTHONPATH=/install python -m playwright install --with-deps chromium

# ============================================
# Stage 2: Runtime - Minimal production image
# ============================================
FROM python:3.11-slim

# Install runtime dependencies only (no build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    postgresql-client \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libdbus-1-3 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    libatspi2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Create non-root user
RUN useradd -m -u 1000 uat && \
    mkdir -p /app /screenshots /app/logs && \
    chown -R uat:uat /app /screenshots /app/logs

WORKDIR /app

# Copy Python environment from builder
COPY --from=builder /install /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy Playwright browsers from builder
COPY --from=builder /root/.cache/ms-playwright /root/.cache/ms-playwright

# Copy application code
COPY --chown=uat:uat uat_gateway/ ./uat_gateway/
COPY --chown=uat:uat migrations/ ./migrations/
COPY --chown=uat:uat alembic.ini ./
COPY --chown=uat:uat pyproject.toml ./
COPY --chown=uat:uat README.md ./
COPY --chown=uat:uat LICENSE ./

# Copy entrypoint script
COPY --chown=uat:uat docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Switch to non-root user
USER uat

# Environment variables (Epic 6 - Story 6.8: All via environment)
ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright \
    # Retention policy (Epic 6 - Story 6.2)
    RESULT_RETENTION_DAYS=30 \
    # Log level (Epic 6 - Story 6.8)
    LOG_LEVEL=INFO

# Expose port
EXPOSE 8889

# Health check (Epic 6 - Story 6.3)
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8889/health/live || exit 1

# Set entrypoint
ENTRYPOINT ["/entrypoint.sh"]

# Start command - use python -m uvicorn to run the FastAPI app
CMD ["python", "-m", "uvicorn", "uat_gateway.main:app", "--host", "0.0.0.0", "--port", "8889"]
