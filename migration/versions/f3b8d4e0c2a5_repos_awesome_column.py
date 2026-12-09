"""awesome column for repos

Revision ID: f3b8d4e0c2a5
Revises: e2a7c3d9b1f4
Create Date: 2026-12-09 15:05:00.000000

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.sql import expression

revision = 'f3b8d4e0c2a5'
down_revision = 'e2a7c3d9b1f4'
branch_labels = None
depends_on = None

# the same rule as gitmostwanted.lib.awesome.is_awesome_list, applied to existing rows
BACKFILL = """
    UPDATE repos SET awesome = 1
    WHERE id IN (SELECT repo_id FROM repos_topics WHERE title = 'awesome-list')
        OR (
            LOWER(name) LIKE 'awesome%' AND (
                language IS NULL OR language = ''
                OR id IN (SELECT repo_id FROM repos_topics WHERE title = 'awesome')
            )
        )
"""


def upgrade():
    op.add_column(
        'repos',
        sa.Column('awesome', sa.Boolean(), nullable=False, server_default=expression.false())
    )
    op.create_index(op.f('ix_repos_awesome'), 'repos', ['awesome'])
    op.execute(BACKFILL)


def downgrade():
    op.drop_index(op.f('ix_repos_awesome'), table_name='repos')
    op.drop_column('repos', 'awesome')
