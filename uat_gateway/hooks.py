"""
UAT Gateway Test Hooks

Provides setup/teardown hooks for test suites (Story 2.9).

Hooks can be defined at three levels:
- Global: Run before/after all tests
- Journey: Run before/after each journey
- Step: Run before/after specific steps
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List, Callable, TYPE_CHECKING
from enum import Enum
from dataclasses import dataclass

from sqlalchemy.orm import Session

from .models import TestRun, Journey, Step
from .logging import TestLogger, LogLevel

if TYPE_CHECKING:
    from .executor import TestExecutor

logger = logging.getLogger(__name__)


class HookType(str, Enum):
    """Types of hooks."""
    BEFORE_ALL = "before_all"      # Global setup before all tests
    AFTER_ALL = "after_all"        # Global teardown after all tests
    BEFORE_EACH = "before_each"    # Journey setup before each journey
    AFTER_EACH = "after_each"      # Journey teardown after each journey
    BEFORE_STEP = "before_step"    # Step setup before specific step
    AFTER_STEP = "after_step"      # Step teardown after specific step


@dataclass
class HookResult:
    """Result of hook execution."""
    hook_type: HookType
    success: bool
    error: Optional[str] = None
    duration_seconds: float = 0.0


class TestHooks:
    """
    Manages setup and teardown hooks for test execution.

    Hooks are JavaScript/code snippets that execute in the browser context.
    They can perform actions like:
    - Logging in before tests
    - Cleaning up test data after tests
    - Setting up test fixtures
    - Navigating to specific pages
    """

    def __init__(
        self,
        db: Session,
        test_run_id: str,
        test_logger: Optional[TestLogger] = None,
    ):
        """
        Initialize test hooks manager.

        Args:
            db: Database session
            test_run_id: UUID of the test run
            test_logger: Optional test logger
        """
        self.db = db
        self.test_run_id = test_run_id
        self.test_logger = test_logger
        self._hooks: Dict[HookType, List[str]] = {
            HookType.BEFORE_ALL: [],
            HookType.AFTER_ALL: [],
            HookType.BEFORE_EACH: [],
            HookType.AFTER_EACH: [],
            HookType.BEFORE_STEP: {},
            HookType.AFTER_STEP: {},
        }

    def add_hook(self, hook_type: HookType, code: str, step_number: Optional[int] = None):
        """
        Add a hook.

        Args:
            hook_type: Type of hook
            code: JavaScript code to execute
            step_number: For BEFORE_STEP/AFTER_STEP, the step number
        """
        if hook_type in (HookType.BEFORE_STEP, HookType.AFTER_STEP):
            if step_number is None:
                raise ValueError(f"step_number required for {hook_type}")
            if step_number not in self._hooks[hook_type]:
                self._hooks[hook_type][step_number] = []
            self._hooks[hook_type][step_number].append(code)
        else:
            self._hooks[hook_type].append(code)

    async def execute_hook(
        self,
        hook_type: HookType,
        executor: "TestExecutor",
        step_number: Optional[int] = None,
    ) -> HookResult:
        """
        Execute a hook.

        Args:
            hook_type: Type of hook to execute
            executor: TestExecutor with active page
            step_number: For step-level hooks

        Returns:
            HookResult with execution status
        """
        import time
        start_time = time.time()

        try:
            # Get hook code
            if hook_type in (HookType.BEFORE_STEP, HookType.AFTER_STEP):
                codes = self._hooks[hook_type].get(step_number, [])
            else:
                codes = self._hooks[hook_type]

            if not codes:
                return HookResult(
                    hook_type=hook_type,
                    success=True,
                    duration_seconds=0.0,
                )

            # Execute each hook code
            for code in codes:
                if self.test_logger:
                    self.test_logger.info(
                        f"Executing {hook_type.value} hook",
                        details={"step_number": step_number} if step_number else None
                    )

                # Execute JavaScript in browser context
                result = await executor._page.evaluate(code)

                if self.test_logger:
                    self.test_logger.info(
                        f"Completed {hook_type.value} hook",
                        details={"result": str(result)[:100]}  # Truncate long results
                    )

            duration = time.time() - start_time
            return HookResult(
                hook_type=hook_type,
                success=True,
                duration_seconds=duration,
            )

        except Exception as e:
            duration = time.time() - start_time
            error_msg = str(e)
            logger.error(f"Hook {hook_type.value} failed: {error_msg}")
            if self.test_logger:
                self.test_logger.error(
                    f"Hook {hook_type.value} failed: {error_msg}",
                    details={"step_number": step_number} if step_number else None
                )

            return HookResult(
                hook_type=hook_type,
                success=False,
                error=error_msg,
                duration_seconds=duration,
            )

    async def before_all(self, executor: "TestExecutor") -> HookResult:
        """Execute global setup before all tests."""
        return await self.execute_hook(HookType.BEFORE_ALL, executor)

    async def after_all(self, executor: "TestExecutor") -> HookResult:
        """Execute global teardown after all tests."""
        return await self.execute_hook(HookType.AFTER_ALL, executor)

    async def before_each(self, executor: "TestExecutor") -> HookResult:
        """Execute journey setup before each journey."""
        return await self.execute_hook(HookType.BEFORE_EACH, executor)

    async def after_each(self, executor: "TestExecutor") -> HookResult:
        """Execute journey teardown after each journey."""
        return await self.execute_hook(HookType.AFTER_EACH, executor)

    async def before_step(self, executor: "TestExecutor", step_number: int) -> HookResult:
        """Execute step setup before specific step."""
        return await self.execute_hook(HookType.BEFORE_STEP, executor, step_number)

    async def after_step(self, executor: "TestExecutor", step_number: int) -> HookResult:
        """Execute step teardown after specific step."""
        return await self.execute_hook(HookType.AFTER_STEP, executor, step_number)


def load_hooks_from_spec(spec_content: str) -> TestHooks:
    """
    Load hooks from spec file content.

    Parses spec for hook definitions in format:
    ```yaml
    hooks:
      before_all:
        - "await page.goto('/login')"
        - "await page.fill('#user', 'test_user')"
      after_each:
        - "await page.screenshot({path: 'screenshot.png'})"
    ```

    Args:
        spec_content: Spec file content

    Returns:
        TestHooks with parsed hooks
    """
    import yaml
    import re

    hooks = TestHooks(db=None, test_run_id="")

    # Try YAML format
    try:
        data = yaml.safe_load(spec_content)
        if isinstance(data, dict) and 'hooks' in data:
            hook_definitions = data['hooks']

            for hook_name, codes in hook_definitions.items():
                try:
                    hook_type = HookType(hook_name)
                    if isinstance(codes, list):
                        for code in codes:
                            hooks.add_hook(hook_type, code)
                except ValueError:
                    # Unknown hook type, skip
                    pass

    except yaml.YAMLError:
        pass

    # Try Markdown format: ```hook:before_all`` code ```
    for match in re.finditer(r'```hook:(\w+)\s*\n(.*?)```', spec_content, re.DOTALL):
        hook_name, code = match.groups()
        try:
            hook_type = HookType(hook_name)
            hooks.add_hook(hook_type, code.strip())
        except ValueError:
            pass

    return hooks
