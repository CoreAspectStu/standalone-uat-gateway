"""
UAT Gateway Test Executor

Executes Playwright test journeys with real-time progress tracking,
screenshot capture on failure, and comprehensive logging.
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List
from enum import Enum
import uuid
from pathlib import Path

from playwright.async_api import async_playwright, Browser, Page, BrowserContext
from sqlalchemy.orm import Session

from .models import TestRun, Journey, Step, StepResult, TestRunStatus
from .config import settings
from .logging import TestLogger, LogLevel
from .hooks import TestHooks, HookType

logger = logging.getLogger(__name__)


class StepAction(Enum):
    """Standard step actions supported by the executor."""
    GOTO = "goto"
    FILL = "fill"
    CLICK = "click"
    WAIT = "wait"
    ASSERT = "assert"
    ASSERT_VISIBLE = "assert_visible"
    ASSERT_TEXT = "assert_text"
    SELECT_OPTION = "select_option"
    HOVER = "hover"
    TYPE = "type"
    PRESS = "press"
    SCREENSHOT = "screenshot"
    WAIT_FOR_SELECTOR = "wait_for_selector"
    WAIT_FOR_NAVIGATION = "wait_for_navigation"


class TestExecutor:
    """
    Executes Playwright test journeys with comprehensive tracking.

    Features:
    - Real-time progress updates via callback
    - Screenshot capture on failure
    - Configurable retries with flakiness detection
    - Graceful cancellation
    - Detailed structured logging
    """

    def __init__(
        self,
        db: Session,
        base_url: Optional[str] = None,
        screenshot_dir: Optional[str] = None,
        headless: bool = True,
        test_logger: Optional[TestLogger] = None,
        max_retries: int = 0,
    ):
        """
        Initialize the test executor.

        Args:
            db: SQLAlchemy database session
            base_url: Base URL for navigation (default: from settings)
            screenshot_dir: Directory for failure screenshots
            headless: Run browsers in headless mode
            test_logger: Optional TestLogger for structured logging
            max_retries: Maximum number of retries on failure (Story 2.8)
        """
        self.db = db
        self.base_url = base_url or getattr(settings, 'base_url', 'http://localhost:3000')
        self.screenshot_dir = Path(screenshot_dir or getattr(settings, 'screenshot_dir', './screenshots'))
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        self.headless = headless
        self.test_logger = test_logger
        self.max_retries = max_retries
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._cancelled = False

    async def __aenter__(self):
        """Async context manager entry - initialize Playwright."""
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            args=['--no-sandbox', '--disable-setuid-sandbox'] if not self.headless else []
        )
        self._context = await self._browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            ignore_https_errors=True,
        )
        self._page = await self._context.new_page()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit - cleanup resources."""
        if self._page:
            await self._page.close()
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    def cancel(self):
        """Signal the running test to cancel."""
        self._cancelled = True

    async def execute_journey(
        self,
        test_run_id: str,
        journey: Journey,
        progress_callback: Optional[callable] = None,
        hooks: Optional[TestHooks] = None,
    ) -> Dict[str, Any]:
        """
        Execute a single journey and return results.

        Args:
            test_run_id: UUID of the test run
            journey: Journey model with steps
            progress_callback: Optional async callback for progress updates

        Returns:
            Dict with execution results including status, duration, step results
        """
        test_run = self.db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise ValueError(f"Test run {test_run_id} not found")

        start_time = datetime.utcnow()
        steps_results = []
        failed_step = None
        error_message = None

        try:
            # Update test run status to running
            test_run.status = TestRunStatus.RUNNING
            self.db.commit()

            # Get steps for this journey
            steps = (
                self.db.query(Step)
                .filter(Step.journey_id == journey.id)
                .order_by(Step.step_number)
                .all()
            )

            total_steps = len(steps)
            logger.info(f"Executing journey '{journey.name}' with {total_steps} steps")
            if self.test_logger:
                self.test_logger.info(
                    f"Starting journey '{journey.name}'",
                    journey_name=journey.name,
                    details={"total_steps": total_steps}
                )

            # Execute each step
            for step in steps:
                if self._cancelled:
                    raise TestCancelledError("Test was cancelled by user")

                # Story 2.9: Execute before_step hook
                if hooks:
                    try:
                        result = await hooks.before_step(self, step.step_number)
                        if not result.success:
                            self.test_logger.warning(
                                f"before_step hook failed for step {step.step_number}: {result.error}",
                                step_number=step.step_number
                            )
                    except Exception as e:
                        self.test_logger.warning(f"before_step hook error for step {step.step_number}: {e}")

                # Execute step with retry logic (Story 2.8)
                step_result = None
                retry_count = 0
                last_error = None

                for attempt in range(self.max_retries + 1):
                    step_result = await self._execute_step(step, progress_callback)

                    if step_result['status'] == 'passed':
                        # Step passed
                        if attempt > 0:
                            # Step passed after retry - mark as flaky
                            step_result['flaky'] = True
                            step_result['retry_count'] = attempt
                            if self.test_logger:
                                self.test_logger.warning(
                                    f"Step {step.step_number} passed after {attempt} retry(ies) - potentially flaky",
                                    step_number=step.step_number,
                                    step_description=step.description,
                                    details={
                                        "retry_count": attempt,
                                        "original_error": last_error,
                                        "flaky": True
                                    }
                                )
                        break

                    # Step failed
                    last_error = step_result.get('error', 'Unknown error')
                    retry_count = attempt

                    if attempt < self.max_retries:
                        # Retry this step
                        if self.test_logger:
                            self.test_logger.warning(
                                f"Step {step.step_number} failed, retrying... (attempt {attempt + 1}/{self.max_retries})",
                                step_number=step.step_number,
                                step_description=step.description,
                                details={
                                    "attempt": attempt + 1,
                                    "max_retries": self.max_retries,
                                    "error": last_error
                                }
                            )
                        # Wait before retry (exponential backoff)
                        await asyncio.sleep(min(2 ** attempt, 10))
                        # Create a new page for retry (fresh state)
                        await self._page.close()
                        self._page = await self._context.new_page()
                    else:
                        # All retries exhausted
                        step_result['flaky'] = retry_count > 0
                        step_result['retry_count'] = retry_count
                        if self.test_logger:
                            self.test_logger.error(
                                f"Step {step.step_number} failed after {retry_count} retry(ies)",
                                step_number=step.step_number,
                                step_description=step.description,
                                details={
                                    "retry_count": retry_count,
                                    "final_error": last_error
                                }
                            )

                steps_results.append(step_result)

                # Story 2.9: Execute after_step hook
                if hooks:
                    try:
                        result = await hooks.after_step(self, step.step_number)
                        if not result.success:
                            self.test_logger.warning(
                                f"after_step hook failed for step {step.step_number}: {result.error}",
                                step_number=step.step_number
                            )
                    except Exception as e:
                        self.test_logger.warning(f"after_step hook error for step {step.step_number}: {e}")

                # Calculate progress
                current_step = step.step_number
                progress = (current_step / total_steps) * 100 if total_steps > 0 else 100

                # Update progress
                if progress_callback:
                    await progress_callback({
                        'test_run_id': test_run_id,
                        'current_step': current_step,
                        'total_steps': total_steps,
                        'progress': progress,
                        'current_step_description': step.description,
                        'step_status': step_result['status'],
                    })

                # Check if step failed
                if step_result['status'] == 'failed':
                    failed_step = step
                    error_message = step_result.get('error', 'Step failed')
                    break

            # Determine final status
            if failed_step:
                final_status = TestRunStatus.FAILED
            else:
                final_status = TestRunStatus.COMPLETED

        except TestCancelledError:
            final_status = TestRunStatus.STOPPED
            error_message = "Test was cancelled by user"

        except Exception as e:
            final_status = TestRunStatus.FAILED
            error_message = str(e)
            logger.exception(f"Error executing journey '{journey.name}'")

        finally:
            # Calculate duration
            duration = (datetime.utcnow() - start_time).total_seconds()

            # Update test run
            test_run.status = final_status
            test_run.duration_seconds = duration
            test_run.completed_at = datetime.utcnow()
            test_run.steps_completed = len(steps_results)

            # Save step results
            for step_result in steps_results:
                step_result_db = StepResult(
                    test_run_id=test_run_id,
                    step_id=step_result['step_id'],
                    status=step_result['status'],
                    duration_seconds=step_result.get('duration', 0),
                    error_message=step_result.get('error'),
                    screenshot_path=step_result.get('screenshot_path'),
                    retry_count=step_result.get('retry_count', 0),  # Story 2.8
                    flaky=step_result.get('flaky', False),  # Story 2.8
                )
                self.db.add(step_result_db)

            self.db.commit()

            # Final progress update
            if progress_callback:
                await progress_callback({
                    'test_run_id': test_run_id,
                    'current_step': len(steps_results),
                    'total_steps': total_steps,
                    'progress': 100,
                    'current_step_description': 'Completed',
                    'step_status': final_status.value,
                    'error': error_message,
                })

        return {
            'test_run_id': test_run_id,
            'journey_id': str(journey.id),
            'journey_name': journey.name,
            'status': final_status.value,
            'duration_seconds': duration,
            'steps_completed': len(steps_results),
            'total_steps': total_steps,
            'failed_step': failed_step.step_number if failed_step else None,
            'error': error_message,
            'step_results': steps_results,
        }

    async def _execute_step(
        self,
        step: Step,
        progress_callback: Optional[callable] = None,
    ) -> Dict[str, Any]:
        """
        Execute a single step.

        Args:
            step: Step model to execute
            progress_callback: Optional callback for progress updates

        Returns:
            Dict with step execution result
        """
        step_start = datetime.utcnow()
        step_status = 'passed'
        error_message = None
        screenshot_path = None

        try:
            logger.info(f"Executing step {step.step_number}: {step.description}")
            if self.test_logger:
                self.test_logger.info(
                    f"Executing: {step.description}",
                    step_number=step.step_number,
                    step_description=step.description,
                    details={"action": step.action, "target": step.target}
                )

            # Parse step action
            action = step.action.lower()
            target = step.target
            value = step.value

            # Execute the action
            if action == StepAction.GOTO.value:
                url = target if target else value
                if not url.startswith('http'):
                    url = f"{self.base_url}{url}"
                await self._page.goto(url, wait_until='networkidle')
                logger.info(f"Navigated to {url}")

            elif action == StepAction.FILL.value:
                await self._page.fill(target, value)
                logger.info(f"Filled {target} with {value}")

            elif action == StepAction.CLICK.value:
                await self._page.click(target)
                logger.info(f"Clicked {target}")

            elif action == StepAction.WAIT.value:
                wait_time = int(value) if value and value.isdigit() else 1000
                await self._page.wait_for_timeout(wait_time)
                logger.info(f"Waited {wait_time}ms")

            elif action == StepAction.ASSERT_VISIBLE.value:
                element = await self._page.wait_for_selector(target, timeout=5000)
                if not await element.is_visible():
                    raise AssertionError(f"Element {target} is not visible")
                logger.info(f"Asserted {target} is visible")

            elif action == StepAction.WAIT_FOR_SELECTOR.value:
                await self._page.wait_for_selector(target, timeout=5000)
                logger.info(f"Waited for selector {target}")

            elif action == StepAction.SCREENSHOT.value:
                screenshot_name = f"step_{step.step_number}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.png"
                screenshot_path = str(self.screenshot_dir / screenshot_name)
                await self._page.screenshot(path=screenshot_path)
                logger.info(f"Screenshot saved to {screenshot_path}")

            else:
                # Default: try to click or fill based on target
                if value:
                    await self._page.fill(target, value)
                    logger.info(f"Filled {target} with {value}")
                else:
                    await self._page.click(target)
                    logger.info(f"Clicked {target}")

        except Exception as e:
            step_status = 'failed'
            error_message = str(e)
            logger.error(f"Step {step.step_number} failed: {error_message}")
            if self.test_logger:
                self.test_logger.error(
                    f"Step failed: {error_message}",
                    step_number=step.step_number,
                    step_description=step.description,
                    details={"error": error_message, "action": step.action, "target": step.target}
                )

            # Capture screenshot on failure
            screenshot_name = f"failure_step_{step.step_number}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.png"
            screenshot_path = str(self.screenshot_dir / screenshot_name)
            try:
                await self._page.screenshot(path=screenshot_path, full_page=True)
                logger.info(f"Failure screenshot saved to {screenshot_path}")
            except Exception as screenshot_error:
                logger.warning(f"Failed to capture screenshot: {screenshot_error}")

        step_duration = (datetime.utcnow() - step_start).total_seconds()

        return {
            'step_id': str(step.id),
            'step_number': step.step_number,
            'description': step.description,
            'status': step_status,
            'duration': step_duration,
            'error': error_message,
            'screenshot_path': screenshot_path,
        }


class TestCancelledError(Exception):
    """Raised when a test is cancelled by the user."""
    pass


# Global registry for running tests (allows cancellation)
_running_tests: Dict[str, TestExecutor] = {}


async def execute_test_run(
    test_run_id: str,
    db: Session,
    base_url: Optional[str] = None,
    headless: bool = True,
) -> Dict[str, Any]:
    """
    Execute a test run with all its journeys.

    Args:
        test_run_id: UUID of the test run
        db: Database session
        base_url: Base URL for testing
        headless: Run browsers in headless mode

    Returns:
        Dict with aggregated results
    """
    from .logging import get_test_logger, remove_test_logger
    from .hooks import load_hooks_from_spec

    test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
    if not test_run:
        raise ValueError(f"Test run {test_run_id} not found")

    # Get max_retries from test run
    max_retries = getattr(test_run, 'max_retries', 0) or 0

    # Get or create test logger
    test_logger = get_test_logger(test_run_id, db)
    test_logger.info(f"Starting test run {test_run_id}", details={"max_retries": max_retries})

    # Load hooks from spec (Story 2.9)
    hooks = None
    if test_run.spec:
        try:
            hooks = load_hooks_from_spec(test_run.spec.content)
            test_logger.info(f"Loaded {len(hooks._hooks)} hook categories from spec")
        except Exception as e:
            test_logger.warning(f"Failed to load hooks from spec: {e}")
            hooks = None

    # Get journeys to execute
    journeys = test_run.spec.journeys if test_run.spec else []

    results = {
        'test_run_id': test_run_id,
        'total_journeys': len(journeys),
        'journeys_passed': 0,
        'journeys_failed': 0,
        'journeys_passed_with_retry': 0,  # Story 2.8: Flaky test tracking
        'flaky_tests': [],  # List of test names that passed after retry
        'hook_results': [],  # Story 2.9: Hook execution results
        'journey_results': [],
    }

    try:
        async with TestExecutor(
            db=db,
            base_url=base_url,
            headless=headless,
            test_logger=test_logger,
            max_retries=max_retries
        ) as executor:
            _running_tests[test_run_id] = executor

            # Story 2.9: Execute before_all hook
            if hooks:
                try:
                    result = await hooks.before_all(executor)
                    results['hook_results'].append({
                        'hook_type': 'before_all',
                        'success': result.success,
                        'error': result.error,
                        'duration_seconds': result.duration_seconds,
                    })
                    if not result.success:
                        test_logger.error(f"before_all hook failed: {result.error}")
                        # Continue anyway as setup failure is logged but doesn't block
                except Exception as e:
                    test_logger.error(f"before_all hook error: {e}")

            try:
                for journey in journeys:
                    # Story 2.9: Execute before_each hook
                    if hooks:
                        try:
                            result = await hooks.before_each(executor)
                            results['hook_results'].append({
                                'hook_type': 'before_each',
                                'journey': journey.name,
                                'success': result.success,
                                'error': result.error,
                                'duration_seconds': result.duration_seconds,
                            })
                            if not result.success:
                                test_logger.error(f"before_each hook failed for '{journey.name}': {result.error}")
                        except Exception as e:
                            test_logger.error(f"before_each hook error for '{journey.name}': {e}")

                    journey_result = await executor.execute_journey(test_run_id, journey, hooks=hooks)
                    results['journey_results'].append(journey_result)

                    # Check for flaky tests (passed after retry)
                    has_flaky_steps = any(
                        sr.get('flaky', False) for sr in journey_result.get('step_results', [])
                    )

                    if journey_result['status'] == 'completed':
                        results['journeys_passed'] += 1
                        if has_flaky_steps:
                            results['journeys_passed_with_retry'] += 1
                            results['flaky_tests'].append(journey.name)
                            test_logger.warning(
                                f"Journey '{journey.name}' completed but had flaky steps",
                                journey_name=journey.name,
                                details={"flaky": True}
                            )
                        else:
                            test_logger.info(f"Journey '{journey.name}' completed", journey_name=journey.name)
                    else:
                        results['journeys_failed'] += 1
                        test_logger.error(
                            f"Journey '{journey.name}' failed: {journey_result.get('error', 'Unknown error')}",
                            journey_name=journey.name,
                            details={"failed_step": journey_result.get('failed_step')}
                        )

                    # Story 2.9: Execute after_each hook
                    if hooks:
                        try:
                            result = await hooks.after_each(executor)
                            results['hook_results'].append({
                                'hook_type': 'after_each',
                                'journey': journey.name,
                                'success': result.success,
                                'error': result.error,
                                'duration_seconds': result.duration_seconds,
                            })
                            # Log but don't fail if after_each fails
                            if not result.success:
                                test_logger.warning(f"after_each hook failed for '{journey.name}': {result.error}")
                        except Exception as e:
                            test_logger.warning(f"after_each hook error for '{journey.name}': {e}")

            finally:
                del _running_tests[test_run_id]

            # Story 2.9: Execute after_all hook
            if hooks:
                try:
                    result = await hooks.after_all(executor)
                    results['hook_results'].append({
                        'hook_type': 'after_all',
                        'success': result.success,
                        'error': result.error,
                        'duration_seconds': result.duration_seconds,
                    })
                    if not result.success:
                        test_logger.warning(f"after_all hook failed: {result.error}")
                except Exception as e:
                    test_logger.warning(f"after_all hook error: {e}")

    finally:
        # Log final results
        test_logger.info(
            f"Test run completed: {results['journeys_passed']} passed, {results['journeys_failed']} failed",
            details={
                "total_journeys": results['total_journeys'],
                "journeys_passed": results['journeys_passed'],
                "journeys_failed": results['journeys_failed'],
                "journeys_passed_with_retry": results['journeys_passed_with_retry'],
                "flaky_tests": results['flaky_tests'],
            }
        )

        # Update test run with flaky test info
        if results['flaky_tests']:
            test_run.error_message = f"Completed with {len(results['flaky_tests'])} flaky test(s): {', '.join(results['flaky_tests'])}"
            db.commit()

        # Keep logger for retrieval, don't remove immediately
        # remove_test_logger(test_run_id)

    return results


def cancel_test_run(test_run_id: str) -> bool:
    """
    Cancel a running test run.

    Args:
        test_run_id: UUID of the test run to cancel

    Returns:
        True if cancelled, False if not found
    """
    executor = _running_tests.get(test_run_id)
    if executor:
        executor.cancel()
        return True
    return False
