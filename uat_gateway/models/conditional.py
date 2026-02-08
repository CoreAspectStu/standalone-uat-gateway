"""
Conditional Journey Testing Models (Epic 5)

Models for test scenarios, conditional branches, and test data management.
"""

from typing import Optional
from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Enum as SQLEnum, Integer, JSON, Boolean, Float
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
import enum

from ..models import Base


class ScenarioStatus(str, enum.Enum):
    """Status of a test scenario."""
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class ConditionalBranch(Base):
    """A conditional branch within a journey.

    Defines alternate execution paths based on test data or runtime state.
    Example: "if amount > 50000 then require_manager_approval"
    """

    __tablename__ = "conditional_branches"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    journey_id = Column(UUID(as_uuid=True), ForeignKey("journeys.id", ondelete="CASCADE"), nullable=False, index=True)

    # Branch definition
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    condition = Column(Text, nullable=False)  # JavaScript-like condition expression
    priority = Column(Integer, default=0)  # Higher priority branches checked first

    # Target configuration - what changes when this branch is taken
    target_steps = Column(JSON, nullable=True)  # Steps to add/modify
    skip_steps = Column(JSON, nullable=True)  # Step numbers to skip
    override_data = Column(JSON, nullable=True)  # Test data overrides

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    journey = relationship("Journey", back_populates="conditional_branches")

    def __repr__(self):
        return f"<ConditionalBranch(id={str(self.id)[:8]}, name='{self.name}')>"


class TestScenario(Base):
    """A generated test scenario from conditional journeys.

    Represents one specific execution path through a conditional journey,
    with specific test data and expected results.
    """

    __tablename__ = "test_scenarios"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    journey_id = Column(UUID(as_uuid=True), ForeignKey("journeys.id", ondelete="CASCADE"), nullable=True, index=True)

    # Scenario definition
    name = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(SQLEnum(ScenarioStatus), nullable=False, default=ScenarioStatus.ACTIVE)

    # Configuration
    branch_combinations = Column(JSON, nullable=False)  # List of branch names taken
    test_data = Column(JSON, nullable=True)  # Test data for this scenario

    # Execution tracking
    last_run_id = Column(UUID(as_uuid=True), ForeignKey("test_runs.id"), nullable=True)
    last_run_status = Column(String(50), nullable=True)  # completed, failed, etc
    last_run_at = Column(DateTime, nullable=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project")
    journey = relationship("Journey")
    last_run = relationship("TestRun", foreign_keys=[last_run_id])

    def __repr__(self):
        return f"<TestScenario(id={str(self.id)[:8]}, name='{self.name}')>"


class TestDataSet(Base):
    """A reusable test data set.

    Contains named test data values that can be referenced across multiple scenarios.
    Supports variable interpolation for dynamic values.
    """

    __tablename__ = "test_data_sets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    # Data set definition
    name = Column(String(255), nullable=False, unique=True)  # Unique within project
    description = Column(Text, nullable=True)
    version = Column(String(50), nullable=True)  # v1, v2, etc.
    data = Column(JSON, nullable=False)  # Dict of key-value pairs

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project")

    def __repr__(self):
        return f"<TestDataSet(id={str(self.id)[:8]}, name='{self.name}', version='{self.version or 'latest'}')>"


class ScenarioTestRun(Base):
    """Links a test run to the scenario it executed.

    Tracks which scenario was executed and the results.
    """

    __tablename__ = "scenario_test_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    scenario_id = Column(UUID(as_uuid=True), ForeignKey("test_scenarios.id", ondelete="CASCADE"), nullable=False, index=True)
    test_run_id = Column(UUID(as_uuid=True), ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=False, index=True)

    # Execution results
    status = Column(String(50), nullable=False)  # completed, failed, skipped
    duration_seconds = Column(Float, nullable=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    scenario = relationship("TestScenario")
    test_run = relationship("TestRun")

    def __repr__(self):
        return f"<ScenarioTestRun(scenario={str(self.scenario_id)[:8]}, test_run={str(self.test_run_id)[:8]})>"
