"""
Prometheus Metrics Endpoint (Epic 6 - Story 6.5)

Exposes application metrics in Prometheus format for monitoring.
"""

from fastapi import APIRouter
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from typing import Callable
import time

router = APIRouter()

# Test execution metrics
tests_executed = Counter(
    'uat_tests_executed_total',
    'Total number of tests executed',
    ['project', 'journey', 'status']  # status: completed, failed, stopped
)

tests_failed = Counter(
    'uat_tests_failed_total',
    'Total number of failed tests',
    ['project', 'journey', 'failure_type']
)

test_duration = Histogram(
    'uat_test_duration_seconds',
    'Test execution duration in seconds',
    ['project', 'journey'],
    buckets=[1, 5, 10, 30, 60, 120, 300, 600, 1800]  # 1s to 30min
)

# API request metrics
api_requests = Counter(
    'uat_api_requests_total',
    'Total number of API requests',
    ['method', 'endpoint', 'status']
)

api_duration = Histogram(
    'uat_api_request_duration_seconds',
    'API request duration in seconds',
    ['method', 'endpoint'],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10]
)

# Database metrics
db_connections = Gauge(
    'uat_database_connections',
    'Number of database connections',
    ['state']  # state: checked_out, overflow, checked_in
)

db_query_duration = Histogram(
    'uat_database_query_duration_seconds',
    'Database query duration in seconds',
    ['operation'],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5]
)

# Browser/Playwright metrics
browser_launches = Counter(
    'uat_browser_launches_total',
    'Total number of browser launches',
    ['browser_type']  # chromium, firefox, webkit
)

browser_active = Gauge(
    'uat_browser_active_sessions',
    'Number of active browser sessions'
)

# System health metrics
system_uptime = Gauge(
    'uat_system_uptime_seconds',
    'Application uptime in seconds'
)

health_status = Gauge(
    'uat_health_status',
    'Current health status (1=healthy, 0.5=degraded, 0=unhealthy)',
    ['component']  # database, redis, overall
)


def record_test_execution(project: str, journey: str, execution_status: str, duration: float):
    """Record a test execution."""
    tests_executed.labels(project=project, journey=journey, status=execution_status).inc()
    test_duration.labels(project=project, journey=journey).observe(duration)


def record_test_failure(project: str, journey: str, failure_type: str):
    """Record a test failure."""
    tests_failed.labels(project=project, journey=journey, failure_type=failure_type).inc()


def record_api_request(method: str, endpoint: str, status_code: int, duration: float):
    """Record an API request."""
    api_requests.labels(method=method, endpoint=endpoint, status=str(status_code)).inc()
    api_duration.labels(method=method, endpoint=endpoint).observe(duration)


def record_db_query(operation: str, duration: float):
    """Record a database query."""
    db_query_duration.labels(operation=operation).observe(duration)


def record_browser_launch(browser_type: str):
    """Record a browser launch."""
    browser_launches.labels(browser_type=browser_type).inc()


def update_browser_sessions(count: int):
    """Update active browser sessions count."""
    browser_active.set(count)


def update_uptime(seconds: float):
    """Update system uptime."""
    system_uptime.set(seconds)


def update_health_status(component: str, status: float):
    """Update health status for a component.

    Args:
        component: 'database', 'redis', 'overall'
        status: 1.0 for healthy, 0.5 for degraded, 0.0 for unhealthy
    """
    health_status.labels(component=component).set(status)


@router.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint.

    Returns metrics in Prometheus text format.
    """
    return generate_latest()


@router.get("/metrics", include_in_schema=False)
async def metrics_content():
    """Return metrics with proper content type."""
    from fastapi import Response
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Metrics decorator for API endpoints
def track_api_request(endpoint: str):
    """Decorator to track API request metrics."""
    def decorator(func: Callable):
        async def wrapper(*args, **kwargs):
            start = time.time()
            try:
                result = await func(*args, **kwargs)
                duration = time.time() - start
                # Extract request from kwargs (FastAPI dependency)
                record_api_request("unknown", endpoint, 200, duration)
                return result
            except Exception as e:
                duration = time.time() - start
                record_api_request("unknown", endpoint, 500, duration)
                raise
        return wrapper
    return decorator
