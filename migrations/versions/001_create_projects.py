"""Create projects table

Revision ID: 001_create_projects
Revises:
Create Date: 2026-02-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '001_create_projects'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create projects and specs tables."""
    # Create projects table
    op.create_table(
        'projects',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_projects_name'), 'projects', ['name'], unique=False)

    # Create specs table
    op.create_table(
        'specs',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('project_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('format', sa.Enum('markdown', 'xml', 'yaml', name='specformat'), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('parsed_data', sa.Text(), nullable=True),
        sa.Column('version', sa.String(length=50), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_specs_project_id_projects')),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_specs_project_id'), 'specs', ['project_id'], unique=False)

    # Create journeys table
    op.create_table(
        'journeys',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('spec_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('steps', sa.JSON(), nullable=False),
        sa.Column('branches', sa.JSON(), nullable=True),
        sa.Column('status', sa.Enum('active', 'archived', 'draft', name='journeystatus'), nullable=False),
        sa.Column('priority', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['spec_id'], ['specs.id'], name=op.f('fk_journeys_spec_id_specs')),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_journeys_spec_id'), 'journeys', ['spec_id'], unique=False)

    # Create test_runs table
    op.create_table(
        'test_runs',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('project_id', sa.UUID(), nullable=False),
        sa.Column('journey_id', sa.UUID(), nullable=False),
        sa.Column('status', sa.Enum('pending', 'running', 'passed', 'failed', 'skipped', 'error', name='testrunstatus'), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('duration_seconds', sa.Float(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('error_stack', sa.Text(), nullable=True),
        sa.Column('step_results', sa.JSON(), nullable=True),
        sa.Column('screenshots', sa.JSON(), nullable=True),
        sa.Column('video_path', sa.Text(), nullable=True),
        sa.Column('trace_path', sa.Text(), nullable=True),
        sa.Column('browser', sa.String(length=50), nullable=True),
        sa.Column('viewport', sa.String(length=50), nullable=True),
        sa.Column('base_url', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('triggered_by', sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(['journey_id'], ['journeys.id'], name=op.f('fk_test_runs_journey_id_journeys')),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_test_runs_project_id_projects')),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_test_runs_journey_id'), 'test_runs', ['journey_id'], unique=False)
    op.create_index(op.f('ix_test_runs_project_id'), 'test_runs', ['project_id'], unique=False)


def downgrade() -> None:
    """Drop all tables."""
    op.drop_index(op.f('ix_test_runs_project_id'), table_name='test_runs')
    op.drop_index(op.f('ix_test_runs_journey_id'), table_name='test_runs')
    op.drop_table('test_runs')

    op.drop_index(op.f('ix_journeys_spec_id'), table_name='journeys')
    op.drop_table('journeys')

    op.drop_index(op.f('ix_specs_project_id'), table_name='specs')
    op.drop_table('specs')

    op.drop_index(op.f('ix_projects_name'), table_name='projects')
    op.drop_table('projects')
