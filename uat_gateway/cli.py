"""
UAT Gateway CLI - Command-line interface for UAT Gateway.

Provides commands for running the server, checking health, and managing tests.
"""

import click
from . import __version__


@click.group()
@click.version_option(version=__version__)
def cli():
    """UAT Gateway - Visual browser testing platform.

    The missing layer between automated API tests and manual human QA.
    """
    pass


@cli.command()
def version():
    """Show version and exit."""
    click.echo(f"UAT Gateway version {__version__}")


@cli.command()
@click.argument(
    "config_path",
    required=False,
    type=click.Path(exists=True),
)
def serve(config_path: str = None):
    """
    Start the UAT Gateway server.

    CONFIG_PATH: Optional path to configuration file (default: uses environment variables)

    Example:
        uat-gateway serve
        uat-gateway serve ./config/development.yaml
    """
    import uvicorn
    from .config import settings

    click.echo("🚀 Starting UAT Gateway server...")

    # Import app here to avoid circular imports
    from .main import app

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.api_port,
        log_level=settings.log_level.lower(),
    )


@cli.command()
def health():
    """Check system health and connectivity."""
    import sys
    from sqlalchemy import text
    from .database import SessionLocal

    try:
        db = SessionLocal()
        try:
            result = db.execute(text("SELECT 1"))
            result.fetchone()
            click.echo("✅ Database: Connected")
        finally:
            db.close()
    except Exception as e:
        click.echo(f"❌ Database Error: {e}", err=True)
        sys.exit(1)

    click.echo("✅ UAT Gateway: Healthy")


def main():
    """Main entry point for the CLI."""
    cli()


if __name__ == "__main__":
    main()
