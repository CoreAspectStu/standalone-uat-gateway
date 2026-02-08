"""Tests for database models."""

from datetime import datetime
from uat_gateway.models import (
    Base, Project, Spec, SpecFormat, Journey, JourneyStatus,
    TestRun, TestRunStatus
)


def test_project_creation():
    """Test creating a project."""
    import uuid
    test_id = uuid.uuid4()

    project = Project(id=test_id, name="Test Project", description="A test project")
    assert project.name == "Test Project"
    assert project.description == "A test project"
    assert project.id == test_id  # UUID is set when provided

    # Test that UUID defaults to callable
    project2 = Project(name="Another Project")
    assert project2.name == "Another Project"
    # Note: UUID is not generated until flush, but we can verify it's a UUID column type


def test_spec_creation():
    """Test creating a spec."""
    spec = Spec(
        name="test_spec.md",
        format=SpecFormat.MARKDOWN,
        content="# Test Spec\n\nThis is a test.",
    )
    assert spec.name == "test_spec.md"
    assert spec.format == SpecFormat.MARKDOWN
    assert spec.content.startswith("# Test Spec")


def test_journey_creation():
    """Test creating a journey."""
    journey = Journey(
        name="Login Journey",
        status=JourneyStatus.ACTIVE,
    )
    assert journey.name == "Login Journey"
    assert journey.status == JourneyStatus.ACTIVE
    # steps is a relationship, not a constructor argument


def test_test_run_creation():
    """Test creating a test run."""
    test_run = TestRun(
        project_id="some-uuid",
        status=TestRunStatus.QUEUED,
        browser="chromium",
        viewport="1920x1080",
    )
    assert test_run.status == TestRunStatus.QUEUED
    assert test_run.browser == "chromium"
    assert test_run.is_running is False
    assert test_run.is_complete is False


def test_spec_format_enum():
    """Test SpecFormat enum values."""
    assert SpecFormat.MARKDOWN.value == "markdown"
    assert SpecFormat.XML.value == "xml"
    assert SpecFormat.YAML.value == "yaml"


def test_journey_status_enum():
    """Test JourneyStatus enum values."""
    assert JourneyStatus.ACTIVE.value == "active"
    assert JourneyStatus.ARCHIVED.value == "archived"
    assert JourneyStatus.DRAFT.value == "draft"


def test_test_run_status_enum():
    """Test TestRunStatus enum values."""
    assert TestRunStatus.QUEUED.value == "queued"
    assert TestRunStatus.RUNNING.value == "running"
    assert TestRunStatus.COMPLETED.value == "completed"
    assert TestRunStatus.FAILED.value == "failed"
    assert TestRunStatus.STOPPED.value == "stopped"
