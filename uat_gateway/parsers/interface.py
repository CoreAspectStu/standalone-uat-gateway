"""
Spec Adapter Interface

Defines the interface for parsing different spec file formats.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from enum import Enum


class SpecFormat(Enum):
    """Supported spec file formats."""
    MARKDOWN = "markdown"
    XML = "xml"
    YAML = "yaml"
    UNKNOWN = "unknown"


@dataclass
class JourneyStep:
    """A single step in a user journey."""
    action: str
    target: Optional[str] = None  # selector, url, etc.
    value: Optional[str] = None
    description: Optional[str] = None


@dataclass
class ConditionalBranch:
    """A conditional branch within a journey (Epic 5)."""
    name: str
    condition: str  # JavaScript-like expression
    description: Optional[str] = None
    priority: int = 0
    target_steps: Optional[List[Dict[str, Any]]] = None
    skip_steps: Optional[List[int]] = None
    override_data: Optional[Dict[str, Any]] = None


@dataclass
class Journey:
    """A user journey test case."""
    name: str
    description: Optional[str] = None
    steps: List[JourneyStep] = field(default_factory=list)
    branches: Optional[List[ConditionalBranch]] = None  # Conditional branches (Epic 5)
    line_number: Optional[int] = None


@dataclass
class ValidationError:
    """A validation error with location information."""
    line: Optional[int]
    column: Optional[int]
    message: str
    severity: str = "error"  # error, warning


@dataclass
class ValidationResult:
    """Result of validating a spec file."""
    is_valid: bool
    errors: List[ValidationError] = field(default_factory=list)
    warnings: List[ValidationError] = field(default_factory=list)

    def add_error(self, line: Optional[int], message: str):
        """Add an error to the validation result."""
        self.errors.append(ValidationError(line=line, column=None, message=message, severity="error"))
        self.is_valid = False

    def add_warning(self, line: Optional[int], message: str):
        """Add a warning to the validation result."""
        self.warnings.append(ValidationError(line=line, column=None, message=message, severity="warning"))


@dataclass
class ParsedSpec:
    """Result of parsing a spec file."""
    format: SpecFormat
    journeys: List[Journey] = field(default_factory=list)
    raw_content: str = ""
    metadata: dict = field(default_factory=dict)

    @property
    def journeys_count(self) -> int:
        """Number of journeys found in the spec."""
        return len(self.journeys)


class SpecAdapter(ABC):
    """Abstract base class for spec file parsers."""

    @abstractmethod
    def can_parse(self, content: str, filename: str = "") -> bool:
        """Check if this adapter can parse the given content.

        Args:
            content: The spec file content
            filename: Optional filename for extension-based detection

        Returns:
            True if this adapter can parse the content
        """
        pass

    @abstractmethod
    def parse(self, content: str, filename: str = "") -> ParsedSpec:
        """Parse the spec file content.

        Args:
            content: The spec file content
            filename: Optional filename

        Returns:
            ParsedSpec with journeys and metadata
        """
        pass

    @abstractmethod
    def validate(self, parsed: ParsedSpec) -> ValidationResult:
        """Validate a parsed spec.

        Args:
            parsed: The parsed spec to validate

        Returns:
            ValidationResult with any errors or warnings
        """
        pass
