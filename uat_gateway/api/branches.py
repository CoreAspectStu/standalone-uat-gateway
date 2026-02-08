"""
Conditional Branches API - Conditional Journey Testing (Epic 5)

API endpoints for managing conditional branches within journeys.
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ..models import get_db, ConditionalBranch, Journey


router = APIRouter(prefix="/api/branches", tags=["Branches"])


# Request/Response Models
class BranchCreate(BaseModel):
    """Request to create a conditional branch."""
    journey_id: str = Field(..., description="Journey to add branch to")
    name: str = Field(..., min_length=1, max_length=255, description="Branch name")
    description: Optional[str] = Field(None, description="Branch description")
    condition: str = Field(..., description="JavaScript-like condition expression")
    priority: int = Field(0, description="Priority (higher checked first)")
    target_steps: Optional[List[Dict[str, Any]]] = Field(None, description="Steps to add/modify")
    skip_steps: Optional[List[int]] = Field(None, description="Step numbers to skip")
    override_data: Optional[Dict[str, Any]] = Field(None, description="Test data overrides")


class BranchUpdate(BaseModel):
    """Request to update a conditional branch."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    condition: Optional[str] = None
    priority: Optional[int] = None
    target_steps: Optional[List[Dict[str, Any]]] = None
    skip_steps: Optional[List[int]] = None
    override_data: Optional[Dict[str, Any]] = None


class BranchResponse(BaseModel):
    """Response with branch details."""
    id: str
    journey_id: str
    name: str
    description: Optional[str]
    condition: str
    priority: int
    target_steps: Optional[List[Dict[str, Any]]]
    skip_steps: Optional[List[int]]
    override_data: Optional[Dict[str, Any]]
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class BranchEvaluateRequest(BaseModel):
    """Request to evaluate branch conditions."""
    context: Dict[str, Any] = Field(..., description="Runtime context for evaluation")


class BranchEvaluateResponse(BaseModel):
    """Response from branch evaluation."""
    active_branches: List[str] = Field(..., description="Names of active branches")


# Endpoints
@router.post("", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
def create_branch(
    branch: BranchCreate,
    db: Session = Depends(get_db)
) -> ConditionalBranch:
    """Create a new conditional branch."""
    # Verify journey exists
    journey = db.query(Journey).filter(Journey.id == branch.journey_id).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey {branch.journey_id} not found"
        )

    db_branch = ConditionalBranch(**branch.model_dump())
    db.add(db_branch)
    db.commit()
    db.refresh(db_branch)
    return db_branch


@router.get("", response_model=List[BranchResponse])
def list_branches(
    journey_id: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
) -> List[ConditionalBranch]:
    """List conditional branches with optional filtering."""
    query = db.query(ConditionalBranch)

    if journey_id:
        query = query.filter(ConditionalBranch.journey_id == journey_id)

    return query.order_by(ConditionalBranch.priority.desc()).offset(skip).limit(limit).all()


@router.get("/{branch_id}", response_model=BranchResponse)
def get_branch(
    branch_id: str,
    db: Session = Depends(get_db)
) -> ConditionalBranch:
    """Get details of a specific branch."""
    branch = db.query(ConditionalBranch).filter(ConditionalBranch.id == branch_id).first()
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch {branch_id} not found"
        )
    return branch


@router.put("/{branch_id}", response_model=BranchResponse)
def update_branch(
    branch_id: str,
    updates: BranchUpdate,
    db: Session = Depends(get_db)
) -> ConditionalBranch:
    """Update a conditional branch."""
    branch = db.query(ConditionalBranch).filter(ConditionalBranch.id == branch_id).first()
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch {branch_id} not found"
        )

    for field, value in updates.model_dump(exclude_unset=True).items():
        setattr(branch, field, value)

    db.commit()
    db.refresh(branch)
    return branch


@router.delete("/{branch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_branch(
    branch_id: str,
    db: Session = Depends(get_db)
) -> None:
    """Delete a conditional branch."""
    branch = db.query(ConditionalBranch).filter(ConditionalBranch.id == branch_id).first()
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch {branch_id} not found"
        )

    db.delete(branch)
    db.commit()


@router.get("/journeys/{journey_id}/branches", response_model=List[BranchResponse])
def list_journey_branches(
    journey_id: str,
    db: Session = Depends(get_db)
) -> List[ConditionalBranch]:
    """List all branches for a specific journey."""
    journey = db.query(Journey).filter(Journey.id == journey_id).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey {journey_id} not found"
        )

    branches = (
        db.query(ConditionalBranch)
        .filter(ConditionalBranch.journey_id == journey_id)
        .order_by(ConditionalBranch.priority.desc())
        .all()
    )
    return branches


@router.post("/journeys/{journey_id}/evaluate", response_model=BranchEvaluateResponse)
def evaluate_branches(
    journey_id: str,
    request: BranchEvaluateRequest,
    db: Session = Depends(get_db)
) -> BranchEvaluateResponse:
    """Evaluate all branch conditions for a journey.

    Returns which branches would be active given the runtime context.
    """
    journey = db.query(Journey).filter(Journey.id == journey_id).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey {journey_id} not found"
        )

    from ..scenario_generator import evaluate_branch_at_runtime
    active_branches = evaluate_branch_at_runtime(db, journey_id, request.context)

    return BranchEvaluateResponse(active_branches=active_branches)
