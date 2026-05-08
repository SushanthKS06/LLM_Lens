# db/postgres/alembic/versions/004_init_response_embeddings.py
# Migration: response_embeddings and clusters tables with pgvector
# Dependencies: sqlalchemy, alembic, pgvector

"""init response_embeddings with pgvector

Revision ID: 004
Revises: 003
Create Date: 2024-01-04 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '004'
down_revision: Union[str, None] = '003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable pgvector extension
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    
    # Create response_embeddings table
    op.create_table(
        'response_embeddings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('event_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('projects.id'), nullable=False),
        sa.Column('embedding', sa.Column('vector', None), nullable=False),
        sa.Column('cluster_id', sa.Integer()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
    )
    
    # Create IVFFlat index for vector similarity search
    op.execute('''
        CREATE INDEX IF NOT EXISTS idx_response_embeddings_vector 
        ON response_embeddings 
        USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100)
    ''')
    
    op.create_index('idx_response_embeddings_project_cluster', 'response_embeddings', ['project_id', 'cluster_id'])
    op.create_index('idx_response_embeddings_event_id', 'response_embeddings', ['event_id'])
    
    # Create clusters table
    op.create_table(
        'clusters',
        sa.Column('cluster_id', sa.Integer(), primary_key=True),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('projects.id'), nullable=False),
        sa.Column('label', sa.Text(), nullable=False),
        sa.Column('failure_type', sa.Text(), nullable=False),
        sa.Column('severity', sa.Text(), nullable=False),
        sa.Column('count', sa.Integer(), server_default='0'),
        sa.Column('avg_quality_score', sa.Float()),
        sa.Column('sample_prompts', sa.Text()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
    )
    op.create_index('idx_clusters_project_severity', 'clusters', ['project_id', 'severity'])


def downgrade() -> None:
    op.drop_table('clusters')
    op.drop_table('response_embeddings')
