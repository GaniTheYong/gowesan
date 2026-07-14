"""community v2 upgrade — add slug, city, bike_types, reason, status, etc.

Revision ID: 48bd15fcd5e6
Revises: 47bd14fcd4e5
Create Date: 2026-06-12 05:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '48bd15fcd5e6'
down_revision = '47bd14fcd4e5'
branch_labels = None
depends_on = None


def upgrade():
    # === communities ===
    with op.batch_alter_table('communities', schema=None) as batch_op:
        batch_op.add_column(sa.Column('slug', sa.String(120), nullable=True))
        batch_op.add_column(sa.Column('city', sa.String(100), nullable=True))
        batch_op.add_column(sa.Column('bike_types', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('social_media', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('schedule', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('estimated_members', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('contact_person_name', sa.String(100), nullable=True))
        batch_op.add_column(sa.Column('contact_person_phone', sa.String(20), nullable=True))
        batch_op.add_column(sa.Column('is_public', sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(), nullable=True))
        batch_op.alter_column('type', existing_type=sa.String(10), nullable=True)

    # Fill existing rows
    op.execute("UPDATE communities SET slug = regexp_replace(lower(name), '[^a-z0-9]+', '-', 'g') WHERE slug IS NULL")
    op.execute("UPDATE communities SET is_public = TRUE WHERE is_public IS NULL")

    with op.batch_alter_table('communities', schema=None) as batch_op:
        batch_op.alter_column('slug', existing_type=sa.String(120), nullable=False)
        batch_op.create_unique_constraint('uq_community_slug', ['slug'])

    # === community_members ===
    with op.batch_alter_table('community_members', schema=None) as batch_op:
        batch_op.add_column(sa.Column('reason', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('status', sa.String(10), nullable=True))

    op.execute("UPDATE community_members SET status = 'approved' WHERE status IS NULL")


def downgrade():
    with op.batch_alter_table('community_members', schema=None) as batch_op:
        batch_op.drop_column('status')
        batch_op.drop_column('reason')

    with op.batch_alter_table('communities', schema=None) as batch_op:
        batch_op.drop_constraint('uq_community_slug', type_='unique')
        batch_op.drop_column('updated_at')
        batch_op.drop_column('is_public')
        batch_op.drop_column('contact_person_phone')
        batch_op.drop_column('contact_person_name')
        batch_op.drop_column('estimated_members')
        batch_op.drop_column('schedule')
        batch_op.drop_column('social_media')
        batch_op.drop_column('bike_types')
        batch_op.drop_column('city')
        batch_op.drop_column('slug')
