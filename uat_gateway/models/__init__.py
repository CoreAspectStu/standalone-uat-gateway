"""
UAT Gateway Database Models

SQLAlchemy models for projects, specs, journeys, and test results.
"""

from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from ..config import settings

# Create engine and session factory
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for all models
Base = declarative_base()

# Import all models for proper ORM mapping
from .project import Project
from .spec import Spec, SpecFormat
from .journey import Journey, JourneyStatus
from .step import Step, StepAction
from .test_run import TestRun, TestRunStatus, StepResult
from .conditional import (
    ConditionalBranch,
    TestScenario,
    TestDataSet,
    ScenarioTestRun,
    ScenarioStatus,
)

__all__ = [
    "Base",
    "engine",
    "SessionLocal",
    "get_db",
    "Project",
    "Spec",
    "SpecFormat",
    "Journey",
    "JourneyStatus",
    "Step",
    "StepAction",
    "TestRun",
    "TestRunStatus",
    "StepResult",
    "ConditionalBranch",
    "TestScenario",
    "TestDataSet",
    "ScenarioTestRun",
    "ScenarioStatus",
]


def get_db():
    """
    Get database session for dependency injection.

    Usage in FastAPI:
        @app.get("/api/projects")
        def list_projects(db: Session = Depends(get_db)):
            return db.query(Project).all()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
