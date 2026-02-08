"""Tests for configuration module."""

import os
import pytest


def test_default_settings():
    """Test default configuration values."""
    from uat_gateway.config import Settings

    # Clear any existing env vars
    original_env = {}
    for key in list(os.environ.keys()):
        if key.startswith("UAT_") or key in ("DATABASE_URL", "REDIS_URL", "API_PORT"):
            original_env[key] = os.environ.pop(key, None)

    try:
        settings = Settings()

        assert settings.database_url == "sqlite:///./uat_gateway.db"
        assert settings.redis_url is None
        assert settings.api_port == 8889
        assert settings.log_level == "INFO"
        assert settings.playwright_headless is True
        assert settings.result_retention_days == 30
        assert settings.environment == "development"
    finally:
        # Restore env vars
        os.environ.update(original_env)


def test_custom_database_url():
    """Test custom DATABASE_URL."""
    from uat_gateway.config import Settings

    # Set env var directly
    original = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = "postgresql://user:pass@localhost/db"

    try:
        settings = Settings()
        assert settings.database_url == "postgresql://user:pass@localhost/db"
    finally:
        # Restore
        if original is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = original


def test_invalid_port():
    """Test that invalid port raises validation error."""
    from pydantic import ValidationError
    from uat_gateway.config import Settings

    with pytest.raises(ValidationError):
        Settings(api_port="invalid")


def test_custom_api_port():
    """Test custom API_PORT."""
    from uat_gateway.config import Settings

    original = os.environ.get("API_PORT")
    os.environ["API_PORT"] = "9000"

    try:
        settings = Settings()
        assert settings.api_port == 9000
    finally:
        if original is None:
            os.environ.pop("API_PORT", None)
        else:
            os.environ["API_PORT"] = original
