"""
Markdown Adapter

Parses callAspect-style markdown specs with improved step extraction.
Supports conditional branches (Epic 5).
"""

import re
from typing import Optional
from .interface import SpecAdapter, ParsedSpec, SpecFormat, Journey, JourneyStep, ConditionalBranch, ValidationResult


class MarkdownAdapter(SpecAdapter):
    """Parser for markdown-based spec files."""

    def can_parse(self, content: str, filename: str = "") -> bool:
        """Check if this is a markdown spec file."""
        # Check by filename extension
        if filename and filename.endswith(('.md', '.markdown')):
            return True

        # Check by content patterns
        content_lower = content.lower()
        if '# spec' in content_lower or '## part' in content_lower:
            return True

        # Check for markdown headers
        if re.search(r'^#+\s+\w+', content, re.MULTILINE):
            return True

        return False

    def parse(self, content: str, filename: str = "") -> ParsedSpec:
        """Parse markdown spec file."""
        journeys = []
        lines = content.split('\n')

        current_journey = None
        journey_description = None
        current_branch = None
        line_number = 0

        for line in lines:
            line_number += 1
            line_stripped = line.strip()

            # Look for journey definitions (## Part: <name>)
            if line_stripped.startswith('## Part:') or line_stripped.startswith('## PART:'):
                # Save previous journey if exists
                if current_journey:
                    current_journey.description = journey_description
                    journeys.append(current_journey)

                journey_name = line_stripped.split(':', 1)[1].strip()
                current_journey = Journey(name=journey_name, line_number=line_number)
                journey_description = None
                current_branch = None

            # Look for branch definitions (### Branch: <name> or ### BRANCH: <name>)
            elif current_journey and (line_stripped.startswith('### Branch:') or line_stripped.startswith('### BRANCH:')):
                branch_name = line_stripped.split(':', 1)[1].strip()
                current_branch = ConditionalBranch(name=branch_name, condition='')
                if not current_journey.branches:
                    current_journey.branches = []
                current_journey.branches.append(current_branch)

            # Look for journey description (line after ## Part:)
            elif current_journey and not journey_description and not line_stripped.startswith('-') and not line_stripped.startswith('#'):
                journey_description = line_stripped if line_stripped else None

            # Parse branch properties (Condition:, Priority:, etc.)
            elif current_branch:
                if line_stripped.startswith('Condition:') or line_stripped.startswith('CONDITION:'):
                    current_branch.condition = line_stripped.split(':', 1)[1].strip()
                elif line_stripped.startswith('Description:') or line_stripped.startswith('DESCRIPTION:'):
                    current_branch.description = line_stripped.split(':', 1)[1].strip()
                elif line_stripped.startswith('Priority:') or line_stripped.startswith('PRIORITY:'):
                    try:
                        current_branch.priority = int(line_stripped.split(':', 1)[1].strip())
                    except ValueError:
                        pass
                elif line_stripped.startswith('Skip:') or line_stripped.startswith('SKIP:'):
                    # Parse step numbers to skip: "Skip: 5, 6, 7"
                    steps_str = line_stripped.split(':', 1)[1].strip()
                    try:
                        current_branch.skip_steps = [int(s.strip()) for s in steps_str.split(',')]
                    except ValueError:
                        pass

            # Look for steps within journeys
            elif current_journey and line_stripped.startswith('-'):
                step = self._parse_step(line_stripped)
                if step:
                    current_journey.steps.append(step)
                current_branch = None  # Step ends branch definition

            # Look for numbered steps (1. goto /login)
            elif current_journey and re.match(r'^\d+\.', line_stripped):
                step = self._parse_numbered_step(line_stripped)
                if step:
                    current_journey.steps.append(step)
                current_branch = None  # Step ends branch definition

        # Add last journey
        if current_journey:
            current_journey.description = journey_description
            journeys.append(current_journey)

        return ParsedSpec(
            format=SpecFormat.MARKDOWN,
            journeys=journeys,
            raw_content=content,
            metadata={"filename": filename}
        )

    def _parse_step(self, line: str) -> JourneyStep:
        """Parse a step from markdown format: `- action: target with value`."""
        # Remove leading dash
        step_line = line[1:].strip()

        # Split by first colon to get action and target/value
        if ':' in step_line:
            action_part, rest = step_line.split(':', 1)
            action = action_part.strip().lower()

            # Check for "with" pattern (e.g., "fill: #username with test@example.com")
            if ' with ' in rest.lower():
                target_part, value_part = re.split(r'\s+with\s+', rest, 1, flags=re.IGNORECASE)
                target = target_part.strip()
                value = value_part.strip()
                description = f"{action} {target} with {value}"
            else:
                target = rest.strip()
                value = None
                description = f"{action} {target}"
        else:
            # Simple format like "- goto /login"
            parts = step_line.split(None, 1)
            action = parts[0].lower() if parts else 'unknown'
            target = parts[1].strip() if len(parts) > 1 else None
            value = None
            description = step_line

        return JourneyStep(
            action=action,
            target=target,
            value=value,
            description=description
        )

    def _parse_numbered_step(self, line: str) -> JourneyStep:
        """Parse a numbered step like `1. goto /login`."""
        # Remove number and dot
        step_line = re.sub(r'^\d+\.\s*', '', line).strip()

        # Use same parsing as regular steps
        return self._parse_step('- ' + step_line)

    def validate(self, parsed: ParsedSpec) -> ValidationResult:
        """Validate a parsed markdown spec."""
        result = ValidationResult(is_valid=True)

        if not parsed.journeys:
            result.add_error(None, "No journeys found. Use '## Part: <name>' format to define journeys.")

        # Check each journey has steps
        for journey in parsed.journeys:
            if not journey.steps:
                result.add_warning(
                    journey.line_number,
                    f"Journey '{journey.name}' has no steps"
                )

        return result
