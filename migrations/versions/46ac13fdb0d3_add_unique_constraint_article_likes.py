"""add unique constraint article_likes

Revision ID: 46ac13fdb0d3
Revises: 85af305e1ec0
Create Date: 2026-06-12 02:35:53.336000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '46ac13fdb0d3'
down_revision = '85af305e1ec0'
branch_labels = None
depends_on = None


def upgrade():
    # Remove duplicate likes before adding unique constraint
    op.execute("""
        DELETE FROM article_likes a
        USING article_likes b
        WHERE a.user_id = b.user_id AND a.article_id = b.article_id AND a.id > b.id
    """)
    with op.batch_alter_table('article_likes', schema=None) as batch_op:
        batch_op.create_unique_constraint('uq_article_like', ['user_id', 'article_id'])


def downgrade():
    with op.batch_alter_table('article_likes', schema=None) as batch_op:
        batch_op.drop_constraint('uq_article_like', type_='unique')
