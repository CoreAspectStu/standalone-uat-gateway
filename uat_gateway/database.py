"""
UAT Gateway Database Module

SQLAlchemy database setup with connection management.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import SQLAlchemyError
from .config import settings

# Create database engine
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
    echo=settings.debug,
)

# Create Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """
    Initialize the database.

    Creates all tables if they don't exist.
    This is called on application startup.
    """
    from .models import Base
    Base.metadata.create_all(bind=engine)


def get_db() -> Session:
    """
    Get a database session for dependency injection.

    Yields:
        Database session

    Example:
        @app.get("/api/projects")
        def list_projects(db: Session = Depends(get_db)):
            return db.query(Project).all()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_session() -> Session:
    """
    Get a database session for direct usage.

    This is a context manager that ensures proper cleanup.

    Example:
        with get_session() as db:
            result = db.execute("SELECT 1")
    """
    return SessionLocal()
