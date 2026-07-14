"""add video_url to place

Revision ID: 47bd14fcd4e5
Revises: 46ac13fdb0d3
Create Date: 2026-06-12 04:33:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '47bd14fcd4e5'
down_revision = '46ac13fdb0d3'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('places', schema=None) as batch_op:
        batch_op.add_column(sa.Column('video_url', sa.String(500), nullable=True))


def downgrade():
    with op.batch_alter_table('places', schema=None) as batch_op:
        batch_op.drop_column('video_url')
