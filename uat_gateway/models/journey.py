"""Journey Model - Represents a user journey test."""

from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Enum as SQLEnum, Integer, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
import enum

from ..models import Base


class JourneyStatus(str, enum.Enum):
    """Status of a journey."""
    ACTIVE = "active"
    ARCHIVED = "archived"
    DRAFT = "draft"


class Journey(Base):
    """A user journey test case.

    Journeys define multi-step user flows through an application.
    They can have conditional branches based on runtime state.
    """

    __tablename__ = "journeys"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    spec_id = Column(UUID(as_uuid=True), ForeignKey("specs.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)

    # Conditional branches (for Epic 5 - Conditional Journey Testing)
    branches = Column(JSON, nullable=True)  # Conditional branches

    # Metadata
    status = Column(SQLEnum(JourneyStatus), nullable=False, default=JourneyStatus.ACTIVE)
    priority = Column(Integer, default=0)  # Higher priority runs first

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    spec = relationship("Spec", back_populates="journeys")
    steps = relationship("Step", back_populates="journey", cascade="all, delete-orphan", order_by="Step.step_number")
    conditional_branches = relationship("ConditionalBranch", back_populates="journey", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Journey(id={self.id}, name='{self.name}', status={self.status.value})>"
