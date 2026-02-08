"""
XML Adapter

Parses QR/devlayer XML spec files and AutoCoder app_spec.txt format.
Epic 8 - Story 8.2: AutoCoder Integration
"""

import re
import xml.etree.ElementTree as ET
from .interface import SpecAdapter, ParsedSpec, SpecFormat, Journey, JourneyStep, ValidationResult


class XMLAdapter(SpecAdapter):
    """Parser for XML-based spec files including AutoCoder app_spec.txt."""

    def can_parse(self, content: str, filename: str = "") -> bool:
        """Check if this is an XML spec file."""
        # Check by filename extension (including app_spec.txt)
        if filename and (filename.endswith('.xml') or filename == 'app_spec.txt'):
            return True

        # Check by content patterns
        content_stripped = content.strip()

        # AutoCoder app_spec.txt patterns
        if '@journey' in content_stripped or '@step' in content_stripped:
            return True

        # Standard XML patterns
        if content_stripped.startswith('<?xml') or content_stripped.startswith('<'):
            # Try to parse as XML to confirm
            try:
                ET.fromstring(content_stripped.encode())
                return True
            except ET.ParseError:
                pass

        return False

    def parse(self, content: str, filename: str = "") -> ParsedSpec:
        """Parse XML spec file or AutoCoder app_spec.txt format."""
        journeys = []

        # Try AutoCoder app_spec.txt format first (Epic 8 - Story 8.2)
        if '@journey' in content or '@step' in content:
            return self._parse_autocoder_spec(content, filename)

        # Try standard XML format
        try:
            root = ET.fromstring(content.encode())

            # Look for journey/test_case elements
            for journey_elem in root.findall('.//journey') or root.findall('.//test_case'):
                name = journey_elem.get('name', journey_elem.get('id', 'unnamed'))
                description = journey_elem.get('description')

                steps = []
                for step_elem in journey_elem.findall('.//step') or journey_elem.findall('.//action'):
                    action = step_elem.get('action', step_elem.get('type', 'unknown'))
                    target = step_elem.get('target') or step_elem.get('selector') or step_elem.text
                    value = step_elem.get('value') or step_elem.text
                    step_description = step_elem.get('description') or f"{action} {target}" if target else action
                    steps.append(JourneyStep(
                        action=action,
                        target=target,
                        value=value,
                        description=step_description
                    ))

                journeys.append(Journey(name=name, description=description, steps=steps))

        except ET.ParseError:
            # Return empty spec on parse error
            pass

        return ParsedSpec(
            format=SpecFormat.XML,
            journeys=journeys,
            raw_content=content,
            metadata={"filename": filename, "format": "autocoder" if '@journey' in content else "xml"}
        )

    def _parse_autocoder_spec(self, content: str, filename: str) -> ParsedSpec:
        """Parse AutoCoder app_spec.txt format.

        AutoCoder format example:
        @journey Login Flow
        goto /login
        fill #username with test@example.com
        fill #password with secret123
        click button[type="submit"]

        @journey Dashboard
        goto /dashboard
        expect h1:Welcome
        """
        journeys = []
        lines = content.split('\n')

        current_journey = None
        journey_name = None
        journey_description = None

        for line in lines:
            line_stripped = line.strip()

            # Detect journey definition: @journey or @JOURNEY
            if line_stripped.upper().startswith('@JOURNEY'):
                # Save previous journey
                if current_journey:
                    journeys.append(Journey(
                        name=journey_name or 'unnamed',
                        description=journey_description,
                        steps=current_journey
                    ))

                # Start new journey
                journey_name = line_stripped.split(':', 1)[1].strip() if ':' in line_stripped else \
                              line_stripped[8:].strip()  # After "@journey "
                current_journey = []
                journey_description = None

            # Parse steps within journeys
            elif current_journey and line_stripped and not line_stripped.startswith('#'):
                step = self._parse_autocoder_step(line_stripped)
                if step:
                    current_journey.append(step)

            # Journey description (line after @journey)
            elif current_journey and not journey_description and len(current_journey) == 0:
                if line_stripped and not line_stripped.startswith('@'):
                    journey_description = line_stripped

        # Add last journey
        if current_journey:
            journeys.append(Journey(
                name=journey_name or 'unnamed',
                description=journey_description,
                steps=current_journey
            ))

        return ParsedSpec(
            format=SpecFormat.XML,
            journeys=journeys,
            raw_content=content,
            metadata={"filename": filename, "format": "autocoder"}
        )

    def _parse_autocoder_step(self, line: str) -> JourneyStep:
        """Parse a step from AutoCoder format.

        Examples:
        - goto /login
        - fill #username with test@example.com
        - click button[type="submit"]
        - expect h1:Welcome
        - wait for #modal
        """
        line_lower = line.lower()

        # Extract action (first word)
        parts = line.split(None, 1)
        if not parts:
            return None

        action = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""

        # Parse based on action
        if action == 'goto':
            return JourneyStep(
                action='goto',
                target=rest.strip(),
                value=None,
                description=f"Navigate to {rest}"
            )

        elif action == 'fill':
            # Format: fill #selector with value
            if ' with ' in rest.lower():
                selector_part, value_part = re.split(r'\s+with\s+', rest, 1, flags=re.IGNORECASE)
                return JourneyStep(
                    action='fill',
                    target=selector_part.strip(),
                    value=value_part.strip(),
                    description=f"Fill {selector_part} with {value_part}"
                )
            # Simple format: fill #selector value
            elif rest:
                parts2 = rest.split(None, 1)
                return JourneyStep(
                    action='fill',
                    target=parts2[0],
                    value=parts2[1] if len(parts2) > 1 else None,
                    description=line
                )

        elif action == 'click':
            return JourneyStep(
                action='click',
                target=rest.strip(),
                value=None,
                description=f"Click {rest}"
            )

        elif action == 'expect':
            # Format: expect selector:text or just selector
            if ':' in rest:
                selector, text = rest.split(':', 1)
                return JourneyStep(
                    action='expect',
                    target=selector.strip(),
                    value=text.strip(),
                    description=f"Expect {selector} to contain {text}"
                )
            else:
                return JourneyStep(
                    action='expect',
                    target=rest.strip(),
                    value=None,
                    description=f"Expect {rest} to be visible"
                )

        elif action == 'wait':
            # Format: wait for #selector or wait 5s
            if rest.lower().startswith('for '):
                selector = rest[4:].strip()
                return JourneyStep(
                    action='wait_for',
                    target=selector,
                    value=None,
                    description=f"Wait for {selector}"
                )
            else:
                return JourneyStep(
                    action='wait',
                    target=rest,
                    value=None,
                    description=f"Wait {rest}"
                )

        elif action == 'type':
            # Format: type #selector "text"
            parts2 = rest.strip().split(None, 1)
            return JourneyStep(
                action='type',
                target=parts2[0],
                value=parts2[1].strip('"') if len(parts2) > 1 else None,
                description=f"Type in {parts2[0]}"
            )

        elif action == 'select':
            # Format: select #option value
            parts2 = rest.strip().split(None, 1)
            return JourneyStep(
                action='select',
                target=parts2[0],
                value=parts2[1] if len(parts2) > 1 else None,
                description=f"Select {parts2[1]} in {parts2[0]}"
            )

        # Default: treat as unknown action
        return JourneyStep(
            action=action,
            target=rest if rest else None,
            value=None,
            description=line
        )

    def validate(self, parsed: ParsedSpec) -> ValidationResult:
        """Validate a parsed XML or AutoCoder spec."""
        result = ValidationResult(is_valid=True)

        if not parsed.journeys:
            format_name = parsed.metadata.get("format", "XML")
            result.add_error(None, f"No journeys found. {format_name} must contain journey definitions.")

        # Check XML is well-formed (only for non-AutoCoder formats)
        if parsed.metadata.get("format") != "autocoder":
            try:
                ET.fromstring(parsed.raw_content.encode())
            except ET.ParseError as e:
                result.add_error(None, f"Invalid XML: {str(e)}")
                result.is_valid = False

        return result
