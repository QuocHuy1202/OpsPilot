"""Extend tool_calls for standalone REST, MCP, and LiteLLM executions.

Revision ID: 0003_tool_calls_phase3
Revises: 0002_sandbox_approvals
Create Date: 2026-12-02 02:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_tool_calls_phase3"
down_revision: str | Sequence[str] | None = "0002_sandbox_approvals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("tool_calls", "run_id", existing_type=sa.Uuid(as_uuid=True), nullable=True)
    op.add_column(
        "tool_calls",
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.add_column("tool_calls", sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("tool_calls", sa.Column("service_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("tool_calls", sa.Column("incident_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column(
        "tool_calls",
        sa.Column(
            "caller_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "tool_calls",
        sa.Column("tool_version", sa.String(length=16), nullable=False, server_default="1.0.0"),
    )
    op.add_column(
        "tool_calls",
        sa.Column("execution_source", sa.String(length=24), nullable=False, server_default="rest"),
    )
    op.add_column(
        "tool_calls",
        sa.Column("output_summary", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.add_column("tool_calls", sa.Column("error_code", sa.String(length=64), nullable=True))
    op.add_column("tool_calls", sa.Column("error_message", sa.Text(), nullable=True))
    op.add_column(
        "tool_calls",
        sa.Column("evidence_refs", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "tool_calls",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "tool_calls",
        sa.Column("truncated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "tool_calls",
        sa.Column("request_id", sa.String(length=64), nullable=False, server_default=""),
    )
    op.add_column(
        "tool_calls",
        sa.Column("trace_id", sa.String(length=64), nullable=False, server_default=""),
    )
    op.add_column(
        "tool_calls",
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.add_column(
        "tool_calls", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index("ix_tool_calls_workspace_id", "tool_calls", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_tool_calls_workspace_id", table_name="tool_calls")
    for col in (
        "completed_at",
        "started_at",
        "trace_id",
        "request_id",
        "truncated",
        "retry_count",
        "evidence_refs",
        "error_message",
        "error_code",
        "output_summary",
        "execution_source",
        "tool_version",
        "caller_id",
        "incident_id",
        "service_id",
        "project_id",
        "workspace_id",
    ):
        op.drop_column("tool_calls", col)
    op.alter_column("tool_calls", "run_id", existing_type=sa.Uuid(as_uuid=True), nullable=False)
