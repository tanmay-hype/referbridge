"""Add blind discovery aliases and referral requests.

Revision ID: 20261129_0003
Revises: 20261129_0002
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261129_0003"
down_revision: str | None = "20261129_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "candidate_profiles",
        sa.Column("public_alias", sa.String(length=42), nullable=True),
    )
    op.add_column(
        "referrer_profiles",
        sa.Column("public_alias", sa.String(length=42), nullable=True),
    )
    op.execute(
        "UPDATE candidate_profiles "
        "SET public_alias = 'candidate-' || replace(id::text, '-', '')"
    )
    op.execute(
        "UPDATE referrer_profiles "
        "SET public_alias = 'referrer-' || replace(id::text, '-', '')"
    )
    op.alter_column("candidate_profiles", "public_alias", nullable=False)
    op.alter_column("referrer_profiles", "public_alias", nullable=False)
    op.create_unique_constraint(
        "uq_candidate_profiles_public_alias",
        "candidate_profiles",
        ["public_alias"],
    )
    op.create_unique_constraint(
        "uq_referrer_profiles_public_alias",
        "referrer_profiles",
        ["public_alias"],
    )
    op.create_table(
        "referral_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("candidate_profile_id", sa.Uuid(), nullable=False),
        sa.Column("referrer_profile_id", sa.Uuid(), nullable=False),
        sa.Column(
            "state", sa.String(length=16), server_default="pending", nullable=False
        ),
        sa.Column("target_role", sa.String(length=120), nullable=False),
        sa.Column("job_url", sa.String(length=2048), nullable=True),
        sa.Column("message", sa.String(length=1200), nullable=False),
        sa.Column(
            "identity_reveal_consented_at", sa.DateTime(timezone=True), nullable=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "state IN ('pending', 'accepted', 'declined', 'withdrawn')",
            name="ck_referral_requests_state_valid",
        ),
        sa.CheckConstraint(
            "length(message) >= 20 AND length(message) <= 1200",
            name="ck_referral_requests_message_length",
        ),
        sa.ForeignKeyConstraint(
            ["candidate_profile_id"],
            ["candidate_profiles.id"],
            name="fk_referral_requests_candidate_profile_id_candidate_profiles",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["referrer_profile_id"],
            ["referrer_profiles.id"],
            name="fk_referral_requests_referrer_profile_id_referrer_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_referral_requests"),
    )
    op.create_index(
        "ix_referral_requests_referrer_state_created",
        "referral_requests",
        ["referrer_profile_id", "state", "created_at"],
    )
    op.create_index(
        "ix_referral_requests_candidate_created",
        "referral_requests",
        ["candidate_profile_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_referral_requests_candidate_created", table_name="referral_requests"
    )
    op.drop_index(
        "ix_referral_requests_referrer_state_created",
        table_name="referral_requests",
    )
    op.drop_table("referral_requests")
    op.drop_constraint(
        "uq_referrer_profiles_public_alias",
        "referrer_profiles",
        type_="unique",
    )
    op.drop_constraint(
        "uq_candidate_profiles_public_alias",
        "candidate_profiles",
        type_="unique",
    )
    op.drop_column("referrer_profiles", "public_alias")
    op.drop_column("candidate_profiles", "public_alias")
