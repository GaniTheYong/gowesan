"""place — add province, city columns

Revision ID: 50bd17fcd7e8
Revises: 49bd16fcd6e7
Create Date: 2026-06-17 12:45:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '50bd17fcd7e8'
down_revision = '49bd16fcd6e7'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('places', schema=None) as batch_op:
        batch_op.add_column(sa.Column('province', sa.String(100), nullable=True))
        batch_op.add_column(sa.Column('city', sa.String(100), nullable=True))

def downgrade():
    with op.batch_alter_table('places', schema=None) as batch_op:
        batch_op.drop_column('city')
        batch_op.drop_column('province')
