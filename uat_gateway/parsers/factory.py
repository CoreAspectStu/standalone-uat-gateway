"""
Spec Parser Factory

Auto-detects spec format and returns appropriate adapter.
"""

from .interface import SpecAdapter, SpecFormat
from .markdown_adapter import MarkdownAdapter
from .xml_adapter import XMLAdapter
from .yaml_adapter import YAMLAdapter


class SpecParserFactory:
    """Factory for getting the appropriate spec parser."""

    # List of available adapters (ordered by priority)
    _adapters = [
        MarkdownAdapter(),
        XMLAdapter(),
        YAMLAdapter(),
    ]

    @classmethod
    def detect_format(cls, content: str, filename: str = "") -> SpecFormat:
        """Detect the format of a spec file.

        Args:
            content: The spec file content
            filename: Optional filename for extension-based detection

        Returns:
            Detected SpecFormat
        """
        # Check filename extension first
        if filename:
            if filename.endswith(('.md', '.markdown')):
                return SpecFormat.MARKDOWN
            elif filename.endswith('.xml'):
                return SpecFormat.XML
            elif filename.endswith(('.yaml', '.yml')):
                return SpecFormat.YAML

        # Try content-based detection
        content_stripped = content.strip()

        # Check for XML
        if content_stripped.startswith('<?xml') or content_stripped.startswith('<project'):
            return SpecFormat.XML

        # Check for YAML
        if content_stripped.startswith(('#', 'name:', 'journeys:', 'spec:')):
            # Could be Markdown or YAML - need more specific check
            # YAML typically has key-value pairs with colons
            if ':' in content_stripped.split('\n')[0]:
                lines = content_stripped.split('\n')[:5]
                yaml_indicators = ['name:', 'journeys:', 'spec:', 'steps:', 'branches:']
                if any(line.split(':')[0].strip() in yaml_indicators for line in lines if ':' in line):
                    return SpecFormat.YAML

            return SpecFormat.MARKDOWN

        return SpecFormat.UNKNOWN

    @classmethod
    def get_adapter(cls, content: str, filename: str = "") -> SpecAdapter:
        """Get the appropriate parser for the given content.

        Args:
            content: The spec file content
            filename: Optional filename

        Returns:
            SpecAdapter that can parse this content

        Raises:
            ValueError: If no adapter can parse the content
        """
        # Check filename extension first for exact match
        if filename:
            if filename.endswith('.md') or filename.endswith('.markdown'):
                return MarkdownAdapter()
            elif filename.endswith('.xml'):
                return XMLAdapter()
            elif filename.endswith('.yaml') or filename.endswith('.yml'):
                return YAMLAdapter()

        # Fall back to content-based detection
        for adapter in cls._adapters:
            if adapter.can_parse(content, filename):
                return adapter

        detected_format = cls.detect_format(content, filename)
        raise ValueError(
            f"Unsupported spec format. Detected: {detected_format.value}. "
            f"Supported formats: markdown (.md), xml (.xml), yaml (.yaml, .yml)"
        )

    @classmethod
    def parse(cls, content: str, filename: str = ""):
        """Parse a spec file using auto-detected format.

        Args:
            content: The spec file content
            filename: Optional filename

        Returns:
            ParsedSpec with journeys and metadata
        """
        adapter = cls.get_adapter(content, filename)
        parsed = adapter.parse(content, filename)
        return parsed

    @classmethod
    def validate(cls, parsed) -> "ValidationResult":
        """Validate a parsed spec.

        Args:
            parsed: The parsed spec to validate

        Returns:
            ValidationResult with any errors or warnings
        """
        # Find the adapter that parsed this spec
        for adapter in cls._adapters:
            if adapter.can_parse(parsed.raw_content, ""):
                return adapter.validate(parsed)

        # Fallback validation
        from .interface import ValidationResult
        result = ValidationResult(is_valid=True)
        if not parsed.journeys:
            result.add_error(None, "No journeys found in spec file")
        return result
