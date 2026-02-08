"""Create steps, step_results tables and update test_runs

Revision ID: 002
Revises: 001
Create Date: 2026-02-04

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade():
    """Create steps and step_results tables, update test_runs table."""

    # Create steps table
    op.create_table(
        'steps',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('journey_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(['journey_id'], ['journeys.id'], ondelete='CASCADE'),
        sa.Column('step_number', sa.Integer(), nullable=False),
        sa.Column('description', sa.String(500), nullable=False),
        sa.Column('action', sa.String(50), nullable=False),
        sa.Column('target', sa.String(500), nullable=True),
        sa.Column('value', sa.Text(), nullable=True),
        sa.Column('timeout', sa.Integer(), default=5000),
        sa.Column('expected_result', sa.String(500), nullable=True),
        sa.Column('expected_text', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
    )
    op.create_index('ix_steps_id', 'steps', ['id'])
    op.create_index('ix_steps_journey_id', 'steps', ['journey_id'])

    # Create step_results table
    op.create_table(
        'step_results',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('test_run_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('step_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(['test_run_id'], ['test_runs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['step_id'], ['steps.id'], ondelete='CASCADE'),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('duration_seconds', sa.Float(), nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('error_stack', sa.Text(), nullable=True),
        sa.Column('screenshot_path', sa.String(500), nullable=True),
        sa.Column('retry_count', sa.Integer(), default=0, nullable=False),  # Story 2.8
        sa.Column('flaky', sa.Boolean(), default=False, nullable=False),  # Story 2.8
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
    )
    op.create_index('ix_step_results_id', 'step_results', ['id'])
    op.create_index('ix_step_results_test_run_id', 'step_results', ['test_run_id'])
    op.create_index('ix_step_results_step_id', 'step_results', ['step_id'])

    # Update test_runs table - add new columns
    # First, add new columns that don't conflict
    op.add_column('test_runs', sa.Column('spec_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('test_runs', sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')))
    op.add_column('test_runs', sa.Column('started_at', sa.DateTime(), nullable=True))
    op.add_column('test_runs', sa.Column('current_step_description', sa.String(500), nullable=True))
    op.add_column('test_runs', sa.Column('steps_completed', sa.Integer(), default=0, nullable=False))
    op.add_column('test_runs', sa.Column('error_stack', sa.Text(), nullable=True))
    op.add_column('test_runs', sa.Column('base_url', sa.String(500), nullable=True))
    op.add_column('test_runs', sa.Column('headless', sa.Boolean(), default=True, nullable=False))
    op.add_column('test_runs', sa.Column('viewport', sa.String(50), default='1920x1080', nullable=True))
    op.add_column('test_runs', sa.Column('video_path', sa.Text(), nullable=True))
    op.add_column('test_runs', sa.Column('trace_path', sa.Text(), nullable=True))
    op.add_column('test_runs', sa.Column('retry_count', sa.Integer(), default=0, nullable=False))
    op.add_column('test_runs', sa.Column('max_retries', sa.Integer(), default=0, nullable=False))
    op.add_column('test_runs', sa.Column('triggered_by', sa.String(100), default='manual', nullable=True))
    op.add_column('test_runs', sa.Column('callback_url', sa.String(500), nullable=True))

    # Create foreign key for spec_id
    op.create_foreign_key(
        'test_runs_spec_id_fkey', 'test_runs', 'specs',
        ['spec_id'], ['id'], ondelete='CASCADE'
    )
    op.create_index('ix_test_runs_spec_id', 'test_runs', ['spec_id'])

    # Update the status enum values - need to modify existing data
    # Old: PENDING, RUNNING, PASSED, FAILED, SKIPPED, ERROR
    # New: QUEUED, RUNNING, COMPLETED, FAILED, STOPPED
    op.execute("UPDATE test_runs SET status = 'queued' WHERE status = 'pending'")
    op.execute("UPDATE test_runs SET status = 'completed' WHERE status = 'passed'")
    op.execute("UPDATE test_runs SET status = 'failed' WHERE status IN ('failed', 'error')")

    # Make journey_id nullable (test can now run all journeys in a spec)
    op.alter_column('test_runs', 'journey_id', nullable=True)


def downgrade():
    """Drop steps and step_results tables, revert test_runs changes."""

    # Drop new foreign key and index
    op.drop_index('ix_test_runs_spec_id', 'test_runs')
    op.drop_constraint('test_runs_spec_id_fkey', 'test_runs', type_='foreignkey')

    # Remove new columns from test_runs
    op.drop_column('test_runs', 'callback_url')
    op.drop_column('test_runs', 'triggered_by')
    op.drop_column('test_runs', 'max_retries')
    op.drop_column('test_runs', 'retry_count')
    op.drop_column('test_runs', 'trace_path')
    op.drop_column('test_runs', 'video_path')
    op.drop_column('test_runs', 'viewport')
    op.drop_column('test_runs', 'headless')
    op.drop_column('test_runs', 'base_url')
    op.drop_column('test_runs', 'error_stack')
    op.drop_column('test_runs', 'steps_completed')
    op.drop_column('test_runs', 'current_step_description')
    op.drop_column('test_runs', 'started_at')
    op.drop_column('test_runs', 'created_at')
    op.drop_column('test_runs', 'spec_id')

    # Revert status enum changes
    op.execute("UPDATE test_runs SET status = 'pending' WHERE status = 'queued'")
    op.execute("UPDATE test_runs SET status = 'passed' WHERE status = 'completed'")

    # Make journey_id not nullable again
    op.alter_column('test_runs', 'journey_id', nullable=False)

    # Drop step_results table
    op.drop_index('ix_step_results_step_id', 'step_results')
    op.drop_index('ix_step_results_test_run_id', 'step_results')
    op.drop_index('ix_step_results_id', 'step_results')
    op.drop_table('step_results')

    # Drop steps table
    op.drop_index('ix_steps_journey_id', 'steps')
    op.drop_index('ix_steps_id', 'steps')
    op.drop_table('steps')
