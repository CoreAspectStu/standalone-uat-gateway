"""
UAT Gateway Journeys API

Endpoints for managing test journeys (Story 3.6).
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import uuid

from ..database import get_db
from ..models import Project, Spec, Journey, Step

router = APIRouter(prefix="/api/journeys", tags=["Journeys"])


# Schemas
class JourneyCreateRequest(BaseModel):
    """Request schema for creating a journey."""
    spec_id: str
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    priority: int = Field(default=0, ge=0, le=100)
    status: str = Field(default="active", pattern="^(active|draft|archived)$")


class JourneyUpdateRequest(BaseModel):
    """Request schema for updating a journey."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    priority: Optional[int] = Field(None, ge=0, le=100)
    status: Optional[str] = Field(None, pattern="^(active|draft|archived)$")


class StepCreateRequest(BaseModel):
    """Request schema for creating a step."""
    step_number: int = Field(..., ge=1)
    description: str = Field(..., max_length=500)
    action: str = Field(..., description="Action to perform (goto, fill, click, etc.)")
    target: Optional[str] = Field(None, description="CSS selector, URL, etc.")
    value: Optional[str] = Field(None, description="Value to fill or assert")
    timeout: Optional[int] = Field(5000, ge=100, description="Timeout in milliseconds")


class JourneyResponse(BaseModel):
    """Response schema for journey details."""
    id: str
    spec_id: str
    name: str
    description: Optional[str] = None
    status: str
    priority: int
    steps_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class StepResponse(BaseModel):
    """Response schema for step details."""
    id: str
    journey_id: str
    step_number: int
    description: str
    action: str
    target: Optional[str] = None
    value: Optional[str] = None
    timeout: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class JourneyListResponse(BaseModel):
    """Response schema for journey list."""
    journeys: List[JourneyResponse]
    total: int


@router.post("", response_model=JourneyResponse, status_code=status.HTTP_201_CREATED)
async def create_journey(request: JourneyCreateRequest, db: Session = Depends(get_db)):
    """
    Create a new test journey.

    Story 3.6: Manage Test Journeys
    """
    # Verify spec exists
    try:
        spec_id_uuid = uuid.UUID(request.spec_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid spec ID format"
        )

    spec = db.query(Spec).filter(Spec.id == spec_id_uuid).first()
    if not spec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spec with ID '{request.spec_id}' not found"
        )

    # Create journey
    journey = Journey(
        spec_id=spec_id_uuid,
        name=request.name,
        description=request.description,
        priority=request.priority,
        status=request.status,
    )
    db.add(journey)
    db.commit()
    db.refresh(journey)

    return JourneyResponse(
        id=str(journey.id),
        spec_id=str(journey.spec_id),
        name=journey.name,
        description=journey.description,
        status=journey.status.value,
        priority=journey.priority,
        steps_count=0,
        created_at=journey.created_at,
        updated_at=journey.updated_at,
    )


@router.get("", response_model=JourneyListResponse)
async def list_journeys(
    spec_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """List all journeys with optional filtering."""
    query = db.query(Journey)

    if spec_id:
        try:
            spec_id_uuid = uuid.UUID(spec_id)
            query = query.filter(Journey.spec_id == spec_id_uuid)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid spec ID format"
            )

    if status:
        if status not in ["active", "draft", "archived"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid status. Must be: active, draft, or archived"
            )
        query = query.filter(Journey.status == status)

    total = query.count()
    journeys = query.order_by(Journey.priority.desc(), Journey.created_at.desc()).offset(offset).limit(limit).all()

    journey_responses = []
    for journey in journeys:
        steps_count = len(journey.steps) if journey.steps else 0
        journey_responses.append(JourneyResponse(
            id=str(journey.id),
            spec_id=str(journey.spec_id),
            name=journey.name,
            description=journey.description,
            status=journey.status.value,
            priority=journey.priority,
            steps_count=steps_count,
            created_at=journey.created_at,
            updated_at=journey.updated_at,
        ))

    return JourneyListResponse(journeys=journey_responses, total=total)


@router.get("/{journey_id}", response_model=JourneyResponse)
async def get_journey(journey_id: str, db: Session = Depends(get_db)):
    """Get a specific journey with its steps."""
    try:
        journey_id_uuid = uuid.UUID(journey_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid journey ID format"
        )

    journey = db.query(Journey).filter(Journey.id == journey_id_uuid).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey with ID '{journey_id}' not found"
        )

    steps_count = len(journey.steps) if journey.steps else 0

    return JourneyResponse(
        id=str(journey.id),
        spec_id=str(journey.spec_id),
        name=journey.name,
        description=journey.description,
        status=journey.status.value,
        priority=journey.priority,
        steps_count=steps_count,
        created_at=journey.created_at,
        updated_at=journey.updated_at,
    )


@router.put("/{journey_id}", response_model=JourneyResponse)
async def update_journey(
    journey_id: str,
    request: JourneyUpdateRequest,
    db: Session = Depends(get_db),
):
    """Update a journey."""
    try:
        journey_id_uuid = uuid.UUID(journey_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid journey ID format"
        )

    journey = db.query(Journey).filter(Journey.id == journey_id_uuid).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey with ID '{journey_id}' not found"
        )

    # Update fields that were provided
    if request.name is not None:
        journey.name = request.name
    if request.description is not None:
        journey.description = request.description
    if request.priority is not None:
        journey.priority = request.priority
    if request.status is not None:
        journey.status = request.status

    journey.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(journey)

    steps_count = len(journey.steps) if journey.steps else 0

    return JourneyResponse(
        id=str(journey.id),
        spec_id=str(journey.spec_id),
        name=journey.name,
        description=journey.description,
        status=journey.status.value,
        priority=journey.priority,
        steps_count=steps_count,
        created_at=journey.created_at,
        updated_at=journey.updated_at,
    )


@router.delete("/{journey_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_journey(journey_id: str, db: Session = Depends(get_db)):
    """Delete a journey and all its steps."""
    try:
        journey_id_uuid = uuid.UUID(journey_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid journey ID format"
        )

    journey = db.query(Journey).filter(Journey.id == journey_id_uuid).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey with ID '{journey_id}' not found"
        )

    db.delete(journey)
    db.commit()

    return None


# Steps sub-endpoints
@router.get("/{journey_id}/steps", response_model=List[StepResponse])
async def list_journey_steps(journey_id: str, db: Session = Depends(get_db)):
    """List all steps for a journey."""
    try:
        journey_id_uuid = uuid.UUID(journey_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid journey ID format"
        )

    journey = db.query(Journey).filter(Journey.id == journey_id_uuid).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey with ID '{journey_id}' not found"
        )

    steps = journey.steps if journey.steps else []

    return [
        StepResponse(
            id=str(step.id),
            journey_id=str(step.journey_id),
            step_number=step.step_number,
            description=step.description,
            action=step.action,
            target=step.target,
            value=step.value,
            timeout=step.timeout,
            created_at=step.created_at,
            updated_at=step.updated_at,
        )
        for step in sorted(steps, key=lambda s: s.step_number)
    ]


@router.post("/{journey_id}/steps", response_model=StepResponse, status_code=status.HTTP_201_CREATED)
async def create_step(
    journey_id: str,
    request: StepCreateRequest,
    db: Session = Depends(get_db),
):
    """Add a step to a journey."""
    try:
        journey_id_uuid = uuid.UUID(journey_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid journey ID format"
        )

    journey = db.query(Journey).filter(Journey.id == journey_id_uuid).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey with ID '{journey_id}' not found"
        )

    step = Step(
        journey_id=journey_id_uuid,
        step_number=request.step_number,
        description=request.description,
        action=request.action,
        target=request.target,
        value=request.value,
        timeout=request.timeout,
    )
    db.add(step)
    db.commit()
    db.refresh(step)

    return StepResponse(
        id=str(step.id),
        journey_id=str(step.journey_id),
        step_number=step.step_number,
        description=step.description,
        action=step.action,
        target=step.target,
        value=step.value,
        timeout=step.timeout,
        created_at=step.created_at,
        updated_at=step.updated_at,
    )
