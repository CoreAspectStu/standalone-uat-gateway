"""Step Model - Represents a single step in a journey."""

from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Enum as SQLEnum, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
import enum

from ..models import Base


class StepAction(str, enum.Enum):
    """Supported step actions."""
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


class Step(Base):
    """A single step within a journey test.

    Steps define individual actions like navigating, clicking, filling forms,
    and asserting conditions. Each step can have multiple expected outcomes.
    """

    __tablename__ = "steps"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    journey_id = Column(UUID(as_uuid=True), ForeignKey("journeys.id", ondelete="CASCADE"), nullable=False, index=True)

    # Step definition
    step_number = Column(Integer, nullable=False)  # Order within journey
    description = Column(String(500), nullable=False)
    action = Column(String(50), nullable=False)  # StepAction enum value
    target = Column(String(500), nullable=True)  # CSS selector, URL, etc.
    value = Column(Text, nullable=True)  # Value to fill, text to assert, etc.
    timeout = Column(Integer, default=5000)  # Timeout in milliseconds

    # Expected outcomes
    expected_result = Column(String(500), nullable=True)  # What we expect to see
    expected_text = Column(Text, nullable=True)  # Expected text content

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    journey = relationship("Journey", back_populates="steps")
    results = relationship("StepResult", back_populates="step", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Step(id={self.id}, number={self.step_number}, action='{self.action}', target='{self.target}')>"
