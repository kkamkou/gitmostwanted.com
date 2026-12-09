"""cascade delete for quarterly and yearly reports

Revision ID: c4b1e2f7a9d3
Revises: 94640e50f7fa
Create Date: 2026-12-08 22:00:00.000000

"""
from alembic import op

revision = 'c4b1e2f7a9d3'
down_revision = '94640e50f7fa'
branch_labels = None
depends_on = None

TABLES = ('report_all_quarterly', 'report_all_yearly')


def upgrade():
    for table in TABLES:
        name = '{}_ibfk_1'.format(table)
        op.drop_constraint(name, table, type_='foreignkey')
        op.create_foreign_key(name, table, 'repos', ['id'], ['id'], ondelete='CASCADE')


def downgrade():
    for table in TABLES:
        name = '{}_ibfk_1'.format(table)
        op.drop_constraint(name, table, type_='foreignkey')
        op.create_foreign_key(name, table, 'repos', ['id'], ['id'])
