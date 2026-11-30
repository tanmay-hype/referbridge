"""Persist candidate/referrer choice at signup.

Revision ID: 20261130_0007
Revises: 20261130_0006
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0007"
down_revision: str | None = "20261130_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "signup_role",
            sa.String(length=16),
            server_default="candidate",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "signup_role_valid",
        "users",
        "signup_role IN ('candidate', 'referrer')",
    )
    op.execute(
        """
        UPDATE users
        SET signup_role = 'referrer'
        WHERE EXISTS (
            SELECT 1
            FROM referrer_profiles
            WHERE referrer_profiles.user_id = users.id
        )
        AND NOT EXISTS (
            SELECT 1
            FROM candidate_profiles
            WHERE candidate_profiles.user_id = users.id
        )
        """
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_signup_role_valid", "users", type_="check")
    op.drop_column("users", "signup_role")
