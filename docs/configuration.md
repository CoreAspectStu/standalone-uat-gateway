# UAT Gateway Configuration Guide

This guide explains how to configure UAT Gateway using environment variables.

## Overview

UAT Gateway uses **Pydantic Settings** for configuration management. All settings can be configured via:
1. Environment variables
2. `.env` file (for local development)
3. Direct Python configuration (for testing)

The application provides sensible defaults for all settings, so you can start with zero configuration.

---

## Quick Start

### Minimal Configuration (Defaults)

```bash
# No configuration needed - uses SQLite and defaults
uat-gateway serve
```

### Production Configuration

```bash
export DATABASE_URL="postgresql://user:pass@localhost:5432/uat_gateway"
export REDIS_URL="redis://localhost:6379/0"
export ENVIRONMENT="production"

uat-gateway serve
```

---

## Environment Variables

### Application Settings

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `APP_NAME` | string | `"UAT Gateway"` | Application name |
| `DEBUG` | boolean | `false` | Enable debug mode |
| `API_PORT` | integer | `8889` | API server port (1024-65535) |
| `ENVIRONMENT` | string | `"development"` | Environment: `development`, `staging`, or `production` |

### Database Settings

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `DATABASE_URL` | string | `"sqlite:///./uat_gateway.db"` | Database connection string |

**Supported database formats:**
- PostgreSQL: `postgresql://user:password@host:port/database`
- SQLite: `sqlite:///path/to/database.db`
- MySQL: `mysql://user:password@host:port/database`
- MariaDB: `mariadb://user:password@host:port/database`

### Redis Settings

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `REDIS_URL` | string | `None` | Redis connection string (optional) |

**Format:** `redis://host:port/database`

**Note:** Redis is optional. If not provided, caching features will be disabled gracefully.

### Logging Settings

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `LOG_LEVEL` | string | `"INFO"` | Logging level: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |

### Playwright / Browser Settings

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `PLAYWRIGHT_HEADLESS` | boolean | `true` | Run browsers in headless mode |
| `SCREENSHOT_DIR` | string | `"./screenshots"` | Screenshot storage directory |
| `BROWSER_TIMEOUT` | integer | `30000` | Browser timeout in milliseconds |

### Test Execution Settings

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MAX_CONCURRENT_TESTS` | integer | `5` | Maximum concurrent test executions |
| `TEST_TIMEOUT` | integer | `600` | Test timeout in seconds (10 minutes) |

### Data Retention Settings

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `RESULT_RETENTION_DAYS` | integer | `30` | Days to keep test results |
| `SCREENSHOT_RETENTION_DAYS` | integer | `30` | Days to keep screenshots |

### Feature Flags

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `ENABLE_ORCHESTRATOR_MODE` | boolean | `false` | Enable multi-agent orchestrator (v1.1) |
| `ENABLE_DEVLAYER_MCP` | boolean | `false` | Enable DevLayer MCP integration |

---

## Configuration by Environment

### Development

```bash
# .env.development
ENVIRONMENT=development
DEBUG=true
LOG_LEVEL=DEBUG
DATABASE_URL=sqlite:///./uat_gateway_dev.db
# Redis optional - leave unset for local dev
PLAYWRIGHT_HEADLESS=false  # See browser actions during testing
SCREENSHOT_DIR=./dev_screenshots
```

### Staging

```bash
# .env.staging
ENVIRONMENT=staging
DEBUG=false
LOG_LEVEL=INFO
DATABASE_URL=postgresql://uat_staging:password@staging-db.example.com:5432/uat_gateway
REDIS_URL=redis://staging-redis.example.com:6379/0
PLAYWRIGHT_HEADLESS=true
SCREENSHOT_DIR=/var/lib/uat-gateway/screenshots
RESULT_RETENTION_DAYS=14
```

### Production

```bash
# .env.production
ENVIRONMENT=production
DEBUG=false
LOG_LEVEL=WARNING
DATABASE_URL=postgresql://uat_prod:CHANGEME@prod-db.example.com:5432/uat_gateway
REDIS_URL=redis://prod-redis.example.com:6379/0
PLAYWRIGHT_HEADLESS=true
SCREENSHOT_DIR=/var/lib/uat-gateway/screenshots
RESULT_RETENTION_DAYS=30
MAX_CONCURRENT_TESTS=10
```

---

## Docker Compose Configuration

### Using Environment Files

```yaml
# docker-compose.yml
services:
  app:
    image: uat-gateway:latest
    env_file:
      - .env.production
    # Or override specific variables:
    environment:
      - DATABASE_URL=postgresql://uat:password@postgres:5432/uat_gateway
```

### Passing Secrets

```yaml
services:
  app:
    image: uat-gateway:latest
    environment:
      - DATABASE_URL=${DATABASE_URL}
      - REDIS_URL=${REDIS_URL}
    secrets:
      - db_password
```

---

## Kubernetes Configuration

### ConfigMap

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: uat-gateway-config
data:
  ENVIRONMENT: "production"
  LOG_LEVEL: "INFO"
  API_PORT: "8889"
  PLAYWRIGHT_HEADLESS: "true"
  MAX_CONCURRENT_TESTS: "10"
  RESULT_RETENTION_DAYS: "30"
```

### Secret

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: uat-gateway-secrets
type: Opaque
stringData:
  DATABASE_URL: "postgresql://user:password@postgres:5432/uat_gateway"
  REDIS_URL: "redis://redis:6379/0"
```

### Deployment

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: uat-gateway
spec:
  template:
    spec:
      containers:
      - name: uat-gateway
        image: uat-gateway:latest
        envFrom:
        - configMapRef:
            name: uat-gateway-config
        - secretRef:
            name: uat-gateway-secrets
```

---

## Security Considerations

### Secrets Management

**❌ DON'T:**
- Commit `.env` files to version control
- Include secrets in Docker images
- Log database URLs or passwords

**✅ DO:**
- Use secret management tools (HashiCorp Vault, AWS Secrets Manager, etc.)
- Mount secrets as files or environment variables at runtime
- Use `.env.example` with placeholder values

### Secrets Management Tools

| Tool | Description |
|------|-------------|
| **HashiCorp Vault** | Enterprise secrets management |
| **AWS Secrets Manager** | AWS-hosted secrets service |
| **Azure Key Vault** | Azure-hosted secrets service |
| **Kubernetes Secrets** | Built-in K8s secrets (base64 encoded) |
| **Docker Secrets** | Swarm-based secrets management |

### Example: Using Docker Secrets

```yaml
# docker-compose.yml
services:
  app:
    image: uat-gateway:latest
    secrets:
      - db_password
    environment:
      - DATABASE_URL=postgresql://uat:${DB_PASSWORD}@postgres:5432/uat_gateway

secrets:
  db_password:
    external: true
```

```bash
# Create secret
echo "your_secure_password" | docker secret create db_password -
```

---

## Validation and Error Messages

### Invalid Environment

```bash
export ENVIRONMENT="invalid"
uat-gateway serve
```

**Error:**
```
ValidationError: ENVIRONMENT must be one of ['development', 'staging', 'production']
```

### Invalid Database URL

```bash
export DATABASE_URL="invalid://url"
uat-gateway serve
```

**Error:**
```
ValidationError: DATABASE_URL must start with one of: postgresql://, sqlite:///, mysql://, mariadb://.
Got: invalid://url...
```

### Invalid Redis URL

```bash
export REDIS_URL="http://redis:6379"
uat-gateway serve
```

**Error:**
```
ValidationError: REDIS_URL must start with 'redis://'.
Got: http://redis:6379...
```

### Invalid API Port

```bash
export API_PORT=80
uat-gateway serve
```

**Error:**
```
ValidationError: API_PORT must be between 1024 and 65535.
Got: 80
```

---

## Testing Configuration

### Verify Current Settings

```bash
# Check health endpoint (includes version)
curl http://localhost:8889/health
```

### Test with Defaults

```bash
# Clear all environment variables
unset DATABASE_URL REDIS_URL LOG_LEVEL API_PORT

# Start with defaults
uat-gateway serve
```

### Test with Custom Settings

```bash
# Set custom values
export DATABASE_URL="postgresql://test:test@localhost:5432/test_db"
export LOG_LEVEL="DEBUG"
export API_PORT=9000

# Start application
uat-gateway serve
```

### Test with .env File

```bash
# Create .env file
cat > .env << EOF
DATABASE_URL=postgresql://test:test@localhost:5432/test_db
LOG_LEVEL=DEBUG
API_PORT=9000
EOF

# Start application (loads .env automatically)
uat-gateway serve
```

---

## Troubleshooting

### Issue: "DATABASE_URL cannot be empty"

**Solution:** Set `DATABASE_URL` environment variable or ensure `.env` file contains it.

### Issue: "Port already in use"

**Solution:** Change `API_PORT` to a different value.

### Issue: Redis connection errors

**Solution:** Either:
1. Ensure `REDIS_URL` is correctly formatted
2. Unset `REDIS_URL` to disable Redis (optional feature)

### Issue: Screenshots directory not created

**Solution:** Ensure `SCREENSHOT_DIR` path exists or the application has write permissions.

---

## Environment Variable Reference

All environment variables are read at application startup. Changes require restart.

**Pydantic Settings features:**
- Case-insensitive variable names (`database_url` = `DATABASE_URL`)
- Type validation and conversion
- Clear error messages on invalid values
- `.env` file auto-loading from current directory

---

## Related Documentation

- [Monitoring Guide](monitoring.md) - Health endpoints and alerts
- [README.md](../README.md) - Quick start guide
