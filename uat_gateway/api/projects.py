"""
UAT Gateway Projects API

CRUD endpoints for managing test projects.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
from datetime import datetime
import uuid

from ..database import get_db
from ..models import Project, Spec, Journey, TestRun

router = APIRouter(prefix="/api/projects", tags=["Projects"])


# Schemas
class ProjectCreate(BaseModel):
    """Schema for creating a project."""

    name: str = Field(..., min_length=1, max_length=255, description="Project name")
    description: Optional[str] = Field(None, description="Project description")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v):
        """Validate project name is not empty after stripping whitespace."""
        if not v or not v.strip():
            raise ValueError("Project name cannot be empty")
        return v.strip()


class ProjectResponse(BaseModel):
    """Schema for project response."""

    id: str
    name: str
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    spec_count: int = 0
    test_run_count: int = 0

    model_config = {"from_attributes": True}


class ProjectListResponse(BaseModel):
    """Schema for project list response."""

    projects: List[ProjectResponse]
    total: int
    page: int = 1
    per_page: int = 50


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    """
    Create a new project.

    Creates a new test project with the given name and description.
    Returns the created project with its generated ID.
    """
    # Check if project with same name exists
    existing = db.query(Project).filter(Project.name == project.name).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Project with name '{project.name}' already exists"
        )

    # Create new project
    new_project = Project(
        name=project.name,
        description=project.description,
    )

    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    return ProjectResponse(
        id=str(new_project.id),
        name=new_project.name,
        description=new_project.description,
        created_at=new_project.created_at,
        updated_at=new_project.updated_at,
    )


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    page: int = 1,
    per_page: int = 50,
    db: Session = Depends(get_db),
):
    """
    List all projects.

    Returns a paginated list of all projects, ordered by creation date (newest first).
    """
    # Validate pagination parameters
    if page < 1:
        page = 1
    if per_page < 1 or per_page > 100:
        per_page = 50

    # Get total count
    total = db.query(Project).count()

    # Get projects with pagination
    offset = (page - 1) * per_page
    projects = (
        db.query(Project)
        .order_by(Project.created_at.desc())
        .offset(offset)
        .limit(per_page)
        .all()
    )

    # Build response with counts
    project_responses = []
    for project in projects:
        # Count related objects
        spec_count = db.query(Spec).filter(Spec.project_id == project.id).count()
        test_run_count = db.query(TestRun).filter(TestRun.project_id == project.id).count()

        project_responses.append(
            ProjectResponse(
                id=str(project.id),
                name=project.name,
                description=project.description,
                created_at=project.created_at,
                updated_at=project.updated_at,
                spec_count=spec_count,
                test_run_count=test_run_count,
            )
        )

    return ProjectListResponse(
        projects=project_responses,
        total=total,
        page=page,
        per_page=per_page,
    )


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str, db: Session = Depends(get_db)):
    """
    Get a project by ID.

    Returns detailed information about a specific project.
    """
    try:
        project_id_uuid = uuid.UUID(project_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID format"
        )

    project = db.query(Project).filter(Project.id == project_id_uuid).first()

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    # Count related objects
    spec_count = db.query(Spec).filter(Spec.project_id == project.id).count()
    test_run_count = db.query(TestRun).filter(TestRun.project_id == project.id).count()

    return ProjectResponse(
        id=str(project.id),
        name=project.name,
        description=project.description,
        created_at=project.created_at,
        updated_at=project.updated_at,
        spec_count=spec_count,
        test_run_count=test_run_count,
    )


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: str, db: Session = Depends(get_db)):
    """
    Delete a project by ID.

    Deletes a project and all its associated data (specs, journeys, test runs).
    """
    try:
        project_id_uuid = uuid.UUID(project_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID format"
        )

    project = db.query(Project).filter(Project.id == project_id_uuid).first()

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    db.delete(project)
    db.commit()

    return None
