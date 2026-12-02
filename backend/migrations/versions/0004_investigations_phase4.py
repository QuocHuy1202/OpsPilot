"""Add investigations, investigation_tasks, and investigation_events tables.

Revision ID: 0004_investigations_phase4
Revises: 0003_tool_calls_phase3
Create Date: 2026-12-02 03:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_investigations_phase4"
down_revision: str | Sequence[str] | None = "0003_tool_calls_phase3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "investigations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "service_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("services.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "incident_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "agent_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("agent_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "initiated_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="CREATED"),
        sa.Column("objective", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "execution_mode",
            sa.String(length=32),
            nullable=False,
            server_default="deterministic_test",
        ),
        sa.Column("thread_id", sa.String(length=128), nullable=False, unique=True),
        sa.Column("plan_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("investigation_plan", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("candidate_explanations", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("contradictions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("unresolved_questions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("critic_findings", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("evidence_records", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("budget_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_investigations_workspace_id", "investigations", ["workspace_id"])
    op.create_index("ix_investigations_incident_id", "investigations", ["incident_id"])

    op.create_table(
        "investigation_tasks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "investigation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("assigned_agent_id", sa.String(length=64), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("tool_calls_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("llm_calls_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("findings_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("evidence_refs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_investigation_tasks_inv_id", "investigation_tasks", ["investigation_id"])
    op.create_index("ix_investigation_tasks_ws_id", "investigation_tasks", ["workspace_id"])

    op.create_table(
        "investigation_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "investigation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("investigation_id", "sequence", name="uq_inv_events_inv_seq"),
    )
    op.create_index("ix_investigation_events_inv_id", "investigation_events", ["investigation_id"])


def downgrade() -> None:
    op.drop_index("ix_investigation_events_inv_id", table_name="investigation_events")
    op.drop_table("investigation_events")
    op.drop_index("ix_investigation_tasks_ws_id", table_name="investigation_tasks")
    op.drop_index("ix_investigation_tasks_inv_id", table_name="investigation_tasks")
    op.drop_table("investigation_tasks")
    op.drop_index("ix_investigations_incident_id", table_name="investigations")
    op.drop_index("ix_investigations_workspace_id", table_name="investigations")
    op.drop_table("investigations")
