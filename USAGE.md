# UAT Gateway - Usage Guide

**Complete user documentation for the Standalone UAT Gateway**

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Web UI Guide](#web-ui-guide)
5. [REST API Reference](#rest-api-reference)
6. [Spec File Formats](#spec-file-formats)
7. [Conditional Testing](#conditional-testing)
8. [CI/CD Integration](#cicd-integration)
9. [Deployment](#deployment)
10. [Monitoring](#monitoring)
11. [Troubleshooting](#troubleshooting)

---

## Quick Start

### 1. Start with Docker (Recommended)

```bash
# Clone the repository
git clone https://github.com/your-org/standalone-uat-gateway.git
cd standalone-uat-gateway

# Start with Docker Compose
docker-compose up -d

# Open the Web UI
open http://localhost:8889/ui
```

### 2. Start Locally with Python

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
cd uat_gateway
pip install -e .

# Run database migrations
alembic upgrade head

# Start the server
uvicorn uat_gateway.main:app --host 0.0.0.0 --port 8889 --reload
```

### 3. Your First Test

Once running, access the Web UI at `http://localhost:8889/ui`:

1. **Create a Project** → Click "New Project"
2. **Upload a Spec** → Use YAML, XML, Markdown, or AutoCoder format
3. **Run Tests** → Click "Run Tests" button
4. **View Results** → Real-time progress and failure details

---

## Installation

### Requirements

- Python 3.11+
- PostgreSQL 14+ (or SQLite for development)
- Node.js 20+ (for UI development)
- 2GB RAM minimum, 4GB recommended

### Backend Installation

```bash
# Install system dependencies (Ubuntu/Debian)
sudo apt-get update
sudo apt-get install -y python3.11 python3.11-venv postgresql redis-server

# Install Playwright browsers
pip install playwright
playwright install --with-deps chromium
```

### Frontend Installation (Development)

```bash
cd uat_gateway/web
# The UI is built with vanilla HTML/CSS/JS
# No build step required for development
```

### Production Build

```bash
# Build optimized Docker image
docker build -t uat-gateway:v1.0.0 .
```

---

## Configuration

All configuration is done via environment variables. Create a `.env` file:

```bash
# Database
DATABASE_URL=postgresql://user:pass@localhost:5432/uat_gateway
# or for development:
DATABASE_URL=sqlite:///./uat_gateway.db

# Redis (optional - for caching)
REDIS_URL=redis://localhost:6379

# Server
API_PORT=8889
LOG_LEVEL=INFO

# Test Execution
BASE_URL=http://localhost:3000
SCREENSHOT_DIR=./screenshots
BROWSER_TIMEOUT=30000
TEST_TIMEOUT=600

# Retention Policy (Epic 6)
RESULT_RETENTION_DAYS=30

# Feature Flags
ENABLE_DEVLAYER_MCP=false
ENABLE_ORCHESTRATOR_MODE=false

# DevLayer MCP (Epic 8 - optional)
DEVLAYER_MCP_ENDPOINT=http://localhost:3000/mcp
DEVLAYER_API_KEY=your-key

# Kanban Integration (Epic 8 - optional)
KANBAN_BACKEND=linear  # or 'github'
LINEAR_API_KEY=lin_api_xxxxx
LINEAR_TEAM_KEY=UAT

# GitHub Projects
GITHUB_TOKEN=ghp_xxxxx
GITHUB_OWNER=your-org
GITHUB_REPO=your-repo
GITHUB_PROJECT_NUMBER=1
```

---

## Web UI Guide

### Accessing the UI

```
http://localhost:8889/ui
```

### Pages Overview

#### Projects Page
- View all projects in card or list view
- Search projects by name
- Create new projects
- View spec count and test count

#### Test Runs Page
- View all test runs with status indicators
- Filter by project and status
- Stop running tests
- Export results as JSON

#### Results Page
- Statistics cards (Total, Passed, Failed, Pass Rate)
- Pass/Fail pie chart
- Test duration trend chart
- Historical analysis

#### Settings Page
- Configure API URL
- Toggle auto-refresh
- Set refresh interval
- Clean up old test data

### Dark Mode

Toggle dark mode using the moon/sun icon in the sidebar footer.

The theme preference is persisted in browser localStorage.

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Escape` | Close modal |
| `Ctrl/Cmd + K` | Focus search bar |

---

## REST API Reference

### Base URL

```
http://localhost:8889
```

### API Endpoints

#### Projects

```http
# List all projects
GET /api/projects

# Create a project
POST /api/projects
Content-Type: application/json

{
  "name": "My Web App",
  "description": "E-commerce application testing"
}

# Get project details
GET /api/projects/{project_id}

# Delete a project
DELETE /api/projects/{project_id}
```

#### Specs

```http
# Upload a spec file
POST /api/projects/{project_id}/specs
Content-Type: multipart/form-data

# List specs for a project
GET /api/projects/{project_id}/specs

# Get spec details
GET /api/projects/{project_id}/specs/{spec_id}

# Delete a spec
DELETE /api/projects/{project_id}/specs/{spec_id}
```

#### Test Execution

```http
# Run tests
POST /api/tests/run
Content-Type: application/json

{
  "project_id": "uuid",
  "spec_id": "uuid",
  "callback_url": "https://my-ci.com/webhook"  # optional
}

# Response:
{
  "test_id": "uuid",
  "status": "queued",
  "message": "Test queued for execution"
}

# Get test status
GET /api/tests/{test_id}

# Response:
{
  "test_id": "uuid",
  "status": "running",  # queued, running, completed, failed, stopped
  "progress": {
    "current_step": 5,
    "total_steps": 12,
    "percent_complete": 42
  },
  "journeys_passed": 2,
  "journeys_failed": 0,
  "duration_seconds": 45.2
}

# Stop a running test
POST /api/tests/{test_id}/stop

# Get full results
GET /api/tests/{test_id}/full

# Get failure details
GET /api/tests/{test_id}/failures

# Export results as JSON
GET /api/tests/{test_id}/export
```

#### Journeys & Steps

```http
# List journeys
GET /api/journeys?project_id={uuid}

# Get journey details
GET /api/journeys/{journey_id}

# Update journey
PUT /api/journeys/{journey_id}

# Delete journey
DELETE /api/journeys/{journey_id}

# List journey steps
GET /api/journeys/{journey_id}/steps

# Add step to journey
POST /api/journeys/{journey_id}/steps
```

#### Conditional Testing (Epic 5)

```http
# List scenarios
GET /api/scenarios?project_id={uuid}

# Create scenario
POST /api/scenarios

# Generate scenarios from journey
POST /api/scenarios/generate
{
  "journey_id": "uuid",
  "base_name": "Checkout Flow"
}

# Get execution plan
GET /api/scenarios/{scenario_id}/plan

# List branches
GET /api/branches?journey_id={uuid}

# Create branch
POST /api/branches

# Evaluate branches at runtime
POST /api/branches/journeys/{journey_id}/evaluate
{
  "context": {"amount": 60000, "user_type": "premium"}
}
```

#### Test Data (Epic 5)

```http
# Create test data set
POST /api/test-data
{
  "project_id": "uuid",
  "name": "User Credentials",
  "data": {
    "username": "test@example.com",
    "password": "secret123"
  }
}

# Interpolate variables
POST /api/test-data/interpolate
{
  "template": "Hello {{username}}, your balance is {{balance}}",
  "data_set_id": "uuid"
}
```

### SSE Streaming

Real-time log streaming:

```javascript
const eventSource = new EventSource('http://localhost:8889/api/tests/{test_id}/logs/stream');

eventSource.onmessage = (event) => {
  const log = JSON.parse(event.data);
  console.log(`[${log.level}] ${log.message}`);
};
```

---

## Spec File Formats

### 1. YAML Format

```yaml
# uat_spec.yaml
project: My Application
version: 1.0.0

journeys:
  - name: User Login
    description: Test the user authentication flow
    steps:
      - action: goto
        target: /login
        description: Navigate to login page
      - action: fill
        target: #email
        value: test@example.com
        description: Enter email
      - action: fill
        target: #password
        value: secret123
        description: Enter password
      - action: click
        target: button[type="submit"]
        description: Submit form
      - action: expect
        target: h1
        value: Welcome
        description: Verify welcome message
```

### 2. Markdown Format (callAspect-style)

```markdown
# My Application UAT Tests

## Part: User Login
Tests the complete login flow including form validation and redirects

- goto /login
- fill #email with test@example.com
- fill #password with secret123
- click button[type="submit"]
- expect h1:Welcome back

## Part: User Registration
Tests new user registration with email verification

- goto /register
- fill #username with newuser
- fill #email with new@example.com
- fill #password with SecurePass123
- fill #confirm-password with SecurePass123
- click button[type="submit"]
- expect .success:Registration successful
```

### 3. AutoCoder app_spec.txt Format (Epic 8)

```text
@journey Login Flow
Test user authentication with valid credentials

goto /login
fill #email with test@example.com
fill #password with secret123
click button[type="submit"]
expect h1:Welcome

@journey Dashboard Navigation
Navigate to dashboard and verify sections

goto /dashboard
wait for #main-content
expect nav:Dashboard
expect #user-menu
```

### 4. XML Format

```xml
<?xml version="1.0" encoding="UTF-8"?>
<app_spec>
  <project_name>My Application</project_name>
  <version>1.0.0</version>

  <journeys>
    <journey name="User Login">
      <description>Test login flow</description>
      <steps>
        <step action="goto" target="/login" description="Navigate to login"/>
        <step action="fill" target="#email" value="test@example.com"/>
        <step action="fill" target="#password" value="secret123"/>
        <step action="click" target="button[type='submit']"/>
        <step action="expect" target="h1" value="Welcome"/>
      </steps>
    </journey>
  </journeys>
</app_spec>
```

---

## Conditional Testing (Epic 5)

Conditional journeys allow tests to branch based on runtime data.

### Defining Conditional Branches (YAML)

```yaml
journeys:
  - name: Checkout
    description: E-commerce checkout with conditional flows
    steps:
      - action: goto
        target: /cart
      - action: click
        target: #checkout-btn

    branches:
      - name: high_amount
        description: Orders over $50,000 require approval
        condition: amount > 50000
        priority: 10
        skip_steps: [5, 6]
        override_data:
          requires_approval: true

      - name: guest_user
        description: Guest checkout flow
        condition: user_type == 'guest'
        target_steps:
          - action: goto
            target: /guest-info
```

### Defining Conditional Branches (Markdown)

```markdown
## Part: Checkout

### Branch: high_amount
Condition: amount > 50000
Priority: 10
Skip: 5, 6, 7

- goto /checkout/approval
- fill #approver-email with manager@company.com

### Branch: guest_user
Condition: user_type == 'guest'

- goto /guest-info
- fill #guest-email with test@example.com
```

### Generating Scenarios

Scenarios are automatically generated from branch combinations:

```bash
# Via API
curl -X POST http://localhost:8889/api/scenarios/generate \
  -H "Content-Type: application/json" \
  -d '{
    "journey_id": "uuid",
    "base_name": "Checkout",
    "delete_existing": false
  }'
```

### Runtime Evaluation

Evaluate branches during test execution:

```bash
curl -X POST http://localhost:8889/api/branches/journeys/{journey_id}/evaluate \
  -H "Content-Type: application/json" \
  -d '{
    "context": {
      "amount": 60000,
      "user_type": "premium"
    }
  }'
```

---

## CI/CD Integration

### GitHub Actions Example

```yaml
name: UAT Tests

on:
  pull_request:
    branches: [main]

jobs:
  uat-tests:
    runs-on: ubuntu-latest
    steps:
      - name: Start UAT Gateway Tests
        id: trigger
        run: |
          RESPONSE=$(curl -s -X POST ${{ secrets.UAT_GATEWAY_URL }}/api/tests/run \
            -H "Content-Type: application/json" \
            -d '{
              "project_id": "${{ secrets.UAT_GATEWAY_PROJECT_ID }}",
              "spec_id": "${{ secrets.UAT_GATEWAY_SPEC_ID }}",
              "callback_url": "${{ secrets.CALLBACK_URL }}"
            }')
          TEST_ID=$(echo $RESPONSE | jq -r '.test_id')
          echo "test_id=$TEST_ID" >> $GITHUB_OUTPUT

      - name: Wait for completion
        run: |
          while true; do
            STATUS=$(curl -s ${{ secrets.UAT_GATEWAY_URL }}/api/tests/${{ steps.trigger.outputs.test_id }} | jq -r '.status')
            if [ "$STATUS" = "completed" ] || [ "$STATUS" = "failed" ]; then
              break
            fi
            sleep 10
          done

      - name: Check results
        run: |
          RESULT=$(curl -s ${{ secrets.UAT_GATEWAY_URL }}/api/tests/${{ steps.trigger.outputs.test_id }})
          FAILED=$(echo $RESULT | jq -r '.journeys_failed')
          if [ "$FAILED" -gt 0 ]; then
            echo "Tests failed!"
            exit 1
          fi
```

### GitLab CI Example

```yaml
uat_tests:
  stage: test
  script:
    - |
      # Trigger test
      RESPONSE=$(curl -s -X POST $UAT_GATEWAY_URL/api/tests/run \
        -H "Content-Type: application/json" \
        -d "{\"project_id\": \"$UAT_GATEWAY_PROJECT_ID\"}")
      TEST_ID=$(echo $RESPONSE | jq -r '.test_id')

      # Poll for completion
      while true; do
        STATUS=$(curl -s $UAT_GATEWAY_URL/api/tests/$TEST_ID | jq -r '.status')
        [ "$STATUS" = "completed" ] || [ "$STATUS" = "failed" ] && break
        sleep 10
      done

      # Check results
      curl -s $UAT_GATEWAY_URL/api/tests/$TEST_ID | jq '.journeys_failed == 0'
```

---

## Deployment

### Docker Compose (Production)

```yaml
version: '3.8'

services:
  uat-gateway:
    image: uat-gateway:v1.0.0
    ports:
      - "8889:8889"
    environment:
      - DATABASE_URL=postgresql://uat:password@postgres:5432/uat_gateway
      - REDIS_URL=redis://redis:6379
      - RESULT_RETENTION_DAYS=30
    volumes:
      - screenshots:/app/screenshots
    depends_on:
      - postgres
      - redis
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8889/health/live"]
      interval: 30s
      timeout: 10s
      retries: 3

  postgres:
    image: postgres:15-alpine
    environment:
      - POSTGRES_DB=uat_gateway
      - POSTGRES_USER=uat
      - POSTGRES_PASSWORD=password
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    restart: unless-stopped

volumes:
  screenshots:
  postgres_data:
```

### Kubernetes Deployment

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
        image: uat-gateway:v1.0.0
        ports:
        - containerPort: 8889
        env:
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef:
              name: uat-secrets
              key: database-url
        - name: RESULT_RETENTION_DAYS
          value: "30"
        resources:
          requests:
            memory: "512Mi"
            cpu: "500m"
          limits:
            memory: "2Gi"
            cpu: "2000m"
        livenessProbe:
          httpGet:
            path: /health/live
            port: 8889
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health/ready
            port: 8889
          initialDelaySeconds: 10
          periodSeconds: 5
---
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
  type: LoadBalancer
```

---

## Monitoring

### Health Endpoints

```bash
# Overall health
curl http://localhost:8889/health

# Readiness probe (Kubernetes)
curl http://localhost:8889/health/ready

# Liveness probe (Kubernetes)
curl http://localhost:8889/health/live

# Database health
curl http://localhost:8889/health/db
```

### Prometheus Metrics

```bash
curl http://localhost:8889/metrics
```

**Available Metrics:**

- `uat_tests_executed_total` - Total tests executed
- `uat_tests_failed_total` - Total failed tests
- `uat_test_duration_seconds` - Test duration histogram
- `uat_api_requests_total` - API request counter
- `uat_api_request_duration_seconds` - API latency histogram
- `uat_database_connections` - DB connection pool gauge
- `uat_system_uptime_seconds` - System uptime

### Grafana Dashboard

Import the provided dashboard JSON:

```bash
# Import to Grafana
curl -X POST http://grafana:3000/api/dashboards/import \
  -H "Content-Type: application/json" \
  -d @grafana-dashboard.json
```

---

## Troubleshooting

### Test Execution Issues

**Tests timeout**

```bash
# Increase timeout in .env
TEST_TIMEOUT=1200  # 20 minutes
```

**Screenshot capture fails**

```bash
# Ensure screenshot directory exists
mkdir -p screenshots
chmod 755 screenshots
```

**Database connection errors**

```bash
# Check PostgreSQL is running
sudo systemctl status postgresql

# Test connection
psql -h localhost -U uat -d uat_gateway
```

### Web UI Issues

**API connection failed**

1. Open browser DevTools (F12)
2. Check Console for errors
3. Verify API URL in Settings page
4. Check `/health` endpoint is accessible

**Auto-refresh not working**

1. Check browser console for errors
2. Verify auto-refresh is enabled in Settings
3. Check refresh interval setting

### Performance Issues

**Slow test execution**

1. Enable parallel execution: `MAX_CONCURRENT_TESTS=5`
2. Use headless mode: `PLAYWRIGHT_HEADLESS=true`
3. Reduce screenshot frequency
4. Profile test steps for bottlenecks

**High memory usage**

```bash
# Limit concurrent tests
MAX_CONCURRENT_TESTS=2

# Clear old data
RESULT_RETENTION_DAYS=7
```

---

## Advanced Usage

### Test Hooks

Execute custom code at specific points:

```python
# In your journey configuration
hooks:
  before_all: |
    console.log('Starting test suite')
    await page.goto('/login')

  after_each: |
    await page.screenshot({path: `step-${stepNumber}.png`})

  after_all: |
    console.log('Test suite completed')
```

### Variable Interpolation

Use test data sets in your tests:

```bash
# Create data set
curl -X POST http://localhost:8889/api/test-data \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": "uuid",
    "name": "User Data",
    "data": {
      "username": "test@example.com",
      "password": "SecurePass123"
    }
  }'

# Interpolate in template
curl -X POST http://localhost:8889/api/test-data/interpolate \
  -H "Content-Type: application/json" \
  -d '{
    "template": "Login as {{username}}",
    "data_set_id": "uuid"
  }'
```

### AutoCoder Integration (Epic 8)

Enable DevLayer MCP for human-in-the-loop testing:

```bash
# .env configuration
ENABLE_DEVLAYER_MCP=true
DEVLAYER_MCP_ENDPOINT=http://devlayer:3000/mcp
DEVLAYER_API_KEY=your-api-key
```

### Kanban Integration

Create cards on test failure:

```bash
# Linear integration
KANBAN_BACKEND=linear
LINEAR_API_KEY=lin_api_xxxxx
LINEAR_TEAM_KEY=UAT

# GitHub Projects
KANBAN_BACKEND=github
GITHUB_TOKEN=ghp_xxxxx
GITHUB_OWNER=your-org
GITHUB_REPO=your-repo
```

---

## Best Practices

1. **Spec Organization**
   - Keep specs focused on user journeys
   - Use descriptive step descriptions
   - Group related scenarios

2. **Test Data Management**
   - Use versioned data sets
   - Document test data requirements
   - Regularly clean up old data

3. **CI/CD Integration**
   - Use callback URLs for async results
   - Set appropriate timeouts
   - Implement retry logic for transient failures

4. **Monitoring**
   - Track test duration trends
   - Monitor flaky test rate
   - Set up alerts for high failure rates

5. **Security**
   - Never commit API keys
   - Use HTTPS in production
   - Rotate credentials regularly
   - Keep dependencies updated

---

## Getting Help

- **Documentation**: [docs.uat-gateway.io](https://docs.uat-gateway.io)
- **Issues**: [GitHub Issues](https://github.com/your-org/standalone-uat-gateway/issues)
- **Discussions**: [GitHub Discussions](https://github.com/your-org/standalone-uat-gateway/discussions)
- **Email**: support@uat-gateway.io

---

**Version**: 1.0.0
**Last Updated**: 2026-02-05
