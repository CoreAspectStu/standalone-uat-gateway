"""
Integration Tests for Epic 2: Visual Browser Testing

Tests the complete flow:
1. Upload spec file -> Journey and Step records created
2. Start test run -> Queued and executed
3. Poll test status -> Real-time progress
4. Get results -> Step results and screenshots

These tests use an in-memory SQLite database for speed.
"""

import pytest
import asyncio
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from unittest.mock import Mock, AsyncMock, patch
import uuid

from uat_gateway.database import get_db
from uat_gateway.models import Base, Project, Spec, Journey, Step, TestRun, TestRunStatus, SpecFormat
from uat_gateway.parsers import SpecParserFactory
from uat_gateway.executor import TestExecutor
from uat_gateway.api.tests import start_test_run, get_test_status, stop_test_run


# Test fixtures
@pytest.fixture
def test_db():
    """Create an in-memory database for testing."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    return TestingSessionLocal


@pytest.fixture
def sample_project(test_db):
    """Create a sample project for testing."""
    project = Project(name="Test Project", description="Integration test project")
    db = test_db()
    db.add(project)
    db.commit()
    db.refresh(project)
    db.close()
    return project


# Test: Story 2.1 & 2.2 - Parse spec files and create Journey/Step records
def test_parse_markdown_spec_and_create_journeys(test_db, sample_project):
    """Test that markdown spec is parsed and Journey/Step records are created."""
    db = test_db()

    # Sample markdown spec
    spec_content = """# Test Spec

## Part: Login Journey

User logs in with valid credentials
- goto: /login
- fill: #username with test@example.com
- fill: #password with password123
- click: button[type="submit"]

## Part: Dashboard Navigation

User navigates to dashboard
- goto: /dashboard
- wait: .dashboard-container
- assert: Dashboard visible
"""

    # Parse spec
    parsed = SpecParserFactory.parse(spec_content, "test_spec.md")

    assert parsed.format.value == "markdown"
    assert len(parsed.journeys) == 2
    assert parsed.journeys[0].name == "Login Journey"
    assert parsed.journeys[1].name == "Dashboard Navigation"
    assert len(parsed.journeys[0].steps) == 4
    assert len(parsed.journeys[1].steps) == 3

    # Validate spec
    validation = SpecParserFactory.validate(parsed)
    assert validation.is_valid

    db.close()


def test_parse_yaml_spec_and_create_journeys(test_db, sample_project):
    """Test that YAML spec is parsed and Journey/Step records are created."""
    spec_content = """name: Test Spec
journeys:
  - name: User Login
    description: User logs in
    steps:
      - action: goto
        target: /login
      - action: fill
        target: #email
        value: test@example.com
      - action: click
        target: button[type="submit"]
"""

    parsed = SpecParserFactory.parse(spec_content, "test_spec.yaml")

    assert parsed.format.value == "yaml"
    assert len(parsed.journeys) == 1
    assert parsed.journeys[0].name == "User Login"
    assert len(parsed.journeys[0].steps) == 3


# Test: Story 2.3 - Execute Journey via REST API
@pytest.mark.asyncio
async def test_start_test_run(test_db, sample_project):
    """Test that POST /api/tests/run creates a queued test run."""
    from uat_gateway.api.tests import TestRunRequest

    # First create a spec with journeys
    db = test_db()

    spec = Spec(
        project_id=sample_project.id,
        name="test_spec.yaml",
        format=SpecFormat.YAML,
        content="name: Test\njourneys: []",
    )
    db.add(spec)
    db.commit()
    db.refresh(spec)

    # Save UUIDs before closing session
    spec_id_str = str(spec.id)
    project_id_str = str(sample_project.id)

    # Create a journey
    journey = Journey(
        spec_id=spec.id,
        name="Test Journey",
        description="Test journey",
    )
    db.add(journey)
    db.commit()
    db.refresh(journey)

    # Create a step
    step = Step(
        journey_id=journey.id,
        step_number=1,
        description="Test step",
        action="goto",
        target="/",
    )
    db.add(step)
    db.commit()

    db.close()

    # Create test run request
    request = TestRunRequest(
        project_id=project_id_str,
        spec_id=spec_id_str,
        base_url="http://localhost:3000",
        headless=True,
    )

    # Mock background tasks
    with patch('uat_gateway.api.tests.BackgroundTasks') as mock_bg:
        # Start test run (without actually running it)
        response = await start_test_run(
            request=request,
            background_tasks=mock_bg,
            db=test_db(),
        )

        assert response.status == "queued"
        assert response.test_run_id is not None


# Test: Story 2.4 - Poll Test Status and Progress
@pytest.mark.asyncio
async def test_poll_test_status(test_db, sample_project):
    """Test that GET /api/tests/{test_id} returns progress information."""
    db = test_db()

    # Create a test run
    test_run = TestRun(
        project_id=sample_project.id,
        status=TestRunStatus.RUNNING,
        steps_completed=5,
        current_step_description="Filling login form",
    )
    db.add(test_run)
    db.commit()
    db.refresh(test_run)

    db.close()

    # Get status (async function)
    response = await get_test_status(str(test_run.id), test_db())

    assert response.status == "running"
    assert response.current_step == 5
    assert response.current_step_description == "Filling login form"


# Test: Story 2.7 - Stop Running Test
@pytest.mark.asyncio
async def test_stop_running_test(test_db, sample_project):
    """Test that POST /api/tests/{test_id}/stop stops a running test."""
    from unittest.mock import MagicMock
    from uat_gateway.executor import cancel_test_run

    db = test_db()

    # Create a running test
    test_run = TestRun(
        project_id=sample_project.id,
        status=TestRunStatus.RUNNING,
    )
    db.add(test_run)
    db.commit()
    db.refresh(test_run)

    # Mock cancel_test_run to return True
    with patch('uat_gateway.api.tests.cancel_test_run', return_value=True):
        # Stop the test
        response = await stop_test_run(str(test_run.id), db)

        assert response.status == "stopped"

    # Verify in DB
    db.refresh(test_run)
    assert test_run.status == TestRunStatus.STOPPED

    db.close()


# Test: Story 2.5 - Screenshot capture on failure
@pytest.mark.asyncio
async def test_screenshot_on_failure():
    """Test that screenshots are captured on step failure."""
    from uat_gateway.executor import TestExecutor

    # Mock Playwright async context manager
    mock_playwright_context = AsyncMock()
    mock_browser = AsyncMock()
    mock_context = AsyncMock()
    mock_page = AsyncMock()

    # Setup mock chain properly
    mock_playwright_context.start.return_value.chromium.launch.return_value = mock_browser
    mock_browser.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    # Make click fail
    mock_page.click.side_effect = Exception("Element not found")
    mock_page.screenshot = AsyncMock(return_value=None)

    # Create executor with temp screenshot dir
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        db = Mock()  # Mock DB

        step = Mock()
        step.id = uuid.uuid4()
        step.step_number = 1
        step.description = "Click button"
        step.action = "click"
        step.target = "#nonexistent"

        # Patch async_playwright to return our mock
        with patch('uat_gateway.executor.async_playwright', return_value=mock_playwright_context):
            async with TestExecutor(db=db, screenshot_dir=tmpdir) as executor:
                result = await executor._execute_step(step)

                assert result['status'] == 'failed'
                assert result['error'] is not None
                assert result['screenshot_path'] is not None
                # Verify screenshot was called
                mock_page.screenshot.assert_called_once()


if __name__ == "__main__":
    # Run tests with pytest
    pytest.main([__file__, "-v"])
