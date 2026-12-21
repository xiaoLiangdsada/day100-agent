"""Versioned runtime settings. Only server-defined endpoint aliases can receive credentials."""

from pathlib import Path
from urllib.parse import urlsplit
from typing import Literal
from sqlalchemy import select
from sqlalchemy.orm import Session
from pydantic import Field, model_validator
from fastapi import HTTPException
from app import models as m, schemas as s
from app.core.config import settings as cfg

PROMPTS = Path(__file__).parents[1] / "agents" / "prompts" / "v1"
SHAPES = {
    "Analysis": s.Analysis,
    "Planning": s.Roadmap,
    "Tasks": s.Batch,
    "Evaluation": s.Verdict,
    "Review": s.Report,
    "Adjustment": s.Revision,
    "Feedback": s.Feedback,
    "Select": s.Intent,
    "Assistant": s.Answer,
    "Chat": s.Answer,
    "Teaching": s.LessonScript,
    "LessonCheck": s.LessonReview,
    "Extract": s.Extract,
    "Summary": s.Summary,
}
NODES = {
    "Chat": "Assistant",
    "LessonCheck": "Evaluation",
    "Analysis": "GoalAnalysis",
    "Tasks": "TaskGeneration",
    "Select": "UnderstandQuestion",
}
ALLOWED = {
    "Analysis": ["get_goal_direction", "search_tutorial_articles", "search_user_memory"],
    "Planning": ["get_goal_direction", "search_tutorial_articles", "search_training_templates"],
    "Tasks": [
        "get_goal_direction",
        "search_tutorial_articles",
        "get_tutorial_detail",
        "get_daily_tasks",
    ],
    "Review": ["get_weekly_statistics", "get_review_history", "search_user_memory", "get_user_progress"],
    "Assistant": [
        "search_exercises",
        "get_exercise_detail",
        "search_tutorial_articles",
        "get_tutorial_detail",
        "search_training_templates",
        "get_training_template",
        "get_day_brief",
        "get_user_progress",
        "search_user_memory",
    ],
}
LOCAL_HOST = "host.docker.internal" if Path("/.dockerenv").exists() else "127.0.0.1"
ENDPOINTS = {
    "local-qwen": f"http://{LOCAL_HOST}:18761/v1",
    "local-deepseek": f"http://{LOCAL_HOST}:18762/v1",
    "local-embedding": f"http://{LOCAL_HOST}:18763/v1",
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    **{k: v.rstrip("/") for k, v in cfg.ai_endpoints.items() if not k.startswith("local-")},
}
LOCAL = {"local-qwen", "local-deepseek", "local-embedding"}


class Model(s.Strict):
    label: str = Field(min_length=1, max_length=50, pattern=r"^[\w .()\-·]+$")
    provider: str = Field(max_length=50)
    model: str = Field(min_length=1, max_length=100, pattern=r"^[\w./:\-]+$")
    use: Literal["chat", "embedding"] = "chat"
    format: Literal["json_schema", "json_object", "text"] = "json_object"
    temperature: float = Field(0.2, ge=0, le=2)
    timeout: int = Field(60, ge=2, le=180)
    retries: int = Field(1, ge=0, le=4)
    max_tokens: int = Field(2048, ge=128, le=16384)
    context_window: int = Field(default=12288, ge=2048, le=131072)
    concurrency: int = Field(1, ge=1, le=16)
    input_price: float | None = Field(None, ge=0, le=100000)
    output_price: float | None = Field(None, ge=0, le=100000)
    revision: int = Field(0, ge=0)
    enabled: bool = True

    @model_validator(mode="after")
    def check(self):
        if self.provider not in ENDPOINTS or (
            self.provider.startswith("local-")
            and (self.provider == "local-embedding") != (self.use == "embedding")
        ):
            raise ValueError("模型端点或用途不匹配")
        if any(x.lower().startswith(("sk-", "bearer ", "api_key")) for x in (self.model, self.label)):
            raise ValueError("请勿输入密钥")
        return self


class Policy(s.Strict):
    mode: Literal["mock", "openai"] = "mock"
    default: int | None = Field(None, gt=0)
    embedding: int | None = Field(None, gt=0)
    routes: dict[str, int] = Field(default_factory=dict, max_length=20)
    max_calls: int = Field(24, ge=1, le=100)
    max_tools: int = Field(36, ge=2, le=100)
    max_steps: int = Field(40, ge=5, le=100)
    context_chars: int = Field(22000, ge=1500, le=60000)
    context_budgets: dict[Literal["history", "summary", "memory", "tools", "knowledge"], int] = Field(
        default_factory=dict
    )
    token_budget: int = Field(60000, ge=1000, le=500000)
    daily_tokens: int = Field(180000, ge=1000, le=5000000)
    timeout: int = Field(720, ge=10, le=820)
    revision: int = Field(0, ge=0)

    @model_validator(mode="after")
    def check(self):
        if set(self.routes) - SHAPES.keys() or (self.mode == "openai" and not self.default):
            raise ValueError("请选择默认模型和有效节点")
        return self


def credential(name: str) -> str:
    if name in LOCAL:
        return ""
    if name == "environment":
        return cfg.llm_api_key.get_secret_value()
    value = cfg.ai_credentials.get(name)
    if value:
        return value.get_secret_value()
    if ENDPOINTS.get(name) == cfg.llm_base_url.rstrip("/"):
        return cfg.llm_api_key.get_secret_value()
    return ""


def endpoint(name: str) -> str:
    url = cfg.llm_base_url.rstrip("/") if name == "environment" else ENDPOINTS.get(name, "")
    parts = urlsplit(url)
    if (
        not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or (parts.scheme != "https" and name not in LOCAL and name != "environment")
    ):
        raise ValueError("服务端未授权该地址")
    return url


def config(db: Session) -> dict:
    row = db.get(m.AIRouting, 1)
    if row:
        return row.policy | dict(revision=row.revision)
    return Policy(
        max_calls=cfg.call_budget, token_budget=cfg.token_budget, daily_tokens=cfg.daily_token_budget
    ).model_dump() | dict(mode=cfg.llm_provider)


def defaults(node: str) -> dict:
    return dict(
        label="环境配置",
        provider="environment",
        model=cfg.agent_models.get(node, cfg.llm_model),
        format="json_object",
        timeout=cfg.llm_timeout,
        max_tokens=cfg.llm_max_tokens,
        retries=cfg.llm_max_retries,
        temperature=cfg.llm_temperature,
        concurrency=cfg.llm_concurrency,
        tools=False,
        revision=0,
    )


def spec(row: m.AIModel) -> dict:
    return row.settings | dict(
        id=row.id, label=row.label, revision=row.revision, tools=row.capabilities.get("tools", False)
    )


def release(db: Session, demo: bool = False) -> dict:
    p = config(db)
    if demo:
        p = p | dict(mode="mock", embedding=None)
    used = {*p["routes"].values(), p["default"], p["embedding"]} - {None}
    models = {}
    if p["mode"] != "mock":
        for row in db.scalars(select(m.AIModel).where(m.AIModel.id.in_(used), m.AIModel.enabled)):
            models[str(row.id)] = spec(row)
        if len(used) != len(models):
            raise HTTPException(409, "当前路由中有不可用模型")
        if not p["default"]:
            models.update({k: defaults(k) for k in SHAPES})
    active = {
        r.node: r.version for r in db.scalars(select(m.Prompt).where(m.Prompt.state == "published"))
    }
    return dict(policy=p, models=models, prompts={key: active.get(key, 1) for key in SHAPES})


def route(runtime: dict, node: str) -> dict:
    if not runtime:
        return defaults(node)
    p = runtime["policy"]
    key = p["routes"].get(node) or p["default"] or node
    return runtime["models"][str(key)]


def source(db: Session, demo: bool = False) -> dict:
    p = config(db)
    if demo or p["mode"] == "mock":
        return dict(mode="mock", model_source="Mock")
    row = db.get(m.AIModel, p["default"]) if p["default"] else None
    return dict(mode="openai", model_source=row.label if row else cfg.llm_model)


def prompt(db: Session, node: str, version: int) -> str:
    if node not in SHAPES:
        raise ValueError("未知节点")
    if version == 1:
        folder = (
            PROMPTS.parent / "v3" if (PROMPTS.parent / "v3" / (node + ".txt")).is_file() else PROMPTS
        )
        return (folder / (node + ".txt")).read_text(
            "utf8"
        ).strip() + "\n输出严格符合以下 JSON Schema 的对象。{{schema}}\n{{context}}"
    item = db.scalar(select(m.Prompt).where(m.Prompt.node == node, m.Prompt.version == version))
    if not item:
        raise ValueError("缺少对应提示版本")
    return item.body
