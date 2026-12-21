from datetime import date, datetime
from uuid import uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, DateTime, ForeignKey, UniqueConstraint, Index, CheckConstraint
from sqlalchemy.orm import Mapped as M, mapped_column as col

from app.core.db import Base, now


class Row(Base):
    __abstract__ = True
    id: M[int] = col(primary_key=True)
    created_at: M[datetime] = col(DateTime(timezone=True), default=now)


class User(Row):
    __tablename__ = "users"
    email: M[str] = col(unique=True)
    password_hash: M[str]
    demo: M[bool] = col(default=False)
    last_login: M[datetime | None] = col(DateTime(timezone=True))


class Staff(Row):
    __tablename__ = "staff_accounts"
    __table_args__ = (CheckConstraint("role IN ('admin','operator')"),)
    email: M[str] = col(unique=True)
    name: M[str]
    password_hash: M[str]
    role: M[str]
    enabled: M[bool] = col(default=True)


class StaffSession(Row):
    __tablename__ = "staff_sessions"
    staff_id: M[int] = col(ForeignKey("staff_accounts.id"), index=True)
    digest: M[str] = col(unique=True)
    expires: M[datetime] = col(DateTime(timezone=True), index=True)


class StaffAudit(Row):
    __tablename__ = "staff_audit"
    staff_id: M[int] = col(ForeignKey("staff_accounts.id"), index=True)
    action: M[str]
    target_id: M[int | None]
    request_id: M[str]


class Content(Row):
    __tablename__ = "app_content"
    __table_args__ = (
        CheckConstraint("state in ('draft','published','offline','deleted')"),
        CheckConstraint("kind in ('exercise','routine','direction','article','banner','prompt')"),
        Index("ix_content_feed", "kind", "state", "rank", "id"),
    )
    kind: M[str]
    key: M[str] = col(unique=True)
    title: M[str]
    state: M[str] = col(default="draft")
    rank: M[int] = col(default=100)
    revision: M[int] = col(default=1)
    payload: M[dict] = col(JSON)
    updated_at: M[datetime] = col(DateTime(timezone=True), default=now)
    updated_by: M[int | None] = col(ForeignKey("staff_accounts.id"))


class ContentRevision(Row):
    __tablename__ = "content_revisions"
    __table_args__ = (UniqueConstraint("key", "revision"),)
    key: M[str] = col(ForeignKey("app_content.key"))
    revision: M[int]
    action: M[str]
    state: M[str]
    rank: M[int]
    title: M[str]
    payload: M[dict] = col(JSON)
    staff_id: M[int | None] = col(ForeignKey("staff_accounts.id"))


class Picture(Row):
    __tablename__ = "content_pictures"
    token: M[str] = col(unique=True)
    data: M[bytes]
    released: M[bool] = col(default=False)
    staff_id: M[int] = col(ForeignKey("staff_accounts.id"))


class Owned(Row):
    __abstract__ = True
    user_id: M[int] = col(ForeignKey("users.id"), index=True)


class Profile(Owned):
    __tablename__ = "user_profiles"
    __table_args__ = (UniqueConstraint("user_id"),)
    name: M[str]
    direction: M[str] = col(default="")
    level: M[str] = col(default="")
    minutes: M[int] = col(default=60)
    weekend: M[int] = col(default=90)
    timezone: M[str] = col(default="Asia/Shanghai")
    reminder: M[str] = col(default="20:00")
    preference: M[str] = col(default="")
    theme: M[str] = col(default="light")


class Refresh(Owned):
    __tablename__ = "refresh_tokens"
    digest: M[str] = col(unique=True)
    expires: M[datetime] = col(DateTime(timezone=True))
    revoked: M[bool] = col(default=False)


class Goal(Owned):
    __tablename__ = "goals"
    title: M[str]
    description: M[str]
    direction: M[str]
    level: M[str]
    outcome: M[str]
    minutes: M[int]
    resources: M[str]
    difficulties: M[str]
    start: M[date]
    status: M[str] = col(default="draft")
    training: M[dict | None] = col(JSON(none_as_null=True))
    analysis: M[dict] = col(JSON, default=dict)
    summary: M[dict] = col(JSON, default=dict)


class ForGoal(Owned):
    __abstract__ = True
    goal_id: M[int] = col(ForeignKey("goals.id"), index=True)


class AIModel(Row):
    __tablename__ = "ai_models"
    label: M[str] = col(unique=True)
    settings: M[dict] = col(JSON)
    enabled: M[bool] = col(default=True)
    revision: M[int] = col(default=1)
    capabilities: M[dict] = col(JSON, default=dict)


class AIRouting(Row):
    __tablename__ = "ai_routing"
    revision: M[int] = col(default=1)
    policy: M[dict] = col(JSON)


class AIChange(Row):
    __tablename__ = "ai_changes"
    staff_id: M[int] = col(ForeignKey("staff_accounts.id"))
    action: M[str]
    target: M[str]
    revision: M[int]
    snapshot: M[dict] = col(JSON)


class Prompt(Row):
    __tablename__ = "ai_prompts"
    __table_args__ = (UniqueConstraint("node", "version"),)
    node: M[str]
    version: M[int]
    body: M[str]
    state: M[str] = col(default="draft")
    staff_id: M[int] = col(ForeignKey("staff_accounts.id"))
    tested: M[dict] = col(JSON, default=dict)


class ContentVector(Row):
    __tablename__ = "content_vectors"
    content_id: M[int] = col(ForeignKey("app_content.id"), unique=True)
    revision: M[int]
    space: M[str]
    embedding: M[list] = col(Vector(1536).with_variant(JSON, "sqlite"))


class Conversation(Owned):
    __tablename__ = "conversations"
    goal_id: M[int | None] = col(ForeignKey("goals.id"), index=True)
    title: M[str]
    thread_id: M[str] = col(unique=True, default=lambda: uuid4().hex)
    summary: M[list] = col(JSON, default=list)
    through: M[int] = col(default=0)
    deleted: M[bool] = col(default=False)
    touched: M[datetime] = col(DateTime(timezone=True), default=now)


class Run(Owned):
    goal_id: M[int | None] = col(ForeignKey("goals.id"), index=True)
    conversation_id: M[int | None] = col(ForeignKey("conversations.id"), index=True)
    __tablename__ = "agent_runs"
    __table_args__ = (UniqueConstraint("user_id", "dedup"),)
    runtime: M[dict] = col(JSON, default=dict, server_default="{}")
    steps: M[int] = col(default=0, server_default="0")
    active_ms: M[int] = col(default=0, server_default="0")
    workflow_id: M[str] = col(unique=True, default=lambda: uuid4().hex)
    request_id: M[str]
    kind: M[str]
    dedup: M[str]
    status: M[str] = col(default="PENDING", index=True)
    node: M[str] = col(default="")
    context: M[dict] = col(JSON, default=dict)
    decision: M[dict] = col(JSON, default=dict)
    output: M[dict] = col(JSON, default=dict)
    attempts: M[int] = col(default=0)
    error: M[str] = col(default="")
    mode: M[str]
    touched: M[datetime] = col(DateTime(timezone=True), default=now, onupdate=now)
    ended: M[datetime | None] = col(DateTime(timezone=True))


class Event(Row):
    __tablename__ = "agent_run_events"
    __table_args__ = (Index("ix_run_cursor", "run_id", "id"),)
    run_id: M[int] = col(ForeignKey("agent_runs.id"))
    node: M[str]
    status: M[str]
    message: M[str]
    duration_ms: M[int] = col(default=0)
    detail: M[dict] = col(JSON, default=dict)


class Call(Row):
    __tablename__ = "llm_call_logs"
    run_id: M[int] = col(ForeignKey("agent_runs.id"), index=True)
    node: M[str]
    model: M[str]
    prompt_version: M[int] = col(default=1, server_default="1")
    metrics: M[dict] = col(JSON, default=dict, server_default="{}")
    input_tokens: M[int]
    output_tokens: M[int]
    duration_ms: M[int]
    status: M[str]


class Plan(ForGoal):
    __tablename__ = "plans"
    __table_args__ = (UniqueConstraint("goal_id"),)
    version: M[int] = col(default=1)


class Version(Row):
    __tablename__ = "plan_versions"
    __table_args__ = (UniqueConstraint("plan_id", "number"),)
    plan_id: M[int] = col(ForeignKey("plans.id"))
    run_id: M[int] = col(ForeignKey("agent_runs.id"), unique=True)
    number: M[int]
    document: M[dict] = col(JSON)
    reason: M[str]


class Phase(Row):
    __tablename__ = "plan_phases"
    version_id: M[int] = col(ForeignKey("plan_versions.id"), index=True)
    title: M[str]
    first: M[int]
    last: M[int]
    criteria: M[str]
    milestone: M[str]
    reached: M[bool] = col(default=False)


class Week(Row):
    __tablename__ = "weekly_plans"
    __table_args__ = (UniqueConstraint("version_id", "number"),)
    version_id: M[int] = col(ForeignKey("plan_versions.id"))
    number: M[int]
    objective: M[str]


class Task(ForGoal):
    __tablename__ = "daily_tasks"
    __table_args__ = (
        UniqueConstraint("goal_id", "day", "slot", "version_id"),
        Index("ix_visible_tasks", "goal_id", "active", "day"),
        CheckConstraint("minutes > 0 AND actual >= 0"),
    )
    version_id: M[int] = col(ForeignKey("plan_versions.id"))
    phase_id: M[int] = col(ForeignKey("plan_phases.id"))
    run_id: M[int] = col(ForeignKey("agent_runs.id"))
    slot: M[int]
    day: M[date]
    title: M[str]
    description: M[str]
    kind: M[str]
    priority: M[str]
    minutes: M[int]
    steps: M[list] = col(JSON)
    sources: M[list] = col(JSON, default=list, server_default="[]")
    workout: M[list] = col(JSON, default=list, server_default="[]")
    criteria: M[str]
    active: M[bool] = col(default=True)
    status: M[str] = col(default="PENDING")
    actual: M[int] = col(default=0)
    note: M[str] = col(default="")
    link: M[str] = col(default="")
    feedback: M[str] = col(default="")
    postponed_to: M[date | None]
    revision: M[int] = col(default=0)


class TrainingSet(ForGoal):
    __tablename__ = "training_sets"
    __table_args__ = (
        UniqueConstraint("task_id", "exercise_id", "number"),
        UniqueConstraint("user_id", "nonce"),
        CheckConstraint("number > 0 AND value > 0"),
    )
    task_id: M[int] = col(ForeignKey("daily_tasks.id"), index=True)
    exercise_id: M[str]
    number: M[int]
    value: M[int]
    kg: M[float | None]
    effort: M[str]
    nonce: M[str]


class Checkin(ForGoal):
    __tablename__ = "daily_checkins"
    __table_args__ = (UniqueConstraint("goal_id", "day"),)
    day: M[date]
    completed: M[str]
    actual: M[int]
    difficulty: M[str]
    achievement: M[str]
    score: M[int]
    tomorrow: M[str]
    available: M[int]
    feedback: M[dict] = col(JSON, default=dict)


class Review(ForGoal):
    __tablename__ = "weekly_reviews"
    run_id: M[int] = col(ForeignKey("agent_runs.id"), unique=True)
    end: M[date]
    stats: M[dict] = col(JSON)
    report: M[dict] = col(JSON)


class Adjustment(ForGoal):
    __tablename__ = "plan_adjustments"
    run_id: M[int] = col(ForeignKey("agent_runs.id"), unique=True)
    base: M[int]
    diff: M[dict] = col(JSON)
    status: M[str] = col(default="pending")


class Memory(Owned):
    __tablename__ = "user_memories"
    category: M[str] = col(default="fact")
    confirmed: M[bool] = col(default=False)
    confidence: M[float] = col(default=0.5)
    source_run_id: M[int | None] = col(ForeignKey("agent_runs.id"))
    __table_args__ = (UniqueConstraint("user_id", "content"),)
    content: M[str]
    source: M[str]
    updated_at: M[datetime] = col(DateTime(timezone=True), default=now, onupdate=now)
    space: M[str] = col(default="", server_default="")
    embedding: M[list | None] = col(Vector(1536).with_variant(JSON, "sqlite"))


class Teaching(Owned):
    __tablename__ = "teaching_jobs"
    run_id: M[int] = col(ForeignKey("agent_runs.id"), unique=True)
    task_id: M[int | None] = col(ForeignKey("daily_tasks.id"), index=True)
    state: M[str] = col(default="WAITING")
    progress: M[int] = col(default=0)
    review: M[str] = col(default="private")
    chapters: M[list] = col(JSON, default=list)
    quality: M[dict] = col(JSON, default=dict)
    feedback: M[list] = col(JSON, default=list)
    bytes: M[int] = col(default=0)
    seconds: M[float] = col(default=0)


class Material(Row):
    __tablename__ = "teaching_assets"
    slug: M[str] = col(unique=True)
    category: M[str]
    license: M[str]
    revision: M[int] = col(default=1)
    status: M[str]
    staff_id: M[int | None] = col(ForeignKey("staff_accounts.id"))


class Notice(Owned):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedup"),)
    dedup: M[str]
    message: M[str]
    seen: M[bool] = col(default=False)
