# UAT Gateway

**Visual browser testing platform - The missing layer between API tests and human QA.**

---

## Quick Start

### Installation

```bash
# Install from PyPI (when published)
pip install uat-gateway

# Or install from local source
pip install -e /path/to/standalone-uat-gateway
```

### Verify Installation

```bash
# Check version
uat-gateway --version
# Output: UAT Gateway version 1.0.0

# Check help
uat-gateway --help
```

### Run the Server

```bash
# Development server
uat-gateway serve

# Server starts on http://localhost:8000
# API docs available at http://localhost:8000/docs
```

### Check Health

```bash
# Check system health
uat-gateway health
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite:///./uat_gateway.db` | Database connection string |
| `REDIS_URL` | (none) | Redis connection string (optional) |
| `API_PORT` | `8889` | API server port |
| `LOG_LEVEL` | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |
| `PLAYWRIGHT_HEADLESS` | `true` | Run browsers in headless mode |
| `SCREENSHOT_DIR` | `./screenshots` | Screenshot storage directory |
| `RESULT_RETENTION_DAYS` | `30` | Days to keep test results |
| `ENVIRONMENT` | `development` | Environment (development, staging, production) |

---

## Development Setup

### Prerequisites

- Python 3.11 or higher
- PostgreSQL (for production) or SQLite (for development)
- Node.js 18+ (for frontend development)

### Local Development

```bash
# Clone repository
git clone https://github.com/yourorg/standalone-uat-gateway.git
cd standalone-uat-gateway

# Install in editable mode
pip install -e .

# Install development dependencies
pip install -e ".[dev]"

# Install Playwright browsers
playwright install

# Run development server
uat-gateway serve
```

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=uat_gateway --cov-report=html

# Run specific test file
pytest tests/test_config.py
```

---

## Docker Deployment

### Quick Start

```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

### Services

The `docker-compose.yml` includes:

- **app**: UAT Gateway application (port 8000)
- **postgres**: PostgreSQL database (port 5432)
- **redis**: Redis cache (port 6379)

### Environment Configuration

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
# Edit .env with your settings
```

---

## API Documentation

Once running, access the interactive API documentation at:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

---

## Health Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /health` | Main health check (overall status, database, redis) |
| `GET /health/ready` | Readiness probe (can app handle requests?) |
| `GET /health/live` | Liveness probe (is the process running?) |
| `GET /health/db` | Database health check |

---

## Project Status

**Version:** 1.0.0
**Status:** Development - Sprint 0 in progress
**License:** MIT

---

## Roadmap

### v1.0 - MVP (Current Sprint)
- ✅ Epic 0: Technical Spikes (Complete)
- 🔄 Epic 1: Quick Start & Project Setup (In Progress)
- ⏳ Epic 2: Visual Browser Testing
- ⏳ Epic 3: Results Dashboard
- ⏳ Epic 4: CI/CD Integration
- ⏳ Epic 6: Operations & Monitoring
- ⏳ Epic 7: Neobrutalist Web UI
- ⏳ Epic 8: AutoCoder Integration

### v1.1 - Advanced Features
- ⏳ Epic 5: Conditional Journey Testing
- ⏳ Epic 9: Multi-Agent Orchestrator (CrewAI + OpenHands)

---

## Contributing

Contributions are welcome! Please see our development guidelines.

## License

MIT License - see LICENSE file for details.

---

## Support

- **Documentation**: https://docs.uat-gateway.dev
- **Issues**: https://github.com/yourorg/standalone-uat-gateway/issues
- **Discussions**: https://github.com/yourorg/standalone-uat-gateway/discussions
