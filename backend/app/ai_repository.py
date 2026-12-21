"""Staff views assembled from execution rows, never from prompt inputs or chain-of-thought."""

from collections import Counter, defaultdict
from datetime import timedelta
import math
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app import models as m, admin_repository as a
from app.llm import policy as p
from app.agents import tools, workflows


def configuration(db: Session) -> dict:
    active = {
        r.node: r.version for r in db.scalars(select(m.Prompt).where(m.Prompt.state == "published"))
    }
    usage = {
        name: dict(calls=count, tokens=tokens)
        for name, count, tokens in db.execute(
            select(
                m.Call.model, func.count(), func.sum(m.Call.input_tokens + m.Call.output_tokens)
            ).group_by(m.Call.model)
        )
    }
    models = [
        r.settings
        | dict(
            id=r.id,
            label=r.label,
            enabled=r.enabled,
            revision=r.revision,
            capabilities=r.capabilities,
            **usage.get(r.settings["model"], {"calls": 0, "tokens": 0}),
        )
        for r in db.scalars(select(m.AIModel).order_by(m.AIModel.id))
    ]
    history = [
        dict(
            action=row.action,
            target=row.target,
            revision=row.revision,
            staff_id=row.staff_id,
            created_at=row.created_at,
            details=row.snapshot,
        )
        for row in db.scalars(select(m.AIChange).order_by(m.AIChange.id.desc()).limit(60))
    ]
    agents = [
        dict(
            key=k,
            node=p.NODES.get(k, k),
            label=workflows.NODES[p.NODES.get(k, k)][1],
            version=active.get(k, 1),
            tools=p.ALLOWED.get(k, []),
        )
        for k in p.SHAPES
    ]
    endpoints = []
    for key in p.ENDPOINTS:
        try:
            url = p.endpoint(key)
        except ValueError:
            continue
        endpoints.append(
            dict(name=key, url=url, local=key in p.LOCAL, configured=bool(p.credential(key)))
        )
    return dict(
        models=models,
        agents=agents,
        graph=[dict(name=k, description=v[1]) for k, v in workflows.NODES.items()],
        tools=tools.DESCRIPTIONS,
        policy=p.config(db),
        history=history,
        indexed=db.scalar(
            select(func.count())
            .select_from(m.ContentVector)
            .join(m.Content)
            .where(m.ContentVector.revision == m.Content.revision, m.Content.state == "published")
        ),
        endpoints=endpoints,
    )


def calls(
    db: Session, mode: str, page: int, size: int, node: str, rid: int | None, uid: int | None
) -> dict:
    c, r = m.Call, m.Run
    query = (
        select(
            c.id,
            c.created_at,
            c.run_id,
            c.model,
            c.node,
            c.status,
            c.duration_ms,
            c.input_tokens,
            c.output_tokens,
            c.prompt_version,
            c.metrics,
            r.workflow_id,
            r.request_id,
            r.user_id,
            r.mode,
        )
        .join(r)
        .where(r.mode == mode)
    )
    if node:
        query = query.where(c.node == node)
    if rid:
        query = query.where(r.id == rid)
    if uid:
        query = query.where(r.user_id == uid)
    result = a.pagination(db, query.order_by(c.id.desc()), page, size)
    ids = {i["run_id"] for i in result["items"]}
    invoked = defaultdict(list)
    for ev in db.scalars(
        select(m.Event).where(m.Event.run_id.in_(ids), m.Event.node.like("Tool.%")).order_by(m.Event.id)
    ):
        invoked[(ev.run_id, ev.detail.get("parent", ""))].append(ev.node[5:])
    for item in result["items"]:
        item["tools"] = list(dict.fromkeys(invoked[(item["run_id"], item["node"])]))
    return result


def dashboard(db: Session, mode: str, days: int) -> dict:
    start = a.today() - timedelta(days - 1)
    c, r, e = m.Call, m.Run, m.Event
    series = {str(start + timedelta(i)): dict(calls=0, tokens=0, success=0) for i in range(days)}
    errors = Counter()
    durations = []
    costs = 0.0
    unpriced = missing = 0
    stmt = (
        select(
            a.bucket(c.created_at), c.duration_ms, c.status, c.input_tokens + c.output_tokens, c.metrics
        )
        .join(r, r.id == c.run_id)
        .where(r.mode == mode, c.created_at >= a.midnight(start))
    )
    for day, ms, status, tokens, metrics in db.execute(stmt):
        if day not in series:
            continue
        d = series[day]
        d["calls"] += 1
        d["tokens"] += tokens
        if status == "success":
            d["success"] += 1
        elif status != "pending":
            errors[metrics.get("error") or status] += 1
        if mode != "mock":
            if metrics.get("cost") is None:
                unpriced += 1
            else:
                costs += metrics["cost"]
            if not metrics.get("usage", bool(tokens)):
                missing += 1
        durations.append(ms)
    nodes = defaultdict(list)
    for name, ms, detail in db.execute(
        select(e.node, e.duration_ms, e.detail)
        .join(r, r.id == e.run_id)
        .where(r.mode == mode, e.created_at >= a.midnight(start), e.node.in_(workflows.NODES))
    ):
        if detail.get("phase") in ("complete", "failed", "interrupt") or (not detail and ms):
            nodes[name].append(ms)

    def metrics(values):
        n = len(values)
        return dict(
            count=n,
            mean=round(sum(values) / n, 1) if n else None,
            p95=sorted(values)[math.ceil(n * 0.95) - 1] if n else None,
        )

    return dict(
        mode=mode,
        **metrics(durations),
        cost=round(costs, 8),
        unpriced=unpriced,
        missing=missing,
        tokens=sum(d["tokens"] for d in series.values()),
        success=sum(d["success"] for d in series.values()),
        errors=errors,
        series=[dict(day=k, **v) for k, v in series.items()],
        nodes=[
            dict(name=k, **metrics(v))
            for k, v in sorted(nodes.items(), key=lambda x: -sum(x[1]) / len(x[1]))
        ],
    )


def trace(db: Session, rid: int) -> dict:
    run = db.get(m.Run, rid)
    if not run:
        raise HTTPException(404, "执行记录不存在")
    items = []
    for event in db.scalars(select(m.Event).where(m.Event.run_id == rid).order_by(m.Event.id)):
        d = event.detail or {}
        items.append(
            dict(
                id=event.id,
                at=event.created_at,
                node=event.node,
                ms=event.duration_ms,
                status=event.status,
                phase=d.get("phase", "event"),
                **{
                    k: d[k]
                    for k in ("outcome", "origin", "parent", "route", "sources", "count", "memory_ids")
                    if k in d
                },
            )
        )
    for call in db.scalars(select(m.Call).where(m.Call.run_id == rid).order_by(m.Call.id)):
        items.append(
            dict(
                id=call.id,
                at=call.created_at,
                node=call.node,
                phase="model",
                ms=call.duration_ms,
                status=call.status,
                model=call.model,
                version=call.prompt_version,
                input=call.input_tokens,
                output=call.output_tokens,
                **{
                    k: call.metrics[k]
                    for k in ("error", "stage", "attempt", "provider", "usage", "cost")
                    if k in call.metrics
                },
            )
        )
    items.sort(key=lambda item: item["at"])
    output = run.output
    summary = {
        k: output[k]
        for k in ("version", "generated", "saved", "rejected", "type", "proposal_id")
        if k in output
    }
    if isinstance(output.get("tasks"), list):
        summary["tasks"] = len(output["tasks"])
    if "answer" in output:
        summary["answered"] = True
    if "report" in output:
        summary["has_report"] = True
    if run.error:
        summary["failed_at"] = next(
            (i["node"] for i in reversed(items) if i["phase"] == "failed"), run.node
        )
    return dict(
        id=rid,
        workflow_id=run.workflow_id,
        request_id=run.request_id,
        user_id=run.user_id,
        kind=run.kind,
        mode=run.mode,
        status=run.status,
        created_at=run.created_at,
        ended=run.ended,
        attempts=run.attempts,
        active_ms=run.active_ms,
        steps=run.steps,
        events=items,
        summary=summary,
        retry_count=sum(
            t["phase"] == "model"
            and t.get("attempt", 0) > 0
            or t["node"] == "Retry"
            or t.get("outcome") == "retry"
            for t in items
        ),
        error=run.error[:150]
        if run.error and not any(ch in run.error for ch in ("@", "/", "{", "sk-"))
        else ("执行失败" if run.error else ""),
        tokens=sum(i.get("input", 0) + i.get("output", 0) for i in items),
    )
