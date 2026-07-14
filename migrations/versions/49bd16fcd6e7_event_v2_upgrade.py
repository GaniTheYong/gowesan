"""event v2 — add community_id, poster_url

Revision ID: 49bd16fcd6e7
Revises: 48bd15fcd5e6
Create Date: 2026-06-12 06:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '49bd16fcd6e7'
down_revision = '48bd15fcd5e6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.add_column(sa.Column('community_id', sa.String(36), nullable=True))
        batch_op.add_column(sa.Column('poster_url', sa.String(500), nullable=True))
        batch_op.create_foreign_key('fk_event_community', 'communities', ['community_id'], ['id'])

    # Update existing events: "internal" → "community" (or keep as-is if none)
    op.execute("UPDATE events SET event_type = 'community' WHERE event_type = 'internal'")

def downgrade():
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.drop_constraint('fk_event_community', type_='foreignkey')
        batch_op.drop_column('poster_url')
        batch_op.drop_column('community_id')
