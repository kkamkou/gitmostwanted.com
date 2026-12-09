"""index on repos full_name

Revision ID: e2a7c3d9b1f4
Revises: c4b1e2f7a9d3
Create Date: 2026-12-09 15:00:00.000000

"""
from alembic import op

revision = 'e2a7c3d9b1f4'
down_revision = 'c4b1e2f7a9d3'
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(op.f('ix_repos_full_name'), 'repos', ['full_name'])


def downgrade():
    op.drop_index(op.f('ix_repos_full_name'), table_name='repos')
