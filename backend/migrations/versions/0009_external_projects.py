"""Add External Project Integration and Local Project Connector tables.

Revision ID: 0009_external_projects
Revises: 0008_phase13_assistant
Create Date: 2026-12-02 16:23:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_external_projects"
down_revision: str | None = "0008_phase13_assistant"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create external_projects, external_project_files, and project_connector_sessions."""
    op.create_table(
        "external_projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("connection_type", sa.String(length=32), nullable=False),
        sa.Column("root_path", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("read_only", sa.Boolean(), nullable=False),
        sa.Column("consent_granted", sa.Boolean(), nullable=False),
        sa.Column("detected_stack_json", sa.JSON(), nullable=False),
        sa.Column("git_summary_json", sa.JSON(), nullable=False),
        sa.Column("telemetry_config_json", sa.JSON(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_external_projects_workspace_id"), "external_projects", ["workspace_id"]
    )
    op.create_index(op.f("ix_external_projects_status"), "external_projects", ["status"])

    op.create_table(
        "external_project_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("external_project_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("relative_path", sa.String(length=512), nullable=False),
        sa.Column("language", sa.String(length=48), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("symbols_json", sa.JSON(), nullable=False),
        sa.Column("redacted_content", sa.Text(), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["external_project_id"], ["external_projects.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_external_project_files_external_project_id"),
        "external_project_files",
        ["external_project_id"],
    )
    op.create_index(
        op.f("ix_external_project_files_relative_path"),
        "external_project_files",
        ["relative_path"],
    )

    op.create_table(
        "project_connector_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("holder_id", sa.String(length=128), nullable=False),
        sa.Column("host_os", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("allowed_roots_json", sa.JSON(), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_project_connector_sessions_workspace_id"),
        "project_connector_sessions",
        ["workspace_id"],
    )


def downgrade() -> None:
    """Drop external project tables."""
    op.drop_table("project_connector_sessions")
    op.drop_table("external_project_files")
    op.drop_table("external_projects")
