"""
YAML Adapter

Parses legacy spec.yaml files.
"""

import re
import yaml
from typing import Dict, Any, List, Optional
from .interface import SpecAdapter, ParsedSpec, SpecFormat, Journey, JourneyStep, ConditionalBranch, ValidationResult


class YAMLAdapter(SpecAdapter):
    """Parser for YAML-based spec files."""

    def can_parse(self, content: str, filename: str = "") -> bool:
        """Check if this is a YAML spec file."""
        # Check by filename extension
        if filename and filename.endswith(('.yaml', '.yml')):
            return True

        # Check by content patterns
        content_stripped = content.strip()

        # YAML typically starts with key-value pairs
        if ':' in content_stripped.split('\n')[0]:
            keys = ['name:', 'spec:', 'journeys:', 'steps:', 'branches:']
            if any(line.split(':')[0].strip() in keys for line in content_stripped.split('\n')[:10] if ':' in line):
                # Try to parse to confirm
                try:
                    yaml.safe_load(content_stripped)
                    return True
                except yaml.YAMLError:
                    pass

        return False

    def parse(self, content: str, filename: str = "") -> ParsedSpec:
        """Parse YAML spec file."""
        journeys = []

        try:
            data = yaml.safe_load(content)

            if isinstance(data, dict):
                # Handle journey list format
                if 'journeys' in data:
                    for journey_data in data.get('journeys', []):
                        if isinstance(journey_data, dict):
                            name = journey_data.get('name', 'unnamed')
                            description = journey_data.get('description')

                            # Parse steps
                            steps = []
                            if 'steps' in journey_data:
                                for step_data in journey_data['steps']:
                                    if isinstance(step_data, dict):
                                        action = step_data.get('action', 'unknown')
                                        target = step_data.get('target') or step_data.get('selector')
                                        value = step_data.get('value')
                                        step_description = step_data.get('description') or f"{action} {target}" if target else action
                                        steps.append(JourneyStep(
                                            action=action,
                                            target=target,
                                            value=value,
                                            description=step_description
                                        ))

                            # Parse conditional branches (Epic 5)
                            branches: Optional[List[ConditionalBranch]] = None
                            if 'branches' in journey_data:
                                branches = []
                                for branch_data in journey_data['branches']:
                                    if isinstance(branch_data, dict):
                                        branch = ConditionalBranch(
                                            name=branch_data.get('name', 'unnamed'),
                                            condition=branch_data.get('condition', ''),
                                            description=branch_data.get('description'),
                                            priority=branch_data.get('priority', 0),
                                            target_steps=branch_data.get('target_steps'),
                                            skip_steps=branch_data.get('skip_steps'),
                                            override_data=branch_data.get('override_data')
                                        )
                                        branches.append(branch)

                            journeys.append(Journey(
                                name=name,
                                description=description,
                                steps=steps,
                                branches=branches
                            ))

        except yaml.YAMLError:
            # Return empty spec on parse error
            pass

        return ParsedSpec(
            format=SpecFormat.YAML,
            journeys=journeys,
            raw_content=content,
            metadata={"filename": filename}
        )

    def validate(self, parsed: ParsedSpec) -> ValidationResult:
        """Validate a parsed YAML spec."""
        result = ValidationResult(is_valid=True)

        if not parsed.journeys:
            result.add_error(None, "No journeys found. YAML must contain 'journeys:' key with a list of journeys.")

        # Validate YAML is well-formed
        try:
            yaml.safe_load(parsed.raw_content)
        except yaml.YAMLError as e:
            result.add_error(None, f"Invalid YAML: {str(e)}")
            result.is_valid = False

        return result
