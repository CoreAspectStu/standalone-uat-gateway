"""Create conditional journey testing models

Revision ID: 003_create_conditional
Revises: 002_create_steps_and_test_runs
Create Date: 2026-02-04

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '003_create_conditional'
down_revision = '002_create_steps_and_test_runs'
branch_labels = None
depends_on = None


def upgrade():
    # Create conditional_branches table
    op.create_table(
        'conditional_branches',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('journey_id', postgresql.UUID(as_uuid=True), postgresql.ForeignKey('journeys.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('condition', sa.Text(), nullable=False),
        sa.Column('priority', sa.Integer(), default=0),
        sa.Column('target_steps', postgresql.JSON(), nullable=True),
        sa.Column('skip_steps', postgresql.JSON(), nullable=True),
        sa.Column('override_data', postgresql.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index(op.f('ix_conditional_branches_journey_id'), 'conditional_branches', ['journey_id'], unique=False)

    # Create test_scenarios table
    op.create_table(
        'test_scenarios',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), postgresql.ForeignKey('projects.id', ondelete='CASCADE'), nullable=False),
        sa.Column('journey_id', postgresql.UUID(as_uuid=True), postgresql.ForeignKey('journeys.id', ondelete='CASCADE'), nullable=True),
        sa.Column('name', sa.String(500), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', sa.String(50), nullable=False),
        sa.Column('branch_combinations', postgresql.JSON(), nullable=False),
        sa.Column('test_data', postgresql.JSON(), nullable=True),
        sa.Column('last_run_id', postgresql.UUID(as_uuid=True), postgresql.ForeignKey('test_runs.id'), nullable=True),
        sa.Column('last_run_status', sa.String(50), nullable=True),
        sa.Column('last_run_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index(op.f('ix_test_scenarios_project_id'), 'test_scenarios', ['project_id'], unique=False)
    op.create_index(op.f('ix_test_scenarios_journey_id'), 'test_scenarios', ['journey_id'], unique=False)

    # Create test_data_sets table
    op.create_table(
        'test_data_sets',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), postgresql.ForeignKey('projects.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(255), nullable=False, unique=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('version', sa.String(50), nullable=True),
        sa.Column('data', postgresql.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index(op.f('ix_test_data_sets_project_id'), 'test_data_sets', ['project_id'], unique=False)

    # Create scenario_test_runs table
    op.create_table(
        'scenario_test_runs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('scenario_id', postgresql.UUID(as_uuid=True), postgresql.ForeignKey('test_scenarios.id', ondelete='CASCADE'), nullable=False),
        sa.Column('test_run_id', postgresql.UUID(as_uuid=True), postgresql.ForeignKey('test_runs.id', ondelete='CASCADE'), nullable=False),
        sa.Column('status', sa.String(50), nullable=False),
        sa.Column('duration_seconds', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index(op.f('ix_scenario_test_runs_scenario_id'), 'scenario_test_runs', ['scenario_id'], unique=False)
    op.create_index(op.f('ix_scenario_test_runs_test_run_id'), 'scenario_test_runs', ['test_run_id'], unique=False)


def downgrade():
    op.drop_table('scenario_test_runs')
    op.drop_table('test_data_sets')
    op.drop_table('test_scenarios')
    op.drop_table('conditional_branches')
