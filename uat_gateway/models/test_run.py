"""TestRun Model - Represents a test execution (one or more journeys)."""

from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Enum as SQLEnum, Float, JSON, Integer, Boolean
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
import enum

from ..models import Base


class TestRunStatus(str, enum.Enum):
    """Status of a test run."""
    QUEUED = "queued"          # Test is queued for execution
    RUNNING = "running"         # Test is currently running
    COMPLETED = "completed"     # Test completed successfully (all journeys passed)
    FAILED = "failed"           # Test failed (at least one journey failed)
    STOPPED = "stopped"         # Test was stopped by user


class TestRun(Base):
    """A single execution of one or more journey tests.

    Captures results, screenshots, and performance metrics.
    Can run all journeys in a spec or specific journeys.
    """

    __tablename__ = "test_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    spec_id = Column(UUID(as_uuid=True), ForeignKey("specs.id", ondelete="CASCADE"), nullable=True, index=True)

    # Execution info
    status = Column(SQLEnum(TestRunStatus), nullable=False, default=TestRunStatus.QUEUED)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    duration_seconds = Column(Float, nullable=True)

    # Progress tracking
    steps_completed = Column(Integer, default=0, nullable=False)
    current_step_description = Column(String(500), nullable=True)

    # Results
    error_message = Column(Text, nullable=True)
    error_stack = Column(Text, nullable=True)

    # Environment
    base_url = Column(String(500), nullable=True)
    headless = Column(Boolean, default=True, nullable=False)

    # Browser info
    browser = Column(String(50), default="chromium", nullable=True)  # chromium, firefox, webkit
    viewport = Column(String(50), default="1920x1080", nullable=True)

    # Artifacts (Story 2.5 - Screenshot on Failure)
    screenshots = Column(JSON, nullable=True)  # List of screenshot paths
    video_path = Column(Text, nullable=True)  # Path to video recording (Story 2.6)
    trace_path = Column(Text, nullable=True)  # Path to Playwright trace

    # Retry tracking (Story 2.8)
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=0, nullable=False)

    # Metadata
    triggered_by = Column(String(100), default="manual", nullable=True)  # CI/CD, manual, scheduled, api
    callback_url = Column(String(500), nullable=True)  # Webhook for completion notification

    # Relationships
    project = relationship("Project", back_populates="test_runs")
    spec = relationship("Spec", back_populates="test_runs")
    step_results = relationship("StepResult", back_populates="test_run", cascade="all, delete-orphan")

    @property
    def is_running(self) -> bool:
        return self.status == TestRunStatus.RUNNING

    @property
    def is_complete(self) -> bool:
        return self.status in (TestRunStatus.COMPLETED, TestRunStatus.FAILED, TestRunStatus.STOPPED)

    @property
    def journeys_passed(self) -> int:
        """Count of journeys that passed."""
        # TODO: Implement when journey results are tracked
        return 0

    @property
    def journeys_failed(self) -> int:
        """Count of journeys that failed."""
        # TODO: Implement when journey results are tracked
        return 0

    def __repr__(self):
        return f"<TestRun(id={self.id}, status={self.status.value}, project_id={self.project_id})>"


class StepResult(Base):
    """Results for a single step execution within a test run.

    Tracks status, timing, screenshots, and errors for each step.
    """

    __tablename__ = "step_results"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    test_run_id = Column(UUID(as_uuid=True), ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    step_id = Column(UUID(as_uuid=True), ForeignKey("steps.id", ondelete="CASCADE"), nullable=False, index=True)

    # Execution info
    status = Column(String(20), nullable=False)  # passed, failed, skipped
    duration_seconds = Column(Float, nullable=False)

    # Retry tracking (Story 2.8)
    retry_count = Column(Integer, default=0, nullable=False)  # Number of retries attempted
    flaky = Column(Boolean, default=False, nullable=False)  # True if passed after retry

    # Results
    error_message = Column(Text, nullable=True)
    error_stack = Column(Text, nullable=True)

    # Artifacts
    screenshot_path = Column(String(500), nullable=True)  # Screenshot of failure

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    test_run = relationship("TestRun", back_populates="step_results")
    step = relationship("Step", back_populates="results")

    def __repr__(self):
        return f"<StepResult(id={self.id}, status={self.status}, step_id={self.step_id})>"
