# UAT Gateway - Quick Start Guide

**Get up and running in 5 minutes**

---

## 30-Second Setup

```bash
# Clone and start
git clone https://github.com/your-org/standalone-uat-gateway.git
cd standalone-uat-gateway
docker-compose up -d

# Open the UI
open http://localhost:8889/ui
```

That's it! The UAT Gateway is now running.

---

## Your First Test (2 minutes)

### Step 1: Create a Spec File

Create `my-spec.yaml`:

```yaml
journeys:
  - name: My First Test
    description: Verify the homepage loads
    steps:
      - action: goto
        target: https://example.com
        description: Navigate to homepage
      - action: expect
        target: h1
        description: Verify page title exists
```

### Step 2: Create Project via API

```bash
curl -X POST http://localhost:8889/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "name": "My First Project",
    "description": "Learning UAT Gateway"
  }'
```

Save the returned `project_id`.

### Step 3: Upload Your Spec

```bash
# Replace {project_id} with your actual ID
curl -X POST http://localhost:8889/api/projects/{project_id}/specs \
  -F "file=@my-spec.yaml"
```

### Step 4: Run Your Test

```bash
# Get your spec_id from the upload response
curl -X POST http://localhost:8889/api/tests/run \
  -H "Content-Type: application/json" \
  -d '{
    "spec_id": "your-spec-id"
  }'
```

Watch the test run in the Web UI at `http://localhost:8889/ui`!

---

## Web UI Walkthrough

### 1. Projects Page (`/ui#projects`)

- View all your projects
- See test statistics at a glance
- Search and filter projects

### 2. Test Runs Page (`/ui#tests`)

- See all test runs with status
- Watch running tests in real-time
- Stop tests that are hanging
- Export results as JSON

### 3. Results Page (`/ui#results`)

- View pass/fail statistics
- See trends over time
- Analyze test duration

---

## Common Commands

### Run All Tests for a Project

```bash
# Via API
curl -X POST http://localhost:8889/api/tests/run \
  -H "Content-Type: application/json" \
  -d '{"project_id": "your-project-id"}'
```

### Check Test Status

```bash
curl http://localhost:8889/api/tests/{test_id}
```

### Export Test Results

```bash
curl http://localhost:8889/api/tests/{test_id}/export -o results.json
```

### List All Projects

```bash
curl http://localhost:8889/api/projects
```

---

## Spec Format Examples

### Simple Journey (YAML)

```yaml
journeys:
  - name: Login Test
    steps:
      - goto /login
      - fill #email with test@example.com
      - fill #password with secret123
      - click button[type="submit"]
      - expect h1:Welcome
```

### Multiple Scenarios (Markdown)

```markdown
## Part: Login

- goto /login
- fill #email with test@example.com
- fill #password with secret123
- click button[type="submit"]
- expect h1:Welcome

## Part: Logout

- goto /logout
- expect h1:Goodbye
```

### AutoCoder Format

```text
@journey Homepage Test

goto https://example.com
expect h1:Example Domain
```

---

## Environment Variables Quick Reference

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite:///./uat_gateway.db` | Database connection |
| `API_PORT` | `8889` | API server port |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `RESULT_RETENTION_DAYS` | `30` | Days to keep results |

---

## Troubleshooting Quick Fixes

### "Cannot connect to API"

```bash
# Check if server is running
curl http://localhost:8889/health

# If not running, start it
docker-compose up -d
```

### "Browser not found"

```bash
# Install Playwright browsers
pip install playwright
playwright install --with-deps chromium
```

### "Database locked"

```bash
# Restart the container
docker-compose restart
```

---

## Next Steps

1. Read the [Full Usage Guide](USAGE.md)
2. Explore [API Documentation](http://localhost:8889/docs)
3. Check out the [Project README](README.md)
4. Review [Epic Progress](docs/projects/standalone-uat-gateway/)

---

**Need Help?** Join our [Discussions](https://github.com/your-org/standalone-uat-gateway/discussions)
