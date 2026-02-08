"""
Scenario Generator for Conditional Journey Testing (Epic 5)

Generates test scenarios from conditional journeys by evaluating
all possible combinations of conditional branches.
"""

import itertools
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from .models import (
    Journey, ConditionalBranch, TestScenario, TestDataSet,
    ScenarioStatus, Project
)
from .models.conditional import ScenarioTestRun


class ScenarioGenerator:
    """Generates test scenarios from conditional journeys."""

    def __init__(self, db: Session):
        """Initialize the scenario generator.

        Args:
            db: Database session
        """
        self.db = db

    def generate_scenarios_for_journey(
        self,
        journey_id: str,
        project_id: str,
        base_name: Optional[str] = None
    ) -> List[TestScenario]:
        """Generate all possible scenarios for a journey with conditional branches.

        Args:
            journey_id: Journey to generate scenarios for
            project_id: Project ID for the scenarios
            base_name: Base name for generated scenarios (defaults to journey name)

        Returns:
            List of generated TestScenario objects
        """
        journey = self.db.query(Journey).filter(Journey.id == journey_id).first()
        if not journey:
            raise ValueError(f"Journey {journey_id} not found")

        branches = (
            self.db.query(ConditionalBranch)
            .filter(ConditionalBranch.journey_id == journey_id)
            .order_by(ConditionalBranch.priority.desc())
            .all()
        )

        if not branches:
            # No branches - create a single default scenario
            return [self._create_default_scenario(journey, project_id, base_name)]

        # Generate all combinations of branches
        scenarios = []
        branch_names = [b.name for b in branches]

        # Generate combinations for taking 0 to N branches
        for r in range(len(branches) + 1):
            for combination in itertools.combinations(branches, r):
                scenario = self._create_scenario_from_combination(
                    journey, project_id, combination, base_name
                )
                scenarios.append(scenario)

        return scenarios

    def _create_default_scenario(
        self,
        journey: Journey,
        project_id: str,
        base_name: Optional[str]
    ) -> TestScenario:
        """Create a default scenario for a journey without branches.

        Args:
            journey: Journey object
            project_id: Project ID
            base_name: Base name for the scenario

        Returns:
            TestScenario object
        """
        name = base_name or f"{journey.name} - Default Path"
        scenario = TestScenario(
            project_id=project_id,
            journey_id=journey.id,
            name=name,
            description="Default execution path without conditional branches",
            status=ScenarioStatus.ACTIVE,
            branch_combinations=[],
            test_data={}
        )
        self.db.add(scenario)
        self.db.commit()
        return scenario

    def _create_scenario_from_combination(
        self,
        journey: Journey,
        project_id: str,
        branches: List[ConditionalBranch],
        base_name: Optional[str]
    ) -> TestScenario:
        """Create a scenario from a specific combination of branches.

        Args:
            journey: Journey object
            project_id: Project ID
            branches: List of branches to take
            base_name: Base name for the scenario

        Returns:
            TestScenario object
        """
        if not branches:
            return self._create_default_scenario(journey, project_id, base_name)

        branch_names = [b.name for b in branches]
        name = base_name or f"{journey.name} - " + " + ".join(branch_names)

        # Merge test data from branches
        test_data = {}
        for branch in branches:
            if branch.override_data:
                test_data.update(branch.override_data)

        scenario = TestScenario(
            project_id=project_id,
            journey_id=journey.id,
            name=name,
            description=f"Scenario taking branches: {', '.join(branch_names)}",
            status=ScenarioStatus.ACTIVE,
            branch_combinations=branch_names,
            test_data=test_data if test_data else None
        )
        self.db.add(scenario)
        self.db.commit()
        return scenario

    def evaluate_branch_condition(
        self,
        branch: ConditionalBranch,
        context: Dict[str, Any]
    ) -> bool:
        """Evaluate a branch condition against runtime context.

        Args:
            branch: ConditionalBranch to evaluate
            context: Runtime context (test data, variables, etc.)

        Returns:
            True if the branch condition is met
        """
        # Safe JavaScript-like expression evaluation
        # For now, support simple comparisons: "amount > 50000"
        condition = branch.condition.strip()

        # Extract variable, operator, value from simple conditions
        # This is a simplified implementation - could use a proper JS engine
        try:
            # Replace variables with actual values
            eval_context = {}
            for key, value in context.items():
                eval_context[key] = value

            # Simple evaluation for basic conditions
            # In production, use a proper sandboxed JS engine
            result = eval(condition, {"__builtins__": {}}, eval_context)
            return bool(result)
        except Exception:
            # If evaluation fails, default to False (safe default)
            return False

    def get_scenario_execution_plan(
        self,
        scenario: TestScenario
    ) -> Dict[str, Any]:
        """Get the execution plan for a scenario.

        Returns modified steps, skip lists, and data overrides.

        Args:
            scenario: TestScenario to get plan for

        Returns:
            Dict with 'target_steps', 'skip_steps', 'test_data'
        """
        journey = scenario.journey
        if not journey:
            return {"target_steps": None, "skip_steps": [], "test_data": scenario.test_data or {}}

        # Get branches for this scenario
        branch_names = scenario.branch_combinations or []
        branches = (
            self.db.query(ConditionalBranch)
            .filter(
                ConditionalBranch.journey_id == journey.id,
                ConditionalBranch.name.in_(branch_names)
            )
            .all()
        )

        # Merge branch configurations
        target_steps = []
        skip_steps = set()
        test_data = scenario.test_data.copy() if scenario.test_data else {}

        for branch in branches:
            if branch.target_steps:
                target_steps.extend(branch.target_steps)
            if branch.skip_steps:
                skip_steps.update(branch.skip_steps)
            if branch.override_data:
                test_data.update(branch.override_data)

        return {
            "target_steps": target_steps if target_steps else None,
            "skip_steps": sorted(list(skip_steps)),
            "test_data": test_data
        }

    def regenerate_scenarios(
        self,
        journey_id: str,
        delete_existing: bool = True
    ) -> List[TestScenario]:
        """Regenerate scenarios for a journey.

        Args:
            journey_id: Journey to regenerate scenarios for
            delete_existing: Whether to delete existing scenarios first

        Returns:
            List of new TestScenario objects
        """
        journey = self.db.query(Journey).filter(Journey.id == journey_id).first()
        if not journey:
            raise ValueError(f"Journey {journey_id} not found")

        project_id = journey.spec.project_id

        # Delete existing scenarios if requested
        if delete_existing:
            self.db.query(TestScenario).filter(
                TestScenario.journey_id == journey_id
            ).delete()
            self.db.commit()

        # Generate new scenarios
        return self.generate_scenarios_for_journey(journey_id, project_id)


def generate_scenarios_for_journey(
    db: Session,
    journey_id: str,
    project_id: str,
    base_name: Optional[str] = None
) -> List[TestScenario]:
    """Convenience function to generate scenarios for a journey.

    Args:
        db: Database session
        journey_id: Journey to generate scenarios for
        project_id: Project ID for the scenarios
        base_name: Base name for generated scenarios

    Returns:
        List of generated TestScenario objects
    """
    generator = ScenarioGenerator(db)
    return generator.generate_scenarios_for_journey(journey_id, project_id, base_name)


def evaluate_branch_at_runtime(
    db: Session,
    journey_id: str,
    context: Dict[str, Any]
) -> List[str]:
    """Evaluate all branches for a journey at runtime.

    Returns names of branches whose conditions are met.

    Args:
        db: Database session
        journey_id: Journey to evaluate branches for
        context: Runtime context (test data, variables, etc.)

    Returns:
        List of branch names to take
    """
    branches = (
        db.query(ConditionalBranch)
        .filter(ConditionalBranch.journey_id == journey_id)
        .order_by(ConditionalBranch.priority.desc())
        .all()
    )

    generator = ScenarioGenerator(db)
    active_branches = []

    for branch in branches:
        if generator.evaluate_branch_condition(branch, context):
            active_branches.append(branch.name)

    return active_branches
