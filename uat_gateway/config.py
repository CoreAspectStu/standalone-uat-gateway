"""
UAT Gateway Configuration

Environment-based configuration using Pydantic Settings.
All configuration can be set via environment variables.
"""

from pydantic import Field, field_validator, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    Supports:
    - Environment variables (DATABASE_URL, REDIS_URL, etc.)
    - .env files (for local development)
    - Sensible defaults for all settings
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # Application
    app_name: str = "UAT Gateway"
    debug: bool = False
    api_port: int = 8889
    environment: str = "development"

    # Database
    database_url: str = "sqlite:///./uat_gateway.db"

    # Redis (optional - degrades gracefully if not provided)
    redis_url: Optional[str] = None

    # Logging
    log_level: str = "INFO"

    # Playwright / Browser Automation
    playwright_headless: bool = True
    screenshot_dir: str = "./screenshots"
    browser_timeout: int = 30000  # 30 seconds

    # Test Execution
    base_url: str = "http://localhost:3000"  # Default base URL for testing
    max_concurrent_tests: int = 5
    test_timeout: int = 600  # 10 minutes

    # Data Retention
    result_retention_days: int = 30
    screenshot_retention_days: int = 30

    # Feature Flags
    enable_orchestrator_mode: bool = False
    enable_devlayer_mcp: bool = False

    # DevLayer MCP Integration (Epic 8 - Story 8.3)
    devlayer_mcp_endpoint: Optional[str] = None
    devlayer_api_key: Optional[str] = None

    # Kanban Integration (Epic 8 - Story 8.4)
    kanban_backend: Optional[str] = None  # 'linear', 'github', or None
    linear_api_token: Optional[str] = None
    linear_team_key: Optional[str] = None
    github_token: Optional[str] = None
    github_owner: Optional[str] = None
    github_repo: Optional[str] = None
    github_project_number: int = 1

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v):
        """Ensure environment is one of the allowed values."""
        allowed = ["development", "staging", "production"]
        if v not in allowed:
            raise ValueError(f"ENVIRONMENT must be one of {allowed}")
        return v

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v):
        """Validate DATABASE_URL format."""
        if not v:
            raise ValueError("DATABASE_URL cannot be empty")
        # Check for supported database prefixes
        supported_prefixes = ["postgresql://", "sqlite:///", "mysql://", "mariadb://"]
        if not any(v.startswith(prefix) for prefix in supported_prefixes):
            raise ValueError(
                f"DATABASE_URL must start with one of: {', '.join(supported_prefixes)}. "
                f"Got: {v[:20]}..."
            )
        return v

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, v):
        """Validate REDIS_URL format (if provided)."""
        if v is None:
            return v
        if not v.startswith("redis://"):
            raise ValueError(
                f"REDIS_URL must start with 'redis://'. Got: {v[:20]}..."
            )
        return v

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v):
        """Validate LOG_LEVEL."""
        allowed = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}")
        return v.upper()

    @field_validator("api_port")
    @classmethod
    def validate_api_port(cls, v):
        """Validate API_PORT is in valid range."""
        if not (1024 <= v <= 65535):
            raise ValueError(f"API_PORT must be between 1024 and 65535. Got: {v}")
        return v


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get the current application settings.

    This function allows settings to be mocked in tests.
    """
    return settings
