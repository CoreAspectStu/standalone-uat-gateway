"""
UAT Gateway Health Check Endpoints (Epic 6)

Provides health status for monitoring and orchestration systems.
Implements graceful degradation and proper status codes.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import datetime
import time
import logging

from ..database import get_db
from ..config import settings
from .. import __version__

logger = logging.getLogger(__name__)
router = APIRouter()

# Startup time tracking
_startup_time: Optional[float] = None
_startup_duration: Optional[float] = None


def set_startup_time(start_time: float):
    """Record the application startup time."""
    global _startup_time, _startup_duration
    _startup_time = start_time
    _startup_duration = time.time() - start_time


def get_startup_duration() -> Optional[float]:
    """Get the application startup duration in seconds."""
    return _startup_duration


class HealthResponse(BaseModel):
    """Health check response schema."""
    status: str  # healthy, degraded, unhealthy
    version: str
    database: Dict[str, Any]
    redis: Optional[Dict[str, Any]] = None
    uptime_seconds: Optional[float] = None
    startup_duration_seconds: Optional[float] = None


class DegradedResponse(BaseModel):
    """Response when system is degraded but functional."""
    status: str  # degraded
    version: str
    issues: list[str]
    database: Dict[str, Any]


def _check_db(db: Session) -> Dict[str, Any]:
    """Test database connection and return detailed status."""
    start = time.time()
    try:
        db.execute(text("SELECT 1"))
        duration = time.time() - start
        return {
            "status": "connected",
            "latency_ms": round(duration * 1000, 2),
            "message": "Database connection healthy"
        }
    except Exception as e:
        logger.warning(f"Database health check failed: {e}")
        return {
            "status": "disconnected",
            "latency_ms": None,
            "message": f"Database connection failed: {str(e)[:100]}"
        }


def _check_redis() -> Optional[Dict[str, Any]]:
    """Check Redis connection if configured."""
    if not settings.redis_url:
        return None

    try:
        import redis
        start = time.time()
        client = redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2)
        client.ping()
        duration = time.time() - start
        return {
            "status": "connected",
            "latency_ms": round(duration * 1000, 2),
            "message": "Redis connection healthy"
        }
    except Exception as e:
        logger.warning(f"Redis health check failed (cache degraded): {e}")
        return {
            "status": "disconnected",
            "latency_ms": None,
            "message": f"Redis cache unavailable: {str(e)[:100]}"
        }


def _get_uptime() -> Optional[float]:
    """Get application uptime in seconds."""
    if _startup_time:
        return time.time() - _startup_time
    return None


@router.get("/health")
async def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """
    Main health endpoint.

    Returns overall system health status including database and Redis.
    Returns 200 for healthy, 503 for unhealthy, 200 for degraded (with warning).
    """
    db_health = _check_db(db)
    redis_health = _check_redis()

    # Determine overall status
    is_db_connected = db_health["status"] == "connected"
    is_redis_connected = redis_health is None or redis_health["status"] == "connected"

    if not is_db_connected:
        # Database is critical - return 503
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "unhealthy",
                "version": __version__,
                "database": db_health,
                "redis": redis_health,
                "uptime_seconds": _get_uptime(),
            }
        )

    if not is_redis_connected:
        # Redis failure is non-critical - degraded status
        logger.warning("System running in degraded mode (Redis unavailable)")
        return HealthResponse(
            status="degraded",
            version=__version__,
            database=db_health,
            redis=redis_health,
            uptime_seconds=_get_uptime(),
            startup_duration_seconds=_startup_duration,
        )

    return HealthResponse(
        status="healthy",
        version=__version__,
        database=db_health,
        redis=redis_health,
        uptime_seconds=_get_uptime(),
        startup_duration_seconds=_startup_duration,
    )


@router.get("/health/ready")
async def readiness(db: Session = Depends(get_db)):
    """
    Readiness probe - can the application handle requests?

    Returns 200 if ready, 503 if not ready.
    Checks database connectivity and critical dependencies.
    """
    db_health = _check_db(db)

    if db_health["status"] != "connected":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "not_ready",
                "reason": "Database not connected",
                "database": db_health
            }
        )

    return {
        "status": "ready",
        "database": db_health,
        "startup_duration_seconds": _startup_duration
    }


@router.get("/health/live")
async def liveness():
    """
    Liveness probe - is the process running?

    Returns 200 if the process is alive.
    This is a lightweight check that should always return 200 if the process is up.
    """
    return {"status": "alive", "timestamp": datetime.utcnow().isoformat()}


@router.get("/health/db")
async def database_health(db: Session = Depends(get_db)):
    """
    Database health check endpoint.

    Returns detailed database connection status.
    Returns 200 if connected, 503 if not connected.
    """
    db_health = _check_db(db)

    if db_health["status"] != "connected":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=db_health
        )

    return {
        "status": "connected",
        "latency_ms": db_health["latency_ms"],
        "message": "Database connection healthy"
    }


@router.get("/version")
async def version():
    """
    Version endpoint.

    Returns the current application version.
    """
    return {
        "version": __version__,
        "name": "UAT Gateway",
    }
