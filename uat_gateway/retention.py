"""
Result Retention Policy Cleanup (Epic 6 - Story 6.2)

Scheduled job to automatically delete old test results and artifacts.
"""

import os
import logging
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, delete

from .models import TestRun, StepResult
from .config import settings

logger = logging.getLogger(__name__)


class RetentionPolicy:
    """Manages retention policy for test results and artifacts."""

    def __init__(self, db: Session, screenshot_dir: str):
        """Initialize the retention policy manager.

        Args:
            db: Database session
            screenshot_dir: Directory containing screenshots
        """
        self.db = db
        self.screenshot_dir = screenshot_dir
        self.retention_days = getattr(settings, 'result_retention_days', 30)

    def cleanup_old_results(self, dry_run: bool = False) -> dict:
        """Delete test results older than retention period.

        Args:
            dry_run: If True, only report what would be deleted

        Returns:
            Dict with deletion statistics
        """
        if self.retention_days <= 0:
            logger.info("Retention policy disabled (RESULT_RETENTION_DAYS=0)")
            return {"deleted": 0, "dry_run": dry_run, "message": "Retention disabled"}

        cutoff_date = datetime.utcnow() - timedelta(days=self.retention_days)

        # Find old test runs
        old_runs = (
            self.db.query(TestRun)
            .filter(TestRun.created_at < cutoff_date)
            .all()
        )

        deleted_count = 0
        deleted_screenshots = 0
        deleted_size_bytes = 0

        for run in old_runs:
            # Delete screenshots
            for step_result in run.step_results:
                if step_result.screenshot_path:
                    screenshot_path = os.path.join(self.screenshot_dir, step_result.screenshot_path)
                    if os.path.exists(screenshot_path):
                        if not dry_run:
                            try:
                                size = os.path.getsize(screenshot_path)
                                os.remove(screenshot_path)
                                deleted_size_bytes += size
                                deleted_screenshots += 1
                            except OSError as e:
                                logger.warning(f"Failed to delete screenshot {screenshot_path}: {e}")
                        else:
                            deleted_screenshots += 1

            deleted_count += 1

        if not dry_run:
            # Delete from database
            (
                self.db.query(TestRun)
                .filter(TestRun.created_at < cutoff_date)
                .delete()
            )
            self.db.commit()
        else:
            # Rollback the query
            self.db.rollback()

        logger.info(
            f"Retention cleanup: {'[DRY RUN] ' if dry_run else ''}"
            f"deleted {deleted_count} test runs, "
            f"{deleted_screenshots} screenshots, "
            f"{deleted_size_bytes / 1024 / 1024:.2f} MB"
        )

        return {
            "deleted": deleted_count,
            "screenshots": deleted_screenshots,
            "size_bytes": deleted_size_bytes,
            "dry_run": dry_run,
            "cutoff_date": cutoff_date.isoformat(),
            "retention_days": self.retention_days
        }

    def cleanup_orphaned_screenshots(self, dry_run: bool = False) -> dict:
        """Delete screenshots not associated with any step result.

        Args:
            dry_run: If True, only report what would be deleted

        Returns:
            Dict with deletion statistics
        """
        # Get all screenshot paths from database
        db_screenshots = set()
        for step_result in self.db.query(StepResult).all():
            if step_result.screenshot_path:
                db_screenshots.add(step_result.screenshot_path.lstrip('/'))

        # Find all screenshots in directory
        orphaned_count = 0
        deleted_size_bytes = 0

        if not os.path.exists(self.screenshot_dir):
            return {"deleted": 0, "dry_run": dry_run, "message": "Screenshot directory not found"}

        for filename in os.listdir(self.screenshot_dir):
            if filename not in db_screenshots:
                filepath = os.path.join(self.screenshot_dir, filename)
                if os.path.isfile(filepath):
                    if not dry_run:
                        try:
                            size = os.path.getsize(filepath)
                            os.remove(filepath)
                            deleted_size_bytes += size
                            orphaned_count += 1
                        except OSError as e:
                            logger.warning(f"Failed to delete orphaned screenshot {filepath}: {e}")
                    else:
                        orphaned_count += 1

        logger.info(
            f"Orphan cleanup: {'[DRY RUN] ' if dry_run else ''}"
            f"deleted {orphaned_count} orphaned screenshots"
        )

        return {
            "deleted": orphaned_count,
            "size_bytes": deleted_size_bytes,
            "dry_run": dry_run
        }

    def get_storage_stats(self) -> dict:
        """Get storage statistics for test results.

        Returns:
            Dict with storage statistics
        """
        total_runs = self.db.query(TestRun).count()

        # Calculate total screenshot size
        total_size = 0
        screenshot_count = 0
        if os.path.exists(self.screenshot_dir):
            for filename in os.listdir(self.screenshot_dir):
                filepath = os.path.join(self.screenshot_dir, filename)
                if os.path.isfile(filepath):
                    total_size += os.path.getsize(filepath)
                    screenshot_count += 1

        # Calculate database size (approximate)
        db_size = 0

        return {
            "test_runs": total_runs,
            "screenshots": screenshot_count,
            "screenshots_size_bytes": total_size,
            "screenshots_size_mb": round(total_size / 1024 / 1024, 2),
            "retention_days": self.retention_days
        }


def cleanup_retention(db: Session, screenshot_dir: str, dry_run: bool = False) -> dict:
    """Convenience function to run retention cleanup.

    Args:
        db: Database session
        screenshot_dir: Directory containing screenshots
        dry_run: If True, only report what would be deleted

    Returns:
        Dict with cleanup statistics
    """
    policy = RetentionPolicy(db, screenshot_dir)
    result = policy.cleanup_old_results(dry_run=dry_run)
    orphan_result = policy.cleanup_orphaned_screenshots(dry_run=dry_run)

    return {
        "old_results": result,
        "orphaned_screenshots": orphan_result
    }


async def run_retention_scheduler(db_factory, screenshot_dir: str):
    """Background task to run retention cleanup periodically.

    This should be run as a scheduled task (e.g., via Celery, APScheduler, or cron).

    Args:
        db_factory: Function that returns a database session
        screenshot_dir: Directory containing screenshots
    """
    db = db_factory()
    try:
        result = cleanup_retention(db, screenshot_dir, dry_run=False)
        logger.info(f"Retention cleanup completed: {result}")
    except Exception as e:
        logger.error(f"Retention cleanup failed: {e}")
    finally:
        db.close()


def verify_data_integrity(db: Session) -> dict:
    """Verify data integrity after crash/restart (Epic 6 - Story 6.7).

    Checks:
    - All test runs have valid journeys
    - All step results have valid test runs
    - No orphaned foreign keys

    Args:
        db: Database session

    Returns:
        Dict with integrity check results
    """
    issues = []

    # Check for test runs without journeys
    orphan_runs = (
        db.query(TestRun)
        .filter(TestRun.journey_id == None)
        .count()
    )
    if orphan_runs > 0:
        issues.append(f"Found {orphan_runs} test runs without journeys")

    # Check for step results without test runs
    from sqlalchemy import func
    orphan_steps = (
        db.query(StepResult)
        .outerjoin(TestRun, StepResult.test_run_id == TestRun.id)
        .filter(TestRun.id == None)
        .count()
    )
    if orphan_steps > 0:
        issues.append(f"Found {orphan_steps} step results without test runs")

    logger.info(f"Data integrity check: {'PASSED' if not issues else 'FAILED'} - {len(issues)} issues found")

    return {
        "status": "passed" if not issues else "failed",
        "issues": issues
    }
