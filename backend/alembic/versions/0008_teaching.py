"""Keep authored media and private renders in separate tables."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.create_table(
        "teaching_jobs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("run_id", sa.Integer, sa.ForeignKey("agent_runs.id"), unique=True, nullable=False),
        sa.Column("task_id", sa.Integer, sa.ForeignKey("daily_tasks.id"), index=True),
        sa.Column("state", sa.String, nullable=False),
        sa.Column("progress", sa.Integer, nullable=False),
        sa.Column("review", sa.String, nullable=False),
        sa.Column("chapters", sa.JSON, nullable=False),
        sa.Column("quality", sa.JSON, nullable=False),
        sa.Column("feedback", sa.JSON, nullable=False),
        sa.Column("bytes", sa.Integer, nullable=False),
        sa.Column("seconds", sa.Float, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "teaching_assets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("slug", sa.String, unique=True, nullable=False),
        sa.Column("category", sa.String, nullable=False),
        sa.Column("license", sa.String, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("staff_id", sa.Integer, sa.ForeignKey("staff_accounts.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM teaching_jobs")):
        raise RuntimeError("请先导出教学任务。")
    op.drop_table("teaching_jobs")
    op.drop_table("teaching_assets")
