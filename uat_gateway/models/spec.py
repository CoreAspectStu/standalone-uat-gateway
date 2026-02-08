"""Spec Model - Represents an uploaded spec file."""

from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
import enum

from ..models import Base


class SpecFormat(str, enum.Enum):
    """Supported spec file formats."""
    MARKDOWN = "markdown"
    XML = "xml"
    YAML = "yaml"


class Spec(Base):
    """A spec file uploaded to a project.

    Specs define test cases, user journeys, and expected behaviors.
    They can be in Markdown, XML, or YAML format.
    """

    __tablename__ = "specs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    format = Column(SQLEnum(SpecFormat), nullable=False, default=SpecFormat.MARKDOWN)
    content = Column(Text, nullable=False)  # Original file content
    parsed_data = Column(Text, nullable=True)  # JSON string of parsed structure
    version = Column(String(50), nullable=True)  # Optional version tracking
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project", back_populates="specs")
    journeys = relationship("Journey", back_populates="spec", cascade="all, delete-orphan")
    test_runs = relationship("TestRun", back_populates="spec", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Spec(id={self.id}, name='{self.name}', format={self.format.value})>"
