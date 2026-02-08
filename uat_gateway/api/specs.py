"""
UAT Gateway Specs API

Endpoints for uploading and managing spec files.
"""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import uuid

from ..database import get_db
from ..models import Project, Spec, Journey, Step, ConditionalBranch
from ..parsers import SpecParserFactory, ValidationResult

router = APIRouter(prefix="/api/projects", tags=["Specs"])


# Schemas
class SpecUploadResponse(BaseModel):
    """Response schema for spec upload."""
    spec_id: str
    project_id: str
    name: str
    format: str
    journeys_count: int
    is_valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    created_at: datetime


class SpecResponse(BaseModel):
    """Response schema for spec details."""
    id: str
    project_id: str
    name: str
    format: str
    created_at: datetime
    updated_at: datetime
    journeys_count: int = 0

    model_config = {"from_attributes": True}


class SpecListResponse(BaseModel):
    """Response schema for spec list."""
    specs: List[SpecResponse]
    total: int


class JourneyResponse(BaseModel):
    """Response schema for journey details."""
    id: str
    spec_id: str
    name: str
    description: Optional[str] = None
    status: str
    steps_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


@router.post("/{project_id}/specs", response_model=SpecUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_spec(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """
    Upload and validate a spec file.

    Supports markdown (.md), XML (.xml), and YAML (.yaml, .yml) formats.
    Automatically detects format and validates the spec structure.
    Creates Journey and Step records in the database.
    """
    # Verify project exists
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

    # Read file content
    content = (await file.read()).decode('utf-8')
    filename = file.filename

    # Parse and validate spec
    try:
        parsed = SpecParserFactory.parse(content, filename)
        validation = SpecParserFactory.validate(parsed)

        # Determine format
        format_type = parsed.format.value

        # Create spec record
        new_spec = Spec(
            project_id=project_id_uuid,
            name=filename or f"spec_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
            format=format_type,
            content=content,
        )

        db.add(new_spec)
        db.commit()
        db.refresh(new_spec)

        # Create Journey and Step records from parsed spec
        journeys_created = 0
        for journey_data in parsed.journeys:
            journey = Journey(
                spec_id=new_spec.id,
                name=journey_data.name,
                description=journey_data.description,
                status="active",
            )
            db.add(journey)
            db.flush()  # Get journey.id without committing

            # Create steps for this journey
            for step_num, step_data in enumerate(journey_data.steps, start=1):
                step = Step(
                    journey_id=journey.id,
                    step_number=step_num,
                    description=step_data.description or f"{step_data.action} {step_data.target or ''}",
                    action=step_data.action,
                    target=step_data.target,
                    value=step_data.value,
                )
                db.add(step)

            # Create conditional branches if present (Epic 5)
            if journey_data.branches:
                for branch_data in journey_data.branches:
                    branch = ConditionalBranch(
                        journey_id=journey.id,
                        name=branch_data.name,
                        description=branch_data.description,
                        condition=branch_data.condition,
                        priority=branch_data.priority,
                        target_steps=branch_data.target_steps,
                        skip_steps=branch_data.skip_steps,
                        override_data=branch_data.override_data,
                    )
                    db.add(branch)

            journeys_created += 1

        db.commit()

        return SpecUploadResponse(
            spec_id=str(new_spec.id),
            project_id=str(project_id_uuid),
            name=new_spec.name,
            format=format_type,
            journeys_count=journeys_created,
            is_valid=validation.is_valid,
            errors=[e.message for e in validation.errors],
            warnings=[w.message for w in validation.warnings],
            created_at=new_spec.created_at,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing spec: {str(e)}"
        )


@router.get("/{project_id}/specs", response_model=SpecListResponse)
async def list_specs(project_id: str, db: Session = Depends(get_db)):
    """
    List all spec files for a project.

    Returns all specs uploaded to the project with validation status.
    """
    # Verify project exists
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

    # Get specs for this project
    specs = (
        db.query(Spec)
        .filter(Spec.project_id == project_id_uuid)
        .order_by(Spec.created_at.desc())
        .all()
    )

    spec_responses = []
    for spec in specs:
        # Count journeys from database
        journeys_count = len(spec.journeys) if spec.journeys else 0

        spec_responses.append(
            SpecResponse(
                id=str(spec.id),
                project_id=str(spec.project_id),
                name=spec.name,
                format=spec.format.value,
                created_at=spec.created_at,
                updated_at=spec.updated_at,
                journeys_count=journeys_count,
            )
        )

    return SpecListResponse(
        specs=spec_responses,
        total=len(spec_responses)
    )


@router.get("/{project_id}/specs/{spec_id}", response_model=SpecResponse)
async def get_spec(project_id: str, spec_id: str, db: Session = Depends(get_db)):
    """
    Get a specific spec file.

    Returns details about a specific spec including its journeys.
    """
    # Verify IDs
    try:
        project_id_uuid = uuid.UUID(project_id)
        spec_id_uuid = uuid.UUID(spec_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid ID format"
        )

    spec = db.query(Spec).filter(
        Spec.id == spec_id_uuid,
        Spec.project_id == project_id_uuid
    ).first()

    if not spec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spec with ID '{spec_id}' not found in project '{project_id}'"
        )

    journeys_count = len(spec.journeys) if spec.journeys else 0

    return SpecResponse(
        id=str(spec.id),
        project_id=str(spec.project_id),
        name=spec.name,
        format=spec.format.value,
        created_at=spec.created_at,
        updated_at=spec.updated_at,
        journeys_count=journeys_count,
    )


@router.get("/{project_id}/specs/{spec_id}/journeys", response_model=List[JourneyResponse])
async def list_spec_journeys(project_id: str, spec_id: str, db: Session = Depends(get_db)):
    """
    List all journeys for a spec.

    Returns all journeys with step counts.
    """
    # Verify IDs
    try:
        project_id_uuid = uuid.UUID(project_id)
        spec_id_uuid = uuid.UUID(spec_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid ID format"
        )

    # Verify spec exists
    spec = db.query(Spec).filter(
        Spec.id == spec_id_uuid,
        Spec.project_id == project_id_uuid
    ).first()

    if not spec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spec with ID '{spec_id}' not found in project '{project_id}'"
        )

    journeys = spec.journeys if spec.journeys else []

    journey_responses = []
    for journey in journeys:
        steps_count = len(journey.steps) if journey.steps else 0
        journey_responses.append(JourneyResponse(
            id=str(journey.id),
            spec_id=str(journey.spec_id),
            name=journey.name,
            description=journey.description,
            status=journey.status.value,
            steps_count=steps_count,
            created_at=journey.created_at,
        ))

    return journey_responses
