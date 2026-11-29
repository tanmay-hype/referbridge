"""Add candidate/referrer onboarding and verified company domains.

Revision ID: 20261129_0002
Revises: 20261129_0001
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261129_0002"
down_revision: str | None = "20261129_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "email_tokens",
        sa.Column("target_email", sa.String(length=320), nullable=True),
    )
    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("headline", sa.String(length=180), nullable=False),
        sa.Column("location", sa.String(length=120), nullable=True),
        sa.Column("years_experience", sa.Integer(), nullable=True),
        sa.Column("target_roles", sa.JSON(), nullable=False),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("discovery_consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "identity_reveal_consent_at", sa.DateTime(timezone=True), nullable=True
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
        sa.CheckConstraint(
            "years_experience IS NULL OR years_experience BETWEEN 0 AND 70",
            name="ck_candidate_profiles_years_experience_range",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_candidate_profiles_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_candidate_profiles"),
        sa.UniqueConstraint("user_id", name="uq_candidate_profiles_user_id"),
    )
    op.create_index("ix_candidate_profiles_user_id", "candidate_profiles", ["user_id"])

    op.create_table(
        "companies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_companies"),
    )
    op.create_table(
        "company_domains",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("domain", sa.String(length=253), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_company_domains_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_company_domains"),
        sa.UniqueConstraint("domain", name="uq_company_domains_domain"),
    )
    op.create_index("ix_company_domains_company_id", "company_domains", ["company_id"])

    op.create_table(
        "referrer_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("job_title", sa.String(length=120), nullable=False),
        sa.Column("company_name", sa.String(length=160), nullable=False),
        sa.Column("work_email", sa.String(length=320), nullable=False),
        sa.Column("company_domain", sa.String(length=253), nullable=False),
        sa.Column("company_domain_id", sa.Uuid(), nullable=True),
        sa.Column("work_email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paused", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "monthly_request_quota",
            sa.Integer(),
            server_default="5",
            nullable=False,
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
        sa.CheckConstraint(
            "monthly_request_quota BETWEEN 1 AND 100",
            name="ck_referrer_profiles_monthly_request_quota_range",
        ),
        sa.ForeignKeyConstraint(
            ["company_domain_id"],
            ["company_domains.id"],
            name="fk_referrer_profiles_company_domain_id_company_domains",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_referrer_profiles_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_referrer_profiles"),
        sa.UniqueConstraint("user_id", name="uq_referrer_profiles_user_id"),
    )
    op.create_index(
        "ix_referrer_profiles_company_domain_id",
        "referrer_profiles",
        ["company_domain_id"],
    )
    op.create_index("ix_referrer_profiles_user_id", "referrer_profiles", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_referrer_profiles_user_id", table_name="referrer_profiles")
    op.drop_index(
        "ix_referrer_profiles_company_domain_id", table_name="referrer_profiles"
    )
    op.drop_table("referrer_profiles")
    op.drop_index("ix_company_domains_company_id", table_name="company_domains")
    op.drop_table("company_domains")
    op.drop_table("companies")
    op.drop_index("ix_candidate_profiles_user_id", table_name="candidate_profiles")
    op.drop_table("candidate_profiles")
    op.drop_column("email_tokens", "target_email")
