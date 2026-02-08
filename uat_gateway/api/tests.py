"""
UAT Gateway Tests API

Endpoints for executing tests, polling status, and managing test runs.
"""

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import uuid
import asyncio

from ..database import get_db
from ..models import TestRun, TestRunStatus, Project, Spec
from ..executor import execute_test_run, cancel_test_run
from ..logging import get_test_logger, LogLevel

router = APIRouter(prefix="/api/tests", tags=["Tests"])


# Schemas
class TestRunRequest(BaseModel):
    """Request schema for starting a test run."""
    project_id: str
    spec_id: Optional[str] = None
    journey_names: Optional[List[str]] = Field(
        default=None,
        description="List of specific journey names to run. If None, runs all journeys."
    )
    base_url: str = Field(
        default="http://localhost:3000",
        description="Base URL for the application under test"
    )
    headless: bool = Field(
        default=True,
        description="Run browsers in headless mode"
    )
    callback_url: Optional[str] = Field(
        default=None,
        description="Optional webhook URL for completion notification"
    )
    max_retries: int = Field(
        default=0,
        description="Number of retries on failure (Story 2.8)"
    )


class TestRunResponse(BaseModel):
    """Response schema for test run creation."""
    test_run_id: str
    project_id: str
    status: str
    created_at: datetime
    message: str


class TestStatusResponse(BaseModel):
    """Response schema for test status polling."""
    test_run_id: str
    project_id: str
    status: str
    current_step: int = 0
    total_steps: int = 0
    progress: float = 0.0
    current_step_description: Optional[str] = None
    journeys_passed: int = 0
    journeys_failed: int = 0
    journeys_passed_with_retry: int = 0  # Story 2.8: Flaky tests
    flaky_tests: List[str] = []  # Story 2.8: Names of flaky tests
    total_journeys: int = 0
    duration_seconds: Optional[float] = None
    error: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class StepResultSchema(BaseModel):
    """Schema for step result."""
    step_id: str
    step_number: int
    description: str
    status: str
    duration_seconds: float
    error_message: Optional[str] = None
    screenshot_path: Optional[str] = None


class JourneyResultSchema(BaseModel):
    """Schema for journey result."""
    journey_id: str
    journey_name: str
    status: str
    duration_seconds: float
    steps_completed: int
    total_steps: int
    failed_step: Optional[int] = None
    error: Optional[str] = None


class FullTestResultResponse(BaseModel):
    """Response schema for full test results (Story 4.4)."""
    test_run_id: str
    project_id: str
    status: str
    journeys_passed: int
    journeys_failed: int
    total_journeys: int
    duration_seconds: Optional[float] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    journey_results: List[JourneyResultSchema]
    step_results: List[StepResultSchema]


@router.post("/run", response_model=TestRunResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_test_run(
    request: TestRunRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Start a test run.

    Queues the test for execution and returns immediately with a test_run_id.
    The test runs in the background.

    Acceptance Criteria (Story 2.3):
    - Returns 202 with test_id and status "queued"
    - Test starts executing in the background
    - Test runs Playwright browser automation
    """
    # Verify project exists
    try:
        project_id_uuid = uuid.UUID(request.project_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID format"
        )

    project = db.query(Project).filter(Project.id == project_id_uuid).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{request.project_id}' not found"
        )

    # Get spec (if provided)
    spec = None
    if request.spec_id:
        try:
            spec_id_uuid = uuid.UUID(request.spec_id)
            spec = db.query(Spec).filter(
                Spec.id == spec_id_uuid,
                Spec.project_id == project_id_uuid
            ).first()
            if not spec:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Spec with ID '{request.spec_id}' not found"
                )
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid spec ID format"
            )

    # Create test run record
    test_run = TestRun(
        project_id=project_id_uuid,
        spec_id=spec.id if spec else None,
        status=TestRunStatus.QUEUED,
        base_url=request.base_url,
        headless=request.headless,
        max_retries=request.max_retries,  # Story 2.8
        callback_url=request.callback_url,  # For completion notification
    )
    db.add(test_run)
    db.commit()
    db.refresh(test_run)

    # Queue background execution
    background_tasks.add_task(
        _run_test_and_notify,
        str(test_run.id),
        request.base_url,
        request.headless,
        request.callback_url,
    )

    return TestRunResponse(
        test_run_id=str(test_run.id),
        project_id=str(project_id_uuid),
        status=test_run.status.value,
        created_at=test_run.created_at,
        message="Test run queued successfully",
    )


@router.get("/{test_id}", response_model=TestStatusResponse)
async def get_test_status(test_id: str, db: Session = Depends(get_db)):
    """
    Get the current status of a test run.

    Acceptance Criteria (Story 2.4):
    - Returns current status (queued/running/completed/failed)
    - Includes current_step_number and total_steps
    - Includes current_step_description
    - Includes percentage_complete
    """
    # Verify test run exists
    try:
        test_id_uuid = uuid.UUID(test_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid test ID format"
        )

    test_run = db.query(TestRun).filter(TestRun.id == test_id_uuid).first()
    if not test_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test run with ID '{test_id}' not found"
        )

    # Calculate progress
    total_steps = 0
    current_step = test_run.steps_completed or 0

    # Count total steps from spec journeys
    if test_run.spec:
        for journey in test_run.spec.journeys:
            total_steps += len(journey.steps)

    progress = (current_step / total_steps * 100) if total_steps > 0 else 100

    # Count journey results and check for flaky tests (Story 2.8)
    journeys_passed = 0
    journeys_failed = 0
    journeys_passed_with_retry = 0
    flaky_tests = []
    total_journeys = 0

    if test_run.spec:
        total_journeys = len(test_run.spec.journeys)
        # Check for flaky tests in error_message (temporarily stored there)
        if test_run.error_message and "flaky test" in test_run.error_message.lower():
            # Parse flaky tests from error message
            import re
            flaky_match = re.search(r'flaky test\(s\): (.+)', test_run.error_message)
            if flaky_match:
                flaky_tests = [t.strip() for t in flaky_match.group(1).split(',')]
                journeys_passed_with_retry = len(flaky_tests)

        # TODO: Count from actual results when journeys have status tracking
        # For now, count from status
        if test_run.status == TestRunStatus.COMPLETED:
            journeys_passed = total_journeys
        elif test_run.status == TestRunStatus.FAILED:
            journeys_failed = total_journeys

    return TestStatusResponse(
        test_run_id=str(test_run.id),
        project_id=str(test_run.project_id),
        status=test_run.status.value,
        current_step=current_step,
        total_steps=total_steps,
        progress=progress,
        current_step_description=test_run.current_step_description,
        journeys_passed=journeys_passed,
        journeys_failed=journeys_failed,
        journeys_passed_with_retry=journeys_passed_with_retry,
        flaky_tests=flaky_tests,
        total_journeys=total_journeys,
        duration_seconds=test_run.duration_seconds,
        error=test_run.error_message,
        created_at=test_run.created_at,
        completed_at=test_run.completed_at,
    )


@router.post("/{test_id}/stop", response_model=TestStatusResponse)
async def stop_test_run(test_id: str, db: Session = Depends(get_db)):
    """
    Stop a running test run.

    Acceptance Criteria (Story 2.7):
    - Test status changes to "stopped"
    - Playwright browser session terminates
    - Partial results are saved
    - Resources are released
    """
    # Verify test run exists
    try:
        test_id_uuid = uuid.UUID(test_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid test ID format"
        )

    test_run = db.query(TestRun).filter(TestRun.id == test_id_uuid).first()
    if not test_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test run with ID '{test_id}' not found"
        )

    # Only allow stopping queued or running tests
    if test_run.status not in [TestRunStatus.QUEUED, TestRunStatus.RUNNING]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot stop test with status '{test_run.status.value}'"
        )

    # Attempt to cancel
    cancelled = cancel_test_run(test_id)

    if cancelled:
        test_run.status = TestRunStatus.STOPPED
        test_run.completed_at = datetime.utcnow()
        db.commit()
    else:
        # Test may have already completed
        if test_run.status == TestRunStatus.QUEUED:
            test_run.status = TestRunStatus.STOPPED
            test_run.completed_at = datetime.utcnow()
            db.commit()

    # Return updated status
    return await get_test_status(test_id, db)


@router.get("/{test_id}/full", response_model=FullTestResultResponse)
async def get_full_test_results(test_id: str, db: Session = Depends(get_db)):
    """
    Get complete test results with all journey and step details.

    Acceptance Criteria (Story 4.4):
    - Returns complete JSON response in under 1 second
    - Includes all journey results
    - Includes all step results with timing
    - Includes screenshot URLs for failures
    - Includes logs and error messages
    """
    # Verify test run exists
    try:
        test_id_uuid = uuid.UUID(test_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid test ID format"
        )

    test_run = db.query(TestRun).filter(TestRun.id == test_id_uuid).first()
    if not test_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test run with ID '{test_id}' not found"
        )

    # Gather journey results
    journey_results = []
    if test_run.spec:
        for journey in test_run.spec.journeys:
            # Count steps for this journey
            total_steps = len(journey.steps)
            # Find the last step result for this journey to determine status
            # TODO: Implement proper journey result tracking
            journey_results.append(JourneyResultSchema(
                journey_id=str(journey.id),
                journey_name=journey.name,
                status="unknown",  # Will be populated from actual results
                duration_seconds=0.0,
                steps_completed=0,
                total_steps=total_steps,
            ))

    # Gather step results
    step_results = []
    for step_result in test_run.step_results:
        step_results.append(StepResultSchema(
            step_id=str(step_result.step_id),
            step_number=step_result.step.step_number,
            description=step_result.step.description,
            status=step_result.status,
            duration_seconds=step_result.duration_seconds,
            error_message=step_result.error_message,
            screenshot_path=step_result.screenshot_path,
        ))

    # Count journey statuses
    journeys_passed = sum(1 for jr in journey_results if jr.status == "completed")
    journeys_failed = sum(1 for jr in journey_results if jr.status == "failed")

    return FullTestResultResponse(
        test_run_id=str(test_run.id),
        project_id=str(test_run.project_id),
        status=test_run.status.value,
        journeys_passed=journeys_passed,
        journeys_failed=journeys_failed,
        total_journeys=len(journey_results),
        duration_seconds=test_run.duration_seconds,
        created_at=test_run.created_at,
        completed_at=test_run.completed_at,
        journey_results=journey_results,
        step_results=step_results,
    )


@router.get("/{test_id}/logs")
async def get_test_logs(
    test_id: str,
    level: Optional[str] = None,
    journey_name: Optional[str] = None,
    limit: Optional[int] = None,
    db: Session = Depends(get_db),
):
    """
    Get logs for a test run.

    Acceptance Criteria (Story 2.6):
    - Returns log messages as they were generated
    - Each log includes timestamp and log level
    - Each log includes journey and step context
    - Can filter by level (INFO, WARNING, ERROR)
    - Errors are included in response
    """
    # Verify test run exists
    try:
        test_id_uuid = uuid.UUID(test_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid test ID format"
        )

    test_run = db.query(TestRun).filter(TestRun.id == test_id_uuid).first()
    if not test_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test run with ID '{test_id}' not found"
        )

    # Get test logger
    test_logger = get_test_logger(test_id, db)

    # Parse level filter
    level_filter = None
    if level:
        try:
            level_filter = LogLevel(level.upper())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid log level '{level}'. Must be one of: DEBUG, INFO, WARNING, ERROR, CRITICAL"
            )

    # Get filtered logs
    logs = test_logger.get_logs(level=level_filter, journey_name=journey_name, limit=limit)

    return {
        "test_run_id": test_id,
        "logs": [log.__dict__ for log in logs],
        "total": len(logs),
    }


@router.get("/{test_id}/logs/stream")
async def stream_test_logs(
    test_id: str,
    level: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Stream logs for a running test run using Server-Sent Events (SSE).

    Acceptance Criteria (Story 2.6):
    - Real-time log streaming as test executes
    - Logs scroll automatically as new entries arrive
    - Can filter by level
    - Connection closes when test completes

    Returns:
        SSE stream with log entries
    """
    # Verify test run exists
    try:
        test_id_uuid = uuid.UUID(test_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid test ID format"
        )

    test_run = db.query(TestRun).filter(TestRun.id == test_id_uuid).first()
    if not test_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test run with ID '{test_id}' not found"
        )

    # Get test logger and subscribe
    test_logger = get_test_logger(test_id, db)
    queue = test_logger.subscribe()

    # Parse level filter
    level_filter = None
    if level:
        try:
            level_filter = LogLevel(level.upper())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid log level '{level}'"
            )

    from fastapi.responses import StreamingResponse

    async def log_streamer():
        """Generate SSE events for log entries."""
        try:
            # Send existing logs first
            existing_logs = test_logger.get_logs(level=level_filter)
            for log in existing_logs:
                yield f"data: {log.to_json()}\n\n"

            # Stream new logs
            while True:
                try:
                    # Wait for new log with timeout
                    log = await asyncio.wait_for(queue.get(), timeout=1.0)

                    # Apply level filter
                    if level_filter:
                        level_order = {
                            LogLevel.DEBUG: 0,
                            LogLevel.INFO: 1,
                            LogLevel.WARNING: 2,
                            LogLevel.ERROR: 3,
                            LogLevel.CRITICAL: 4,
                        }
                        if level_order[LogLevel(log.level)] < level_order[level_filter]:
                            continue

                    yield f"data: {log.to_json()}\n\n"

                    # Check if test is complete
                    db.refresh(test_run)
                    if test_run.is_complete:
                        # Send final message and close
                        yield f"data: {{\"type\": \"done\", \"test_run_id\": \"{test_id}\"}}\n\n"
                        break

                except asyncio.TimeoutError:
                    # Send keepalive
                    yield ": keepalive\n\n"

                    # Check if test is complete
                    db.refresh(test_run)
                    if test_run.is_complete:
                        yield f"data: {{\"type\": \"done\", \"test_run_id\": \"{test_id}\"}}\n\n"
                        break

        finally:
            test_logger.unsubscribe(queue)

    return StreamingResponse(
        log_streamer(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{test_id}/failures")
async def get_failure_analysis(
    test_id: str,
    db: Session = Depends(get_db),
):
    """
    Get detailed failure analysis for a test run.

    Story 3.3: View Detailed Failure Analysis
    - Shows failed steps highlighted with step numbers and descriptions
    - Shows error messages and stack traces
    - Shows screenshots of failures
    - Shows all previous steps with their status
    """
    # Verify test run exists
    try:
        test_id_uuid = uuid.UUID(test_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid test ID format"
        )

    test_run = db.query(TestRun).filter(TestRun.id == test_id_uuid).first()
    if not test_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test run with ID '{test_id}' not found"
        )

    # Gather failure information
    failed_steps = []
    all_steps = []

    for step_result in test_run.step_results:
        step_data = {
            "step_id": str(step_result.step_id),
            "step_number": step_result.step.step_number,
            "description": step_result.step.description,
            "action": step_result.step.action,
            "target": step_result.step.target,
            "value": step_result.step.value,
            "status": step_result.status,
            "duration_seconds": step_result.duration_seconds,
            "error_message": step_result.error_message,
            "screenshot_path": step_result.screenshot_path,
            "screenshot_url": f"/screenshots/{step_result.screenshot_path}" if step_result.screenshot_path else None,
            "retry_count": step_result.retry_count,
            "flaky": step_result.flaky,
        }

        all_steps.append(step_data)

        if step_result.status == "failed":
            failed_steps.append(step_data)

    # Build journey context
    journeys_context = []
    if test_run.spec:
        for journey in test_run.spec.journeys:
            journey_steps = [
                {
                    "step_number": step.step_number,
                    "description": step.description,
                    "action": step.action,
                    "target": step.target,
                }
                for step in sorted(journey.steps, key=lambda s: s.step_number)
            ]
            journeys_context.append({
                "journey_id": str(journey.id),
                "name": journey.name,
                "description": journey.description,
                "steps": journey_steps,
            })

    return {
        "test_run_id": test_id,
        "status": test_run.status.value,
        "total_steps": len(all_steps),
        "failed_steps_count": len(failed_steps),
        "failures": failed_steps,
        "all_steps": all_steps,
        "journeys_context": journeys_context,
        "error_summary": test_run.error_message,
        "screenshot_dir": str(test_run.screenshot_dir) if hasattr(test_run, 'screenshot_dir') else None,
    }


@router.get("/{test_id}/export")
async def export_test_results(
    test_id: str,
    format: str = "json",
    db: Session = Depends(get_db),
):
    """
    Export test results as JSON.

    Story 3.4: Export Results as JSON
    - JSON includes journey names, status, duration, timestamps
    - JSON includes failure details for failed tests
    - JSON includes screenshot URLs
    - Returns downloadable file
    """
    import json
    from fastapi.responses import Response

    # Verify test run exists
    try:
        test_id_uuid = uuid.UUID(test_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid test ID format"
        )

    test_run = db.query(TestRun).filter(TestRun.id == test_id_uuid).first()
    if not test_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test run with ID '{test_id}' not found"
        )

    # Build export data
    export_data = {
        "test_run_id": str(test_run.id),
        "project_id": str(test_run.project_id),
        "spec_id": str(test_run.spec_id) if test_run.spec_id else None,
        "status": test_run.status.value,
        "created_at": test_run.created_at.isoformat(),
        "completed_at": test_run.completed_at.isoformat() if test_run.completed_at else None,
        "duration_seconds": test_run.duration_seconds,
        "base_url": test_run.base_url,
        "headless": test_run.headless,
        "max_retries": test_run.max_retries,
        "triggered_by": test_run.triggered_by,
        "journeys": [],
        "step_results": [],
        "logs": [],
    }

    # Add journey results
    if test_run.spec:
        for journey in test_run.spec.journeys:
            journey_data = {
                "journey_id": str(journey.id),
                "name": journey.name,
                "description": journey.description,
                "status": journey.status.value,
                "priority": journey.priority,
                "steps": [
                    {
                        "step_id": str(step.id),
                        "step_number": step.step_number,
                        "description": step.description,
                        "action": step.action,
                        "target": step.target,
                        "value": step.value,
                    }
                    for step in sorted(journey.steps, key=lambda s: s.step_number)
                ],
            }
            export_data["journeys"].append(journey_data)

    # Add step results with screenshots
    for step_result in test_run.step_results:
        step_data = {
            "step_id": str(step_result.step_id),
            "step_number": step_result.step.step_number,
            "description": step_result.step.description,
            "status": step_result.status,
            "duration_seconds": step_result.duration_seconds,
            "error_message": step_result.error_message,
            "screenshot_path": step_result.screenshot_path,
            "retry_count": step_result.retry_count,  # Story 2.8
            "flaky": step_result.flaky,  # Story 2.8
        }
        export_data["step_results"].append(step_data)

    # Add logs if available
    from .logging import get_test_logger
    try:
        test_logger = get_test_logger(test_id, db)
        export_data["logs"] = [log.__dict__ for log in test_logger.logs]
    except Exception:
        pass

    # Return as downloadable JSON file
    json_content = json.dumps(export_data, indent=2, default=str)
    filename = f"test_results_{test_id}_{test_run.created_at.strftime('%Y%m%d_%H%M%S')}.json"

    return Response(
        content=json_content,
        media_type="application/json",
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )


@router.get("/")
async def list_tests(
    project_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """List test runs with optional filtering."""
    query = db.query(TestRun)

    # Handle project_id filter - skip if undefined, empty, or invalid
    if project_id and project_id != "undefined" and project_id.strip():
        try:
            project_id_uuid = uuid.UUID(project_id)
            query = query.filter(TestRun.project_id == project_id_uuid)
        except ValueError:
            # Skip invalid project_id instead of erroring
            pass

    # Handle status filter - skip if undefined, empty, or invalid
    if status and status != "undefined" and status.strip():
        try:
            status_enum = TestRunStatus(status)
            query = query.filter(TestRun.status == status_enum)
        except ValueError:
            # Skip invalid status instead of erroring
            pass

    total = query.count()
    test_runs = query.order_by(TestRun.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "tests": [
            {
                "test_run_id": str(tr.id),
                "project_id": str(tr.project_id),
                "status": tr.status.value,
                "created_at": tr.created_at,
                "completed_at": tr.completed_at,
                "duration_seconds": tr.duration_seconds,
            }
            for tr in test_runs
        ],
    }


# Background task helper
async def _run_test_and_notify(
    test_run_id: str,
    base_url: str,
    headless: bool,
    callback_url: Optional[str],
):
    """
    Background task to run the test and optionally send callback.

    This runs in a separate thread/context to avoid blocking the API response.
    """
    from ..database import get_db
    import httpx

    # Get a new DB session for this thread
    db_gen = get_db()
    db = next(db_gen)

    try:
        # Execute the test
        result = await execute_test_run(
            test_run_id=test_run_id,
            db=db,
            base_url=base_url,
            headless=headless,
        )

        # Send callback if provided
        if callback_url:
            async with httpx.AsyncClient() as client:
                callback_payload = {
                    "test_run_id": test_run_id,
                    "status": result.get('status', 'unknown'),
                    "journeys_passed": result.get('journeys_passed', 0),
                    "journeys_failed": result.get('journeys_failed', 0),
                    "total_journeys": result.get('total_journeys', 0),
                    "duration_seconds": result.get('duration_seconds', 0),
                }
                try:
                    await client.post(callback_url, json=callback_payload, timeout=10)
                except Exception as e:
                    # Log callback failure but don't fail the test
                    print(f"Failed to send callback: {e}")

    except Exception as e:
        # Update test run with error
        test_run = db.query(TestRun).filter(TestRun.id == uuid.UUID(test_run_id)).first()
        if test_run:
            test_run.status = TestRunStatus.FAILED
            test_run.error_message = str(e)
            test_run.completed_at = datetime.utcnow()
            db.commit()

    finally:
        db.close()
