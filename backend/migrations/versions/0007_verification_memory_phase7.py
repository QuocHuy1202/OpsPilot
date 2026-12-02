"""Add Phase 7 Verification and Long-term Memory tables.

Revision ID: 0007_verification_memory_phase7
Revises: 0006_remediation_phase6
Create Date: 2026-12-02 13:35:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_verification_memory_phase7"
down_revision: str | None = "0006_remediation_phase6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create verification_runs, memory_records, and memory_feedback."""
    op.create_table(
        "verification_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.String(length=64), nullable=False),
        sa.Column("recovery_classification", sa.String(length=32), nullable=False),
        sa.Column("regression_classification", sa.String(length=32), nullable=False),
        sa.Column("critic_verdict", sa.String(length=32), nullable=False),
        sa.Column("eligible_for_closure", sa.Boolean(), nullable=False),
        sa.Column("report_json", sa.JSON(), nullable=False),
        sa.Column("initiated_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["initiated_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["investigation_id"], ["investigations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id"),
    )
    op.create_index(op.f("ix_verification_runs_run_id"), "verification_runs", ["run_id"])
    op.create_index(
        op.f("ix_verification_runs_workspace_id"), "verification_runs", ["workspace_id"]
    )
    op.create_index(
        op.f("ix_verification_runs_investigation_id"), "verification_runs", ["investigation_id"]
    )

    op.create_table(
        "memory_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("memory_id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("service_name", sa.String(length=128), nullable=False),
        sa.Column("memory_type", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("root_cause_summary", sa.Text(), nullable=False),
        sa.Column("remediation_action_id", sa.String(length=128), nullable=False),
        sa.Column("outcome_label", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("content_version", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("symptoms_json", sa.JSON(), nullable=False),
        sa.Column("provenance_json", sa.JSON(), nullable=False),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("last_validated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("memory_id"),
    )
    op.create_index(op.f("ix_memory_records_memory_id"), "memory_records", ["memory_id"])
    op.create_index(op.f("ix_memory_records_workspace_id"), "memory_records", ["workspace_id"])
    op.create_index(op.f("ix_memory_records_service_name"), "memory_records", ["service_name"])
    op.create_index(op.f("ix_memory_records_memory_type"), "memory_records", ["memory_type"])
    op.create_index(op.f("ix_memory_records_status"), "memory_records", ["status"])
    op.create_index(op.f("ix_memory_records_content_hash"), "memory_records", ["content_hash"])

    op.create_table(
        "memory_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("memory_id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("submitted_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_memory_feedback_memory_id"), "memory_feedback", ["memory_id"])
    op.create_index(op.f("ix_memory_feedback_workspace_id"), "memory_feedback", ["workspace_id"])


def downgrade() -> None:
    """Drop Phase 7 Verification and Memory tables."""
    op.drop_table("memory_feedback")
    op.drop_table("memory_records")
    op.drop_table("verification_runs")
