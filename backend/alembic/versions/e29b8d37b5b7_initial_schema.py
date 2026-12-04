"""initial_schema

Revision ID: e29b8d37b5b7
Revises:
Create Date: 2026-12-04 01:31:27.019914

Hand-reviewed after autogenerate:
- Added `from sqlalchemy import Text` (used in ARRAY variant).
- Fixed check-constraint names (naming convention + short slug → correct ck_ prefix).
- Added Postgres-only GIN index on movies.genres (dialect-guarded).
- Added lower() functional unique indexes on users.username / users.email (Postgres only;
  SQLite can't create expression-based indexes via batch_alter so they are skipped there).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e29b8d37b5b7'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgresql() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('contact_messages',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('topic', sa.String(length=50), nullable=False),
    sa.Column('message', sa.String(length=5000), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_contact_messages'))
    )

    op.create_table('movies',
    sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('year', sa.Integer(), nullable=True),
    sa.Column('genres', sa.JSON().with_variant(postgresql.ARRAY(Text()), 'postgresql'), nullable=True),
    sa.Column('plot', sa.Text(), nullable=True),
    sa.Column('poster_path', sa.String(length=500), nullable=True),
    sa.Column('imdb_id', sa.String(length=20), nullable=True),
    sa.Column('tmdb_id', sa.Integer(), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_movies')),
    sa.UniqueConstraint('tmdb_id', name=op.f('uq_movies_tmdb_id'))
    )
    with op.batch_alter_table('movies', schema=None) as batch_op:
        batch_op.create_index('ix_movies_year', ['year'], unique=False)

    # Postgres-only GIN index for fast genre array containment queries.
    if _is_postgresql():
        op.execute(
            "CREATE INDEX ix_movies_genres_gin ON movies USING gin (genres)"
        )

    op.create_table('users',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('display_name', sa.String(length=50), nullable=False),
    sa.Column('username', sa.String(length=30), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('profile_complete', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users'))
    )
    # Case-insensitive unique indexes and username regex CHECK are Postgres-only;
    # Pydantic validates format on all dialects.
    if _is_postgresql():
        op.execute(
            "CREATE UNIQUE INDEX uq_users_username_lower ON users (lower(username))"
        )
        op.execute(
            "CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email))"
        )
        op.execute(
            "ALTER TABLE users ADD CONSTRAINT ck_users_username_format "
            "CHECK (username ~ '^[a-z0-9_]{3,30}$')"
        )

    op.create_table('interactions',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), autoincrement=True, nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('movie_id', sa.Integer(), nullable=False),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('value', sa.SmallInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("type IN ('view', 'rate', 'watchlist')", name=op.f('ck_interactions_type')),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_interactions_movie_id_movies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_interactions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_interactions'))
    )
    with op.batch_alter_table('interactions', schema=None) as batch_op:
        batch_op.create_index('ix_interactions_movie_type', ['movie_id', 'type'], unique=False)
        batch_op.create_index('ix_interactions_user_created', ['user_id', 'created_at'], unique=False)

    op.create_table('profile_favourites',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('movie_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_profile_favourites_movie_id_movies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_profile_favourites_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'movie_id', name=op.f('pk_profile_favourites'))
    )

    op.create_table('profiles',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('age_group', sa.String(length=20), nullable=False),
    sa.Column('gender', sa.String(length=20), nullable=True),
    sa.Column('occupation', sa.String(length=50), nullable=True),
    sa.Column('genres', sa.JSON().with_variant(postgresql.ARRAY(Text()), 'postgresql'), nullable=True),
    sa.Column('description', sa.String(length=500), nullable=True),
    sa.CheckConstraint("age_group IN ('under_18', '18_24', '25_34', '35_44', '45_49', '50_plus')", name=op.f('ck_profiles_age_group')),
    sa.CheckConstraint("gender IS NULL OR gender IN ('female', 'male', 'prefer_not_to_say')", name=op.f('ck_profiles_gender')),
    sa.CheckConstraint("occupation IS NULL OR occupation IN ('other', 'academic/educator', 'artist', 'clerical/admin', 'college/grad student', 'customer service', 'doctor/health care', 'executive/managerial', 'farmer', 'homemaker', 'K-12 student', 'lawyer', 'programmer', 'retired', 'sales/marketing', 'scientist', 'self-employed', 'technician/engineer', 'tradesman/craftsman', 'unemployed', 'writer')", name=op.f('ck_profiles_occupation')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_profiles_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_profiles'))
    )

    op.create_table('ratings',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('movie_id', sa.Integer(), nullable=False),
    sa.Column('value', sa.SmallInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint('value BETWEEN 1 AND 5', name=op.f('ck_ratings_value_range')),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_ratings_movie_id_movies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_ratings_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ratings')),
    sa.UniqueConstraint('user_id', 'movie_id', name='uq_ratings_user_movie')
    )
    with op.batch_alter_table('ratings', schema=None) as batch_op:
        batch_op.create_index('ix_ratings_movie', ['movie_id'], unique=False)
        batch_op.create_index('ix_ratings_user_updated', ['user_id', 'updated_at'], unique=False)

    op.create_table('sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_sessions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sessions')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_sessions_token_hash'))
    )
    with op.batch_alter_table('sessions', schema=None) as batch_op:
        batch_op.create_index('ix_sessions_expires_at', ['expires_at'], unique=False)
        batch_op.create_index('ix_sessions_token_hash', ['token_hash'], unique=True)

    op.create_table('watchlist',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('movie_id', sa.Integer(), nullable=False),
    sa.Column('added_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_watchlist_movie_id_movies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_watchlist_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'movie_id', name=op.f('pk_watchlist'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('watchlist')

    with op.batch_alter_table('sessions', schema=None) as batch_op:
        batch_op.drop_index('ix_sessions_token_hash')
        batch_op.drop_index('ix_sessions_expires_at')
    op.drop_table('sessions')

    with op.batch_alter_table('ratings', schema=None) as batch_op:
        batch_op.drop_index('ix_ratings_user_updated')
        batch_op.drop_index('ix_ratings_movie')
    op.drop_table('ratings')

    op.drop_table('profiles')
    op.drop_table('profile_favourites')

    with op.batch_alter_table('interactions', schema=None) as batch_op:
        batch_op.drop_index('ix_interactions_user_created')
        batch_op.drop_index('ix_interactions_movie_type')
    op.drop_table('interactions')

    if _is_postgresql():
        op.execute("DROP INDEX IF EXISTS uq_users_email_lower")
        op.execute("DROP INDEX IF EXISTS uq_users_username_lower")
        op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_username_format")
    op.drop_table('users')

    if _is_postgresql():
        op.execute("DROP INDEX IF EXISTS ix_movies_genres_gin")
    with op.batch_alter_table('movies', schema=None) as batch_op:
        batch_op.drop_index('ix_movies_year')
    op.drop_table('movies')

    op.drop_table('contact_messages')
