#!/bin/bash
set -e

echo "🚀 UAT Gateway Entrypoint"

# Wait for services with simple retry logic
wait_for_db() {
    local max_attempts=30
    local attempt=0

    # Extract host from DATABASE_URL or default to localhost
    local db_host="${DB_HOST:-localhost}"
    local db_port="${DB_PORT:-5432}"
    local use_socket=false

    if [ -n "$DATABASE_URL" ]; then
        # Check if using socket (host=/var/run/postgresql)
        if echo "$DATABASE_URL" | grep -q "host=/var/run"; then
            # Socket-based connection
            db_host="/var/run/postgresql"
            use_socket=true
            echo "⏳ Waiting for PostgreSQL socket at $db_host..."
        else
            # Parse host from postgresql://user:pass@host:port/db
            db_host=$(echo "$DATABASE_URL" | sed -n 's/.*@\([^:]*\):.*/\1/p')
            db_port=$(echo "$DATABASE_URL" | sed -n 's/.*:\([0-9]*\)\/.*/\1/p')
            # Fallback to defaults if parsing failed
            : "${db_host:=localhost}"
            : "${db_port:=5432}"
            echo "⏳ Waiting for PostgreSQL at $db_host:$db_port..."
        fi
    fi

    while [ $attempt -lt $max_attempts ]; do
        if [ "$use_socket" = true ]; then
            # For socket, just check if the socket file exists
            if [ -S "$db_host/.s.PGSQL.$db_port" ]; then
                echo "✅ PostgreSQL socket is ready"
                return 0
            fi
        else
            # For TCP, use pg_isready
            if pg_isready -h "$db_host" -p "$db_port" > /dev/null 2>&1; then
                echo "✅ PostgreSQL is ready"
                return 0
            fi
        fi
        attempt=$((attempt + 1))
        sleep 1
    done
    echo "❌ Timeout waiting for PostgreSQL"
    return 1
}

wait_for_redis() {
    local max_attempts=15
    local attempt=0

    # Extract host from REDIS_URL or default to localhost
    local redis_host="localhost"
    local redis_port=6379

    if [ -n "$REDIS_URL" ]; then
        # Parse host from redis://host:port
        redis_host=$(echo "$REDIS_URL" | sed -n 's|redis://\([^:]*\):.*|\1|p')
        redis_port=$(echo "$REDIS_URL" | sed -n 's|redis://[^:]*:\([0-9]*\).*|\1|p')
        # Fallback to defaults if parsing failed
        : "${redis_host:=localhost}"
        : "${redis_port:=6379}"
    fi

    echo "⏳ Waiting for Redis at $redis_host:$redis_port..."
    while [ $attempt -lt $max_attempts ]; do
        # Use Python since redis-cli is not installed
        if python -c "import socket; s=socket.socket(); s.connect(('$redis_host', $redis_port)); s.close()" 2>/dev/null; then
            echo "✅ Redis is ready"
            return 0
        fi
        attempt=$((attempt + 1))
        sleep 1
    done
    echo "⚠️  Redis not available (optional)"
    return 0
}

# Wait for dependencies
wait_for_db

# Check for Redis URL - if set, wait for it
if [ -n "$REDIS_URL" ]; then
    wait_for_redis
fi

# Create screenshots directory
mkdir -p /app/screenshots

# Initialize database
echo "🔧 Initializing database..."
python -c "
from uat_gateway.database import init_db
try:
    init_db()
    print('✅ Database initialized')
except Exception as e:
    print(f'⚠️  DB init warning: {e}')
"

# Start application
echo "🌟 Starting UAT Gateway server on port ${API_PORT:-8889}..."
exec "$@"
