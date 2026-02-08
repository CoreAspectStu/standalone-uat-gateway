"""
Test Data Sets API - Conditional Journey Testing (Epic 5)

API endpoints for managing reusable test data sets.
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ..models import get_db, TestDataSet, Project


router = APIRouter(prefix="/api/test-data", tags=["Test Data"])


# Request/Response Models
class TestDataSetCreate(BaseModel):
    """Request to create a test data set."""
    project_id: str = Field(..., description="Project ID")
    name: str = Field(..., min_length=1, max_length=255, description="Data set name")
    description: Optional[str] = Field(None, description="Data set description")
    version: Optional[str] = Field(None, description="Version (e.g., v1, v2)")
    data: Dict[str, Any] = Field(..., description="Key-value pairs of test data")


class TestDataSetUpdate(BaseModel):
    """Request to update a test data set."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    version: Optional[str] = None
    data: Optional[Dict[str, Any]] = None


class TestDataSetResponse(BaseModel):
    """Response with test data set details."""
    id: str
    project_id: str
    name: str
    description: Optional[str]
    version: Optional[str]
    data: Dict[str, Any]
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class DataInterpolationRequest(BaseModel):
    """Request to interpolate variables into a template."""
    template: str = Field(..., description="Template string with {{variable}} placeholders")
    data_set_id: str = Field(..., description="Data set to use for interpolation")
    additional_context: Optional[Dict[str, Any]] = Field(None, description="Additional context variables")


class DataInterpolationResponse(BaseModel):
    """Response from data interpolation."""
    result: str = Field(..., description="Interpolated string")


# Endpoints
@router.post("", response_model=TestDataSetResponse, status_code=status.HTTP_201_CREATED)
def create_test_data_set(
    data_set: TestDataSetCreate,
    db: Session = Depends(get_db)
) -> TestDataSet:
    """Create a new test data set."""
    # Verify project exists
    project = db.query(Project).filter(Project.id == data_set.project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {data_set.project_id} not found"
        )

    # Check for unique name within project
    existing = db.query(TestDataSet).filter(
        TestDataSet.project_id == data_set.project_id,
        TestDataSet.name == data_set.name
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Test data set '{data_set.name}' already exists in this project"
        )

    db_data_set = TestDataSet(**data_set.model_dump())
    db.add(db_data_set)
    db.commit()
    db.refresh(db_data_set)
    return db_data_set


@router.get("", response_model=List[TestDataSetResponse])
def list_test_data_sets(
    project_id: Optional[str] = None,
    version: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
) -> List[TestDataSet]:
    """List test data sets with optional filtering."""
    query = db.query(TestDataSet)

    if project_id:
        query = query.filter(TestDataSet.project_id == project_id)
    if version:
        query = query.filter(TestDataSet.version == version)

    return query.offset(skip).limit(limit).all()


@router.get("/{data_set_id}", response_model=TestDataSetResponse)
def get_test_data_set(
    data_set_id: str,
    db: Session = Depends(get_db)
) -> TestDataSet:
    """Get details of a specific test data set."""
    data_set = db.query(TestDataSet).filter(TestDataSet.id == data_set_id).first()
    if not data_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test data set {data_set_id} not found"
        )
    return data_set


@router.put("/{data_set_id}", response_model=TestDataSetResponse)
def update_test_data_set(
    data_set_id: str,
    updates: TestDataSetUpdate,
    db: Session = Depends(get_db)
) -> TestDataSet:
    """Update a test data set."""
    data_set = db.query(TestDataSet).filter(TestDataSet.id == data_set_id).first()
    if not data_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test data set {data_set_id} not found"
        )

    # Check name uniqueness if changing name
    if updates.name and updates.name != data_set.name:
        existing = db.query(TestDataSet).filter(
            TestDataSet.project_id == data_set.project_id,
            TestDataSet.name == updates.name
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Test data set '{updates.name}' already exists in this project"
            )

    for field, value in updates.model_dump(exclude_unset=True).items():
        setattr(data_set, field, value)

    db.commit()
    db.refresh(data_set)
    return data_set


@router.delete("/{data_set_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test_data_set(
    data_set_id: str,
    db: Session = Depends(get_db)
) -> None:
    """Delete a test data set."""
    data_set = db.query(TestDataSet).filter(TestDataSet.id == data_set_id).first()
    if not data_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test data set {data_set_id} not found"
        )

    db.delete(data_set)
    db.commit()


@router.post("/interpolate", response_model=DataInterpolationResponse)
def interpolate_data(
    request: DataInterpolationRequest,
    db: Session = Depends(get_db)
) -> DataInterpolationResponse:
    """Interpolate variables into a template string.

    Replaces {{variable}} placeholders with values from the test data set.

    Example:
        template: "Hello {{name}}, your balance is {{balance}}"
        data: {"name": "John", "balance": 1000}
        result: "Hello John, your balance is 1000"
    """
    data_set = db.query(TestDataSet).filter(TestDataSet.id == request.data_set_id).first()
    if not data_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test data set {request.data_set_id} not found"
        )

    # Merge data set with additional context
    context = data_set.data.copy()
    if request.additional_context:
        context.update(request.additional_context)

    # Simple string interpolation
    result = request.template
    for key, value in context.items():
        placeholder = "{{" + key + "}}"
        result = result.replace(placeholder, str(value))

    return DataInterpolationResponse(result=result)


@router.get("/projects/{project_id}/data-sets", response_model=List[TestDataSetResponse])
def list_project_data_sets(
    project_id: str,
    db: Session = Depends(get_db)
) -> List[TestDataSet]:
    """List all test data sets for a specific project."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    data_sets = (
        db.query(TestDataSet)
        .filter(TestDataSet.project_id == project_id)
        .order_by(TestDataSet.name)
        .all()
    )
    return data_sets


@router.post("/{data_set_id}/merge", response_model=TestDataSetResponse)
def merge_data_set(
    data_set_id: str,
    merge_data: Dict[str, Any],
    db: Session = Depends(get_db)
) -> TestDataSet:
    """Merge additional data into an existing test data set.

    Updates the data set by merging new key-value pairs.
    Existing keys are overwritten.
    """
    data_set = db.query(TestDataSet).filter(TestDataSet.id == data_set_id).first()
    if not data_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test data set {data_set_id} not found"
        )

    # Merge data
    if not data_set.data:
        data_set.data = {}
    data_set.data.update(merge_data)

    db.commit()
    db.refresh(data_set)
    return data_set
