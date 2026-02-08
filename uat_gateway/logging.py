"""
UAT Gateway Logging Module

Provides structured logging for test execution with real-time streaming capabilities.
"""

import logging
import json
from datetime import datetime
from typing import Optional, Dict, Any
from enum import Enum
from dataclasses import dataclass, asdict
import asyncio

from sqlalchemy.orm import Session

from .models import TestRun


class LogLevel(str, Enum):
    """Log levels for test execution."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


@dataclass
class TestLogEntry:
    """A single log entry from test execution."""
    timestamp: str
    level: str
    test_run_id: str
    journey_name: Optional[str] = None
    step_number: Optional[int] = None
    step_description: Optional[str] = None
    message: str = ""
    details: Optional[Dict[str, Any]] = None

    def to_json(self) -> str:
        """Convert log entry to JSON string."""
        return json.dumps(asdict(self), default=str)


class TestLogger:
    """
    Logger for test execution with real-time streaming support.

    Features:
    - Structured logging with JSON output
    - Journey and step context
    - Real-time streaming via callbacks
    - Log level filtering
    - Database persistence
    """

    def __init__(self, test_run_id: str, db: Session, min_level: LogLevel = LogLevel.INFO):
        """
        Initialize test logger.

        Args:
            test_run_id: UUID of the test run
            db: Database session
            min_level: Minimum log level to capture
        """
        self.test_run_id = test_run_id
        self.db = db
        self.min_level = min_level
        self.logs: list[TestLogEntry] = []
        self._subscribers: list[asyncio.Queue] = []

    def subscribe(self) -> asyncio.Queue:
        """
        Subscribe to real-time log updates.

        Returns an async queue that will receive new log entries.
        """
        queue = asyncio.Queue()
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue):
        """Unsubscribe from log updates."""
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    async def _publish(self, entry: TestLogEntry):
        """Publish log entry to all subscribers."""
        for queue in self._subscribers:
            try:
                await queue.put(entry)
            except Exception:
                # Remove dead queues
                self._subscribers.remove(queue)

    def log(
        self,
        level: LogLevel,
        message: str,
        journey_name: Optional[str] = None,
        step_number: Optional[int] = None,
        step_description: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """
        Log a message with context.

        Args:
            level: Log level
            message: Log message
            journey_name: Current journey name
            step_number: Current step number
            step_description: Current step description
            details: Additional details as dict
        """
        # Filter by minimum level
        level_order = {LogLevel.DEBUG: 0, LogLevel.INFO: 1, LogLevel.WARNING: 2, LogLevel.ERROR: 3, LogLevel.CRITICAL: 4}
        if level_order[level] < level_order[self.min_level]:
            return

        entry = TestLogEntry(
            timestamp=datetime.utcnow().isoformat(),
            level=level.value,
            test_run_id=self.test_run_id,
            journey_name=journey_name,
            step_number=step_number,
            step_description=step_description,
            message=message,
            details=details,
        )

        self.logs.append(entry)

        # Publish to subscribers (create task if in async context)
        if self._subscribers:
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(self._publish(entry))
            except RuntimeError:
                # No event loop running, skip async publish
                pass

    def debug(self, message: str, **kwargs):
        """Log debug message."""
        self.log(LogLevel.DEBUG, message, **kwargs)

    def info(self, message: str, **kwargs):
        """Log info message."""
        self.log(LogLevel.INFO, message, **kwargs)

    def warning(self, message: str, **kwargs):
        """Log warning message."""
        self.log(LogLevel.WARNING, message, **kwargs)

    def error(self, message: str, **kwargs):
        """Log error message."""
        self.log(LogLevel.ERROR, message, **kwargs)

    def critical(self, message: str, **kwargs):
        """Log critical message."""
        self.log(LogLevel.CRITICAL, message, **kwargs)

    def get_logs(
        self,
        level: Optional[LogLevel] = None,
        journey_name: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[TestLogEntry]:
        """
        Get filtered logs.

        Args:
            level: Filter by log level
            journey_name: Filter by journey name
            limit: Maximum number of logs to return

        Returns:
            List of matching log entries
        """
        filtered = self.logs

        if level:
            filtered = [log for log in filtered if log.level == level.value]

        if journey_name:
            filtered = [log for log in filtered if log.journey_name == journey_name]

        if limit:
            filtered = filtered[-limit:]

        return filtered

    def get_logs_json(
        self,
        level: Optional[LogLevel] = None,
        journey_name: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> str:
        """
        Get filtered logs as JSON string.

        Args:
            level: Filter by log level
            journey_name: Filter by journey name
            limit: Maximum number of logs to return

        Returns:
            JSON string of log entries
        """
        logs = self.get_logs(level, journey_name, limit)
        return json.dumps([asdict(log) for log in logs], default=str)

    def clear(self):
        """Clear all stored logs."""
        self.logs.clear()


# Global registry for test loggers (enables streaming to API)
_test_loggers: Dict[str, TestLogger] = {}


def get_test_logger(test_run_id: str, db: Session) -> TestLogger:
    """
    Get or create a test logger for a test run.

    Args:
        test_run_id: UUID of the test run
        db: Database session

    Returns:
        TestLogger instance
    """
    if test_run_id not in _test_loggers:
        _test_loggers[test_run_id] = TestLogger(test_run_id, db)
    return _test_loggers[test_run_id]


def remove_test_logger(test_run_id: str):
    """Remove a test logger from the registry."""
    if test_run_id in _test_loggers:
        del _test_loggers[test_run_id]
