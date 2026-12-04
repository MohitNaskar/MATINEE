"""add_tmdb_status_columns

Revision ID: a1b2c3d4e5f6
Revises: e29b8d37b5b7
Create Date: 2026-12-04 12:00:00.000000

Adds tmdb_status and tmdb_checked_at to the movies table to track the
state of offline TMDB enrichment runs.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = 'e29b8d37b5b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add tmdb_status and tmdb_checked_at to movies."""
    with op.batch_alter_table('movies', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('tmdb_status', sa.String(length=20), nullable=True)
        )
        batch_op.add_column(
            sa.Column('tmdb_checked_at', sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    """Remove tmdb_status and tmdb_checked_at from movies."""
    with op.batch_alter_table('movies', schema=None) as batch_op:
        batch_op.drop_column('tmdb_checked_at')
        batch_op.drop_column('tmdb_status')
