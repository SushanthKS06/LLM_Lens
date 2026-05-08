# db/postgres/alembic/versions/003_init_prompt_versions.py
# Migration: prompt_versions table
# Dependencies: sqlalchemy, alembic

"""init prompt_versions

Revision ID: 003
Revises: 002
Create Date: 2024-01-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '003'
down_revision: Union[str, None] = '002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'prompt_versions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('projects.id'), nullable=False),
        sa.Column('version_hash', sa.Text(), nullable=False),
        sa.Column('prompt_text', sa.Text(), nullable=False),
        sa.Column('similarity_to_prev', sa.Float()),
        sa.Column('avg_quality_score', sa.Float()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
    )
    op.create_index('ix_prompt_versions_version_hash', 'prompt_versions', ['version_hash'])
    op.create_index('idx_prompt_versions_project_created', 'prompt_versions', ['project_id', 'created_at'])


def downgrade() -> None:
    op.drop_table('prompt_versions')
