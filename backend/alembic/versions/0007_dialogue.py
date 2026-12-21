"""Conversation scope and memory provenance. Keep legacy assistant turns accessible."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.create_table(
        "conversations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("goal_id", sa.Integer, sa.ForeignKey("goals.id"), index=True),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("thread_id", sa.String, nullable=False, unique=True),
        sa.Column("summary", sa.JSON, nullable=False),
        sa.Column("through", sa.Integer, nullable=False),
        sa.Column("deleted", sa.Boolean, nullable=False),
        sa.Column("touched", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    with op.batch_alter_table("agent_runs") as b:
        b.alter_column("goal_id", existing_type=sa.Integer, nullable=True)
        b.add_column(
            sa.Column(
                "conversation_id",
                sa.Integer,
                sa.ForeignKey("conversations.id", name="fk_run_conversation"),
            )
        )
        b.create_index("ix_agent_runs_conversation_id", ["conversation_id"])
    op.execute("""INSERT INTO conversations (user_id, goal_id, title, thread_id, summary, through, deleted, touched, created_at)
        SELECT user_id,goal_id,'之前的对话','legacy-' || min(id),'[]',0,false,max(created_at),min(created_at)
        FROM agent_runs WHERE kind='assistant' GROUP BY user_id,goal_id""")
    op.execute(
        """UPDATE agent_runs SET conversation_id=(SELECT id FROM conversations c WHERE c.user_id=agent_runs.user_id AND c.goal_id=agent_runs.goal_id) WHERE kind='assistant'"""
    )
    with op.batch_alter_table("user_memories") as b:
        b.add_column(sa.Column("category", sa.String, nullable=False, server_default="fact"))
        b.add_column(sa.Column("confirmed", sa.Boolean, nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("confidence", sa.Float, nullable=False, server_default="0.5"))
        b.add_column(
            sa.Column(
                "source_run_id", sa.Integer, sa.ForeignKey("agent_runs.id", name="fk_memory_source")
            )
        )
    op.execute(
        "UPDATE user_memories SET confirmed=true,confidence=1 WHERE source IN ('用户填写','用户修订','用户明确表达')"
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM conversations")):
        raise RuntimeError("已有对话，请先导出并迁移会话。")
    with op.batch_alter_table("user_memories") as b:
        for key in ["source_run_id", "category", "confirmed", "confidence"]:
            b.drop_column(key)
    with op.batch_alter_table("agent_runs") as b:
        b.drop_index("ix_agent_runs_conversation_id")
        b.drop_column("conversation_id")
        b.alter_column("goal_id", existing_type=sa.Integer, nullable=False)
    op.drop_table("conversations")
