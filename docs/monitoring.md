# UAT Gateway Monitoring Guide

This guide explains how to monitor UAT Gateway using the health endpoints.

## Health Endpoints

### Main Health Check: `GET /health`

Returns overall system health status.

**Response:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "database": "connected",
  "redis": "connected"
}
```

**Status values:**
- `healthy` - All systems operational
- `unhealthy` - One or more systems down (check individual endpoints)

**Response time target:** < 100ms

---

### Readiness Probe: `GET /health/ready`

Indicates whether the application can handle requests.

**Response (200 OK):**
```json
{
  "status": "ready"
}
```

**Response (503 Service Unavailable):**
```json
{
  "status": "not_ready",
  "reason": "database connection failed"
}
```

**Use case:** Kubernetes readiness probe - removes pod from service if not ready.

---

### Liveness Probe: `GET /health/live`

Indicates whether the process is running.

**Response (200 OK):**
```json
{
  "status": "alive"
}
```

**Use case:** Kubernetes liveness probe - restarts pod if unresponsive.

---

### Database Check: `GET /health/db`

Returns detailed database connection status.

**Response:**
```json
{
  "status": "connected",
  "database_url": "***"
}
```

---

### Version: `GET /version`

Returns the current application version.

**Response:**
```json
{
  "version": "1.0.0",
  "name": "UAT Gateway"
}
```

---

## Kubernetes Monitoring

### Deployment Configuration

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: uat-gateway
spec:
  replicas: 2
  selector:
    matchLabels:
      app: uat-gateway
  template:
    metadata:
      labels:
        app: uat-gateway
    spec:
      containers:
      - name: uat-gateway
        image: uat-gateway:latest
        ports:
        - containerPort: 8889
        # Liveness probe
        livenessProbe:
          httpGet:
            path: /health/live
            port: 8889
          initialDelaySeconds: 10
          periodSeconds: 10
          timeoutSeconds: 5
          failureThreshold: 3
        # Readiness probe
        readinessProbe:
          httpGet:
            path: /health/ready
            port: 8889
          initialDelaySeconds: 5
          periodSeconds: 5
          timeoutSeconds: 3
          failureThreshold: 3
        # Startup probe
        startupProbe:
          httpGet:
            path: /health
            port: 8889
          initialDelaySeconds: 0
          periodSeconds: 5
          timeoutSeconds: 3
          failureThreshold: 12
        env:
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef:
              name: uat-gateway-secrets
              key: database-url
        - name: REDIS_URL
          valueFrom:
            secretKeyRef:
              name: uat-gateway-secrets
              key: redis-url
```

### Service Configuration

```yaml
apiVersion: v1
kind: Service
metadata:
  name: uat-gateway
spec:
  selector:
    app: uat-gateway
  ports:
  - port: 80
    targetPort: 8889
  type: ClusterIP
```

---

## Prometheus Monitoring

### ServiceMonitor for Prometheus Operator

```yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: uat-gateway
spec:
  selector:
    matchLabels:
      app: uat-gateway
  endpoints:
  - port: http
    path: /health
    interval: 30s
```

### Manual Prometheus Configuration

```prometheus
# prometheus.yml
scrape_configs:
  - job_name: 'uat-gateway'
    metrics_path: /health
    static_configs:
      - targets: ['uat-gateway:8889']
    scrape_interval: 30s
```

---

## Alerting Recommendations

### Critical Alerts

| Alert | Condition | Severity |
|-------|-----------|----------|
| Service Down | `/health/live` returns non-200 | Critical |
| Database Down | `/health/db` status is "disconnected" | Critical |
| Service Unhealthy | `/health` status is "unhealthy" | Warning |
| High Response Time | `/health` response time > 500ms | Warning |

### Example Alert Rules (Prometheus)

```yaml
groups:
- name: uat-gateway
  rules:
  # Service down alert
  - alert: UATGatewayDown
    expr: up{job="uat-gateway"} == 0
    for: 1m
    labels:
      severity: critical
    annotations:
      summary: "UAT Gateway is down"
      description: "{{ $labels.instance }} has been down for more than 1 minute."

  # Database connection alert
  - alert: UATGatewayDatabaseDown
    expr: uat_gateway_database_up == 0
    for: 2m
    labels:
      severity: critical
    annotations:
      summary: "UAT Gateway database connection lost"
      description: "Database has been disconnected for more than 2 minutes."

  # High response time alert
  - alert: UATGatewaySlowResponse
    expr: http_request_duration_seconds{quantile="0.95"} > 0.5
    for: 5m
    labels:
      severity: warning
    annotations:
      summary: "UAT Gateway response time degraded"
      description: "95th percentile response time is above 500ms."
```

---

## Docker Health Checks

### docker-compose.yml

```yaml
services:
  app:
    image: uat-gateway:latest
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8889/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 10s
```

### Dockerfile

```dockerfile
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8889/health || exit 1
```

---

## Testing Health Endpoints

### Test with all services healthy

```bash
# Main health check
curl http://localhost:8889/health | jq
# {"status":"healthy","version":"1.0.0","database":"connected","redis":"connected"}

# Readiness probe
curl http://localhost:8889/health/ready | jq
# {"status":"ready"}

# Liveness probe
curl http://localhost:8889/health/live | jq
# {"status":"alive"}

# Database check
curl http://localhost:8889/health/db | jq
# {"status":"connected","database_url":"***"}

# Version
curl http://localhost:8889/version | jq
# {"version":"1.0.0","name":"UAT Gateway"}
```

### Test with database down

```bash
# Stop PostgreSQL
docker compose stop postgres

# Check health endpoint
curl http://localhost:8889/health | jq
# {"status":"unhealthy","version":"1.0.0","database":"disconnected","redis":"connected"}

# Check database endpoint
curl http://localhost:8889/health/db | jq
# {"status":"disconnected","database_url":"***"}

# Restart PostgreSQL
docker compose start postgres
```

### Test with Redis down

```bash
# Stop Redis
docker compose stop redis

# Check health endpoint
curl http://localhost:8889/health | jq
# {"status":"healthy","version":"1.0.0","database":"connected","redis":"disconnected"}

# Note: Redis is optional, so status remains "healthy" even when Redis is down
```

---

## Response Time Benchmarks

| Endpoint | Target | 95th Percentile |
|----------|--------|-----------------|
| GET /health | < 100ms | < 50ms |
| GET /health/ready | < 50ms | < 25ms |
| GET /health/live | < 25ms | < 10ms |
| GET /health/db | < 100ms | < 50ms |
| GET /version | < 25ms | < 10ms |

---

## Troubleshooting

### Service shows "unhealthy"

1. Check `/health/db` for database connectivity
2. Check `/health` for detailed status
3. Verify environment variables are set correctly
4. Check application logs for errors

### Pod is restarting

1. Check liveness probe logs
2. Verify the application is not crashing on startup
3. Increase `initialDelaySeconds` if startup takes longer

### Pod not receiving traffic

1. Check readiness probe status
2. Verify readiness probe is returning 200 OK
3. Check Service selector matches pod labels

---

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `DATABASE_URL` | PostgreSQL connection string | Yes |
| `REDIS_URL` | Redis connection string | No |
| `ENVIRONMENT` | Environment name (development/staging/production) | No |
| `LOG_LEVEL` | Logging level (DEBUG/INFO/WARNING/ERROR) | No |
