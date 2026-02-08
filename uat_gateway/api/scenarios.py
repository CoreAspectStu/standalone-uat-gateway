"""
Scenarios API - Conditional Journey Testing (Epic 5)

API endpoints for managing test scenarios generated from conditional journeys.
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ..models import get_db, TestScenario, ScenarioStatus
from ..scenario_generator import ScenarioGenerator, generate_scenarios_for_journey


router = APIRouter(prefix="/api/scenarios", tags=["Scenarios"])


# Request/Response Models
class ScenarioCreate(BaseModel):
    """Request to create a test scenario."""
    project_id: str = Field(..., description="Project ID")
    journey_id: Optional[str] = Field(None, description="Journey ID (optional)")
    name: str = Field(..., min_length=1, max_length=500, description="Scenario name")
    description: Optional[str] = Field(None, description="Scenario description")
    status: ScenarioStatus = Field(ScenarioStatus.ACTIVE, description="Scenario status")
    branch_combinations: List[str] = Field(default_factory=list, description="Branch names to take")
    test_data: Optional[Dict[str, Any]] = Field(None, description="Test data for this scenario")


class ScenarioUpdate(BaseModel):
    """Request to update a test scenario."""
    name: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    status: Optional[ScenarioStatus] = None
    branch_combinations: Optional[List[str]] = None
    test_data: Optional[Dict[str, Any]] = None


class ScenarioResponse(BaseModel):
    """Response with scenario details."""
    id: str
    project_id: str
    journey_id: Optional[str]
    name: str
    description: Optional[str]
    status: ScenarioStatus
    branch_combinations: List[str]
    test_data: Optional[Dict[str, Any]]
    last_run_id: Optional[str]
    last_run_status: Optional[str]
    last_run_at: Optional[str]
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class ScenarioGenerateRequest(BaseModel):
    """Request to generate scenarios from a journey."""
    journey_id: str = Field(..., description="Journey to generate scenarios from")
    base_name: Optional[str] = Field(None, description="Base name for generated scenarios")
    delete_existing: bool = Field(False, description="Delete existing scenarios first")


class ScenarioGenerateResponse(BaseModel):
    """Response from scenario generation."""
    count: int
    scenarios: List[ScenarioResponse]


class ScenarioExecutionPlan(BaseModel):
    """Execution plan for a scenario."""
    scenario_id: str
    target_steps: Optional[List[Dict[str, Any]]] = None
    skip_steps: List[int] = []
    test_data: Dict[str, Any] = {}


# Endpoints
@router.post("", response_model=ScenarioResponse, status_code=status.HTTP_201_CREATED)
def create_scenario(
    scenario: ScenarioCreate,
    db: Session = Depends(get_db)
) -> TestScenario:
    """Create a new test scenario."""
    db_scenario = TestScenario(**scenario.model_dump())
    db.add(db_scenario)
    db.commit()
    db.refresh(db_scenario)
    return db_scenario


@router.get("", response_model=List[ScenarioResponse])
def list_scenarios(
    project_id: Optional[str] = None,
    journey_id: Optional[str] = None,
    status: Optional[ScenarioStatus] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
) -> List[TestScenario]:
    """List test scenarios with optional filtering."""
    query = db.query(TestScenario)

    if project_id:
        query = query.filter(TestScenario.project_id == project_id)
    if journey_id:
        query = query.filter(TestScenario.journey_id == journey_id)
    if status:
        query = query.filter(TestScenario.status == status)

    return query.offset(skip).limit(limit).all()


@router.get("/{scenario_id}", response_model=ScenarioResponse)
def get_scenario(
    scenario_id: str,
    db: Session = Depends(get_db)
) -> TestScenario:
    """Get details of a specific scenario."""
    scenario = db.query(TestScenario).filter(TestScenario.id == scenario_id).first()
    if not scenario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario {scenario_id} not found"
        )
    return scenario


@router.put("/{scenario_id}", response_model=ScenarioResponse)
def update_scenario(
    scenario_id: str,
    updates: ScenarioUpdate,
    db: Session = Depends(get_db)
) -> TestScenario:
    """Update a test scenario."""
    scenario = db.query(TestScenario).filter(TestScenario.id == scenario_id).first()
    if not scenario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario {scenario_id} not found"
        )

    for field, value in updates.model_dump(exclude_unset=True).items():
        setattr(scenario, field, value)

    db.commit()
    db.refresh(scenario)
    return scenario


@router.delete("/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scenario(
    scenario_id: str,
    db: Session = Depends(get_db)
) -> None:
    """Delete a test scenario."""
    scenario = db.query(TestScenario).filter(TestScenario.id == scenario_id).first()
    if not scenario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario {scenario_id} not found"
        )

    db.delete(scenario)
    db.commit()


@router.post("/generate", response_model=ScenarioGenerateResponse)
def generate_scenarios(
    request: ScenarioGenerateRequest,
    db: Session = Depends(get_db)
) -> ScenarioGenerateResponse:
    """Generate test scenarios from a conditional journey.

    Analyzes all conditional branches and generates scenarios
    for all possible combinations.
    """
    from ..models import Journey

    journey = db.query(Journey).filter(Journey.id == request.journey_id).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey {request.journey_id} not found"
        )

    project_id = journey.spec.project_id

    # Delete existing scenarios if requested
    if request.delete_existing:
        db.query(TestScenario).filter(
            TestScenario.journey_id == request.journey_id
        ).delete()
        db.commit()

    # Generate scenarios
    scenarios = generate_scenarios_for_journey(
        db,
        request.journey_id,
        project_id,
        request.base_name
    )

    return ScenarioGenerateResponse(
        count=len(scenarios),
        scenarios=[ScenarioResponse.model_validate(s) for s in scenarios]
    )


@router.get("/{scenario_id}/plan", response_model=ScenarioExecutionPlan)
def get_execution_plan(
    scenario_id: str,
    db: Session = Depends(get_db)
) -> ScenarioExecutionPlan:
    """Get the execution plan for a scenario.

    Returns modified steps, skip lists, and data overrides based
    on the scenario's branch combinations.
    """
    scenario = db.query(TestScenario).filter(TestScenario.id == scenario_id).first()
    if not scenario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario {scenario_id} not found"
        )

    generator = ScenarioGenerator(db)
    plan = generator.get_scenario_execution_plan(scenario)

    return ScenarioExecutionPlan(
        scenario_id=str(scenario.id),
        target_steps=plan.get("target_steps"),
        skip_steps=plan.get("skip_steps", []),
        test_data=plan.get("test_data", {})
    )


@router.post("/journeys/{journey_id}/regenerate", response_model=ScenarioGenerateResponse)
def regenerate_scenarios(
    journey_id: str,
    delete_existing: bool = True,
    db: Session = Depends(get_db)
) -> ScenarioGenerateResponse:
    """Regenerate scenarios for a journey.

    Useful when branches have been added/modified.
    """
    from ..models import Journey

    journey = db.query(Journey).filter(Journey.id == journey_id).first()
    if not journey:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Journey {journey_id} not found"
        )

    generator = ScenarioGenerator(db)
    scenarios = generator.regenerate_scenarios(journey_id, delete_existing)

    return ScenarioGenerateResponse(
        count=len(scenarios),
        scenarios=[ScenarioResponse.model_validate(s) for s in scenarios]
    )
