"""
UAT Gateway Main Application

FastAPI application with health endpoints and basic routing.
"""

import time
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from .config import settings
from .api import health, projects, specs, tests, journeys, scenarios, branches, test_data, metrics
from .database import init_db

# Track startup time (Epic 6 - Story 6.6)
_startup_start = time.time()

# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    description="Visual browser testing platform - The missing layer between API tests and human QA",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health.router, tags=["Health"])
app.include_router(projects.router, tags=["Projects"])
app.include_router(specs.router, tags=["Specs"])
app.include_router(tests.router, tags=["Tests"])
app.include_router(journeys.router, tags=["Journeys"])
app.include_router(scenarios.router, tags=["Scenarios"])
app.include_router(branches.router, tags=["Branches"])
app.include_router(test_data.router, tags=["Test Data"])
app.include_router(metrics.router, tags=["Metrics"])

# Mount static files for web UI (Epic 7)
web_static_path = Path(__file__).parent / "web" / "static"
if web_static_path.exists():
    app.mount("/static", StaticFiles(directory=str(web_static_path)), name="static")


@app.on_event("startup")
async def startup_event():
    """Initialize database on startup (Epic 6 - Story 6.6, 6.7)."""
    import logging

    logger = logging.getLogger(__name__)
    startup_start = time.time()

    logger.info("Starting UAT Gateway...")

    # Initialize database
    init_db()
    logger.info("Database initialized")

    # Calculate startup duration
    startup_duration = time.time() - startup_start

    # Warn if startup took too long (> 30 seconds)
    if startup_duration > 30:
        logger.warning(f"Slow startup detected: {startup_duration:.2f} seconds")
    else:
        logger.info(f"Startup completed in {startup_duration:.2f} seconds")

    # Record startup time for health endpoint
    from .api.health import set_startup_time
    set_startup_time(startup_start)

    # Update metrics
    from .api.metrics import update_uptime
    update_uptime(startup_duration)

    # TODO: Initialize Redis connection if configured
    # TODO: Initialize Playwright browsers


@app.get("/")
async def root():
    """Root endpoint - API overview."""
    return {
        "name": settings.app_name,
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "health": "/health",
        "projects": "/api/projects",
        "web_ui": "/ui",
    }


@app.get("/ui")
async def web_ui():
    """Serve the web UI (Epic 7 - Neobrutalist Web UI)."""
    web_index_path = Path(__file__).parent / "web" / "index.html"
    if web_index_path.exists():
        return FileResponse(str(web_index_path))
    return {"message": "Web UI not found. Please build the frontend."}


@app.get("/version")
async def version():
    """Version endpoint."""
    from . import __version__
    return {
        "version": __version__,
        "name": settings.app_name,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
