"""Admin writes, real model probes, immutable prompt versions and publication gates."""

import re
import json
from time import monotonic
from typing import Literal
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from pydantic import Field, model_validator
import httpx
from app import models as m, schemas as s
from app.core.db import now, postgres
from app.core.staff import audit
from app.llm import policy as p, gateway as g
from app.agents import tools, memory


class Check(s.Strict):
    revision: int = Field(ge=1)
    test: Literal["connection", "structured", "tools", "embedding"]
    confirm: bool = False


class Draft(s.Strict):
    body: str = Field(min_length=12, max_length=5500)
    base: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_body(self):
        variables = re.findall(r"\{\{([^{}]+)\}\}", self.body)
        if (
            self.body.count("{{") != len(variables)
            or self.body.count("}}") != len(variables)
            or set(variables) - {"node", "schema", "context"}
            or variables.count("schema") != 1
            or variables.count("context") != 1
        ):
            raise ValueError("必须包含 schema 和 context 各一次")
        if re.search(r"sk-[\w-]{10,}|Bearer\s+\S{8,}|[A-Za-z0-9_]{24,}\.[\w-]+\.", self.body, re.I):
            raise ValueError("提示词禁止包含密钥")
        return self


class TestPrompt(s.Strict):
    model_id: int = Field(gt=0)
    confirm: bool = False


def lock(db: Session):
    if postgres:
        db.execute(select(func.pg_advisory_xact_lock(100, 5)))


def change(db: Session, actor: m.Staff, action: str, target: str, revision: int, data: dict, ident: int):
    db.add(m.AIChange(staff_id=actor.id, action=action, target=target, revision=revision, snapshot=data))
    audit(db, actor, "ai_" + action, ident)
    db.commit()


def model(db: Session, ident: int) -> m.AIModel:
    row = db.get(m.AIModel, ident)
    if not row:
        raise HTTPException(404, "模型不存在")
    return row


def save_model(db: Session, actor: m.Staff, body: p.Model, ident: int | None = None) -> dict:
    lock(db)
    settings = body.model_dump(exclude={"label", "revision", "enabled"})
    row = model(db, ident) if ident else m.AIModel(revision=0)
    if row.revision != body.revision:
        raise HTTPException(409, "模型配置已改变，请刷新")
    plan = p.config(db)
    assigned = ident and ident in [plan.get("default"), plan.get("embedding"), *plan["routes"].values()]
    recheck = not ident or any(
        settings[k] != row.settings[k] for k in ("model", "provider", "use", "format")
    )
    if assigned and (not body.enabled or recheck):
        raise HTTPException(409, "请先从默认模型和节点路由中移除此模型")
    if recheck:
        row.capabilities = {}
    row.label, row.settings, row.enabled = body.label, settings, body.enabled
    row.revision += 1
    db.add(row)
    db.flush()
    change(db, actor, "model", row.label, row.revision, settings | dict(enabled=row.enabled), row.id)
    return dict(id=row.id, revision=row.revision)


def apply(db: Session, actor: m.Staff, body: p.Policy) -> dict:
    lock(db)
    row = db.get(m.AIRouting, 1) or m.AIRouting(id=1, revision=0)
    if row.revision != body.revision:
        raise HTTPException(409, "后台策略已改变，请刷新")
    for ident in set([body.default, *body.routes.values()]) - {None}:
        chosen = model(db, ident)
        if (
            not chosen.enabled
            or chosen.settings["use"] != "chat"
            or not all(chosen.capabilities.get(t) for t in ("connection", "structured"))
        ):
            raise HTTPException(409, "对话模型需要启用并通过连接和结构测试")
    if body.embedding:
        e = model(db, body.embedding)
        if not e.enabled or e.settings["use"] != "embedding" or not e.capabilities.get("embedding"):
            raise HTTPException(409, "向量模型尚未通过验证")
    row.revision += 1
    row.policy = body.model_dump(exclude={"revision"})
    db.add(row)
    change(db, actor, "route", "全局路由", row.revision, row.policy, 1)
    return p.config(db)


def ready(row: m.AIModel, confirmed: bool) -> dict:
    if not row.enabled:
        raise HTTPException(409, "请先启用模型")
    spec = p.spec(row)
    if spec["provider"] not in p.LOCAL and not confirmed:
        raise HTTPException(409, "此操作可能产生费用，请明确确认")
    return spec


def measure(fn) -> dict:
    started = monotonic()
    result = dict(ok=False, error="", time=now().isoformat(), input_tokens=None, output_tokens=None)
    try:
        result.update(fn(result))
    except (
        g.ModelError,
        g.Transient,
        httpx.HTTPError,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
    ) as exc:
        result["error"] = type(exc).__name__
    result["ms"] = round((monotonic() - started) * 1000)
    if not result["ok"] and not result["error"]:
        result["error"] = "能力未通过"
    return result


def counts(result, data):
    if data["reported"]:
        result.update(input_tokens=data["incoming"], output_tokens=data["outgoing"])


def check(db: Session, actor: m.Staff, ident: int, body: Check) -> dict:
    row = model(db, ident)
    spec = ready(row, body.confirm)
    if row.revision != body.revision:
        raise HTTPException(409, "配置已变化")
    if (spec["use"] == "embedding") != (body.test == "embedding"):
        raise HTTPException(422, "测试类型不匹配")

    def run(out):
        if body.test == "embedding":
            vec = memory.vectorize(spec, "安排一个七天练习")
            return dict(ok=bool(vec))
        if body.test == "connection":
            data = g.post(spec, [dict(role="user", content="请只回复 OK。")], limit=96)
            counts(out, data)
            return dict(ok=bool(data["content"]))
        if body.test == "tools":
            data = g.post(
                spec,
                g.tool_messages({"direction": "编程开发"}),
                definitions=[tools.definition("get_goal_direction")],
                limit=200,
            )
            counts(out, data)
            calls = data["calls"]
            ok = len(calls) == 1 and calls[0]["function"]["name"] == "get_goal_direction"
            if ok:
                args = json.loads(calls[0]["function"]["arguments"])
                ok = set(args) == {"query"} and bool(
                    tools.Arguments.model_validate(args, strict=True).query
                )
            return dict(ok=ok)
        data = g.post(
            spec,
            [
                dict(
                    role="user",
                    content="你是数学老师，判断在30分钟内能否完成一个15分钟的任务。若可行则 passed 为 true。返回 JSON，含布尔 passed 和简短中文 reason。",
                )
            ],
            schema=s.Verdict.model_json_schema(),
            limit=240,
        )
        counts(out, data)
        return dict(ok=s.Verdict.model_validate_json(data["content"]).passed)

    result = measure(run)
    db.refresh(row, with_for_update=True)
    if row.revision != body.revision:
        raise HTTPException(409, "测试期间配置已变化，请重试")
    row.capabilities = row.capabilities | {body.test: result["ok"], body.test + "_result": result}
    change(db, actor, "probe", row.label, row.revision, dict(test=body.test, **result), row.id)
    return result


def history(db: Session, node: str) -> list[dict]:
    if node not in p.SHAPES:
        raise HTTPException(404, "提示节点不存在")
    rows = db.scalars(select(m.Prompt).where(m.Prompt.node == node).order_by(m.Prompt.version.desc()))
    items = [
        dict(version=r.version, body=r.body, state=r.state, tested=r.tested, created_at=r.created_at)
        for r in rows
    ]
    items.append(
        dict(
            version=1,
            body=p.prompt(db, node, 1),
            state="archived" if any(i["state"] == "published" for i in items) else "published",
            tested={},
            created_at=None,
        )
    )
    return items


def draft(db: Session, actor: m.Staff, node: str, body: Draft) -> dict:
    lock(db)
    latest = history(db, node)[0]["version"]
    if latest != body.base:
        raise HTTPException(409, "已有更新版本，请刷新")
    row = m.Prompt(node=node, version=latest + 1, body=body.body, staff_id=actor.id)
    db.add(row)
    db.flush()
    change(db, actor, "draft", node, row.version, {}, row.id)
    return dict(version=row.version)


def find(db: Session, node: str, version: int) -> m.Prompt:
    row = db.scalar(select(m.Prompt).where(m.Prompt.node == node, m.Prompt.version == version))
    if not row or row.state != "draft":
        raise HTTPException(409, "请选择草稿版本")
    return row


def trial(db: Session, actor: m.Staff, node: str, version: int, body: TestPrompt) -> dict:
    row = find(db, node, version)
    spec = ready(model(db, body.model_id), body.confirm)
    if spec["use"] != "chat":
        raise HTTPException(422, "请选择对话模型")
    ctx = {
        "goal": {
            "title": "零基础学习 Python",
            "minutes": 30,
            "outcome": "写一个待办脚本",
            "level": "入门",
        },
        "limits": {"2026-01-01": 30},
        "question": "今天先做什么",
        "facts": {"done": 0, "planned": 1},
        "stats": {"done": 0, "planned": 1},
    }
    shape = p.SHAPES[node]
    schema = g.schema_for(node, shape, ctx, spec["format"])

    def run(out):
        data = g.post(spec, g.messages(node, row.body, ctx, schema), schema=schema)
        counts(out, data)
        value = g.checked(shape, data["content"], schema, node)
        return dict(ok=True, fields=list(value))

    result = measure(run) | dict(model_id=spec["id"], model_revision=spec["revision"])
    db.refresh(row, with_for_update=True)
    if row.state != "draft":
        raise HTTPException(409, "此版本已发布")
    row.tested = result
    change(db, actor, "trial", node, version, result, row.id)
    return result


def publish(db: Session, actor: m.Staff, node: str, version: int) -> dict:
    lock(db)
    row = find(db, node, version)
    test = row.tested
    if not test.get("ok"):
        raise HTTPException(409, "该草稿需要通过一次模型测试")
    selected = model(db, test["model_id"])
    route = p.config(db)
    if (
        selected.revision != test["model_revision"]
        or not selected.enabled
        or (route["mode"] == "openai" and (route["routes"].get(node) or route["default"]) != selected.id)
    ):
        raise HTTPException(409, "请用当前路由对应的模型重新测试")
    for old in db.scalars(select(m.Prompt).where(m.Prompt.node == node, m.Prompt.state == "published")):
        old.state = "archived"
    row.state = "published"
    change(db, actor, "publish", node, version, {}, row.id)
    return dict(version=version)
