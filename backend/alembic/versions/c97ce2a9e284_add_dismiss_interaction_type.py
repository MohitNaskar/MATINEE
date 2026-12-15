"""add_dismiss_interaction_type

Revision ID: c97ce2a9e284
Revises: a1b2c3d4e5f6
Create Date: 2026-12-15 23:35:44.943402

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c97ce2a9e284'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE interactions DROP CONSTRAINT ck_interactions_type")
    op.execute("ALTER TABLE interactions ADD CONSTRAINT ck_interactions_type CHECK (type IN ('view', 'rate', 'watchlist', 'dismiss'))")


def downgrade() -> None:
    op.execute("ALTER TABLE interactions DROP CONSTRAINT ck_interactions_type")
    op.execute("ALTER TABLE interactions ADD CONSTRAINT ck_interactions_type CHECK (type IN ('view', 'rate', 'watchlist'))")
