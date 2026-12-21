"""Owned lesson lifecycle. Postgres/Celery jobs use the existing run queue and trace."""

from hashlib import sha256
import json
import re
import shutil
from datetime import timedelta
from pathlib import Path
from typing import Literal
from uuid import uuid4
from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import select, func
from app import models as m, schemas as s, content_repository as cms, lessons
from app.core.db import now, SessionLocal
from app.repository import Store
from app.services import jobs, events
from app.agents import memory
from app.llm import gateway, policy
from app.teaching import author, video

STATES = {
    "WAITING": "正在排队",
    "ANALYZING": "分析教学需求",
    "SCRIPT_GENERATING": "生成教学内容",
    "SCRIPT_VALIDATING": "检查内容",
    "STORYBOARD_GENERATING": "设计分镜",
    "MATERIAL_PREPARING": "准备素材",
    "AUDIO_GENERATING": "合成双语旁白",
    "VIDEO_RENDERING": "合成视频",
    "QUALITY_CHECKING": "检查画面与音轨",
    "SUCCESS": "已完成",
    "FAILED": "生成失败",
    "CANCELLED": "已取消",
}


class Request(s.Strict):
    topic: str = Field("", max_length=100)
    goal_id: int | None = Field(None, gt=0)
    task_id: int | None = Field(None, gt=0)
    exercise_id: str = Field("", pattern=r"^[a-z0-9-]{0,80}$")
    level: str = Field("", max_length=80)
    preference: str = Field("", max_length=240)
    pace: float = Field(1, ge=0.75, le=1.3)
    strategy: Literal["auto", "slides", "code", "motion", "generated"] = "auto"


def source(store: Store, req: Request) -> dict:
    task = store.one(m.Task, m.Task.id == req.task_id, m.Task.active.is_(True)) if req.task_id else None
    gid = task.goal_id if task else req.goal_id
    if task and req.goal_id and task.goal_id != req.goal_id:
        raise HTTPException(404, "任务不存在")
    goal = store.goal(gid) if gid else None
    key = req.exercise_id or ((task.workout or [{}])[0].get("exercise_id", "") if task else "")
    if task and key and not any(e["exercise_id"] == key for e in task.workout):
        raise HTTPException(422, "动作不属于该任务")
    if not key and not task and req.topic:
        # Resolve a named movement in a free topic against the published, server-side catalogue only.
        candidates = [
            ex
            for ex in cms.catalog(store.db).values()
            if ex.name in req.topic
            or req.topic == ex.name.removeprefix("标准")
            or req.topic.casefold() == ex.english.casefold()
        ]
        if len(candidates) == 1:
            key = candidates[0].id
    move = cms.catalog(store.db).get(key) if key else None
    if key and not move:
        raise HTTPException(404, "动作已下架")
    if (
        move
        and task
        and not any(
            e["exercise_id"] == key and e.get("exercise_revision", 1) == move.version
            for e in task.workout
        )
    ):
        raise HTTPException(409, "动作版本已更新，请先查看原计划动作说明")
    topic = move.name if move else req.topic or (task.title[:100] if task else "")
    if move and move.id != move.clip:
        raise HTTPException(422, "动作与演示素材不一致，请联系内容管理员")
    if not topic:
        raise HTTPException(422, "请选择任务或输入教学主题")
    if re.search(r"伤病|诊断|处方|手术|药物|极端|治疗|节食|疼痛|密码|密钥|https?://", topic):
        raise HTTPException(422, "该主题不支持自动生成")
    if not move and (
        req.strategy == "motion"
        or re.search(r"深蹲|卧推|健身动作|负重训练|训练动作|俯卧撑|力量训练", topic)
    ):
        raise HTTPException(422, "动作教学需选择已上架的具体动作")
    code = (
        "decorator"
        if re.search(r"装饰器|decorator|闭包", topic, re.I)
        else "variables"
        if re.search(r"变量|赋值|变量名", topic)
        else ""
    )
    if (
        not code
        and not move
        and (
            req.strategy == "code"
            or re.search(r"python|编写代码|编程|算法实现|javascript|java\b", topic, re.I)
        )
    ):
        raise HTTPException(
            422, "已验证的代码演示支持 Python 装饰器和变量。其他主题请先使用助手图文问答。"
        )
    if move and move.clip not in lessons.MOTION:
        raise HTTPException(422, "这个动作还没有完整演示素材，请先使用任务里的分解教学。")
    profile = store.profile
    phase = store.db.get(m.Phase, task.phase_id) if task else None
    data = dict(
        topic=topic,
        level=req.level or (goal.level[:80] if goal else "") or "入门",
        target=goal.outcome[:160] if goal else "",
        objective=goal.title[:100] if goal else "",
        stage=phase.title if phase else "",
        minutes=task.minutes if task else goal.minutes if goal else profile.minutes,
        preference=req.preference or profile.preference[:220],
        difficulties=goal.difficulties[:160] if goal else "",
        tools=goal.resources[:130] if goal else "",
        assignment=task.steps[:3] if task else [],
        criteria=task.criteria if task else "",
        move=move.model_dump(
            include={"id", "version", "name", "gear", "steps", "caution", "clip", "muscle"}
        )
        if move
        else None,
        example=code,
        pace=req.pace,
    )
    if task:
        data.update(version=task.version_id, priority=task.priority, notes=task.note[:150])
    return data


def create(store: Store, req: Request, force=False) -> dict:
    store.one(m.Profile, lock=True)
    data = source(store, req)
    task = store.one(m.Task, m.Task.id == req.task_id) if req.task_id else None
    gid = task.goal_id if task else req.goal_id
    strategy = "motion" if data["move"] else "code" if data["example"] else "slides"
    demo = store.db.get(m.User, store.uid).demo
    runtime = policy.release(store.db, demo)
    model = policy.route(runtime, "Teaching") if runtime["policy"]["mode"] != "mock" else {}
    p = runtime["prompts"]
    rev = dict(
        script=author.VERSION,
        prompt=p["Teaching"],
        evaluation=p["LessonCheck"],
        model=model.get("model", "mock"),
        revision=model.get("revision", 0),
    )
    material = data["move"]["clip"] if data["move"] else ""
    for a in store.db.scalars(
        select(m.Material).where(m.Material.slug.in_(["melo", "espeak-ng", "teaching"]))
    ):
        if a.status == "offline":
            raise HTTPException(409, "教学素材维护中")
        rev[a.slug] = a.revision
    if material:
        asset = store.db.scalar(select(m.Material).where(m.Material.slug == material))
        if asset and asset.status == "offline":
            raise HTTPException(409, "素材已下架")
        rev["material"] = asset.revision if asset else 1
    rev["memory"] = str(
        store.db.scalar(
            select(func.max(m.Memory.updated_at)).where(
                m.Memory.user_id == store.uid, m.Memory.confirmed.is_(True)
            )
        )
    )
    rev["articles"] = str(
        store.db.scalar(select(func.max(m.Content.updated_at)).where(m.Content.kind == "article"))
    )
    if gid:
        rev["practice"] = store.db.scalar(
            select(func.sum(m.Task.revision)).where(
                m.Task.user_id == store.uid, m.Task.goal_id == gid, m.Task.active.is_(True)
            )
        )
    params = dict(
        task_id=req.task_id,
        source=data,
        strategy=strategy,
        versions=rev,
        request=req.model_dump(),
        fallback=req.strategy == "generated",
    )
    digest = sha256(json.dumps([gid, params], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    key = "teaching:" + digest
    existing = store.db.scalar(
        store.query(m.Run, m.Run.kind == "teaching", m.Run.context["cache"].as_string() == digest)
        .order_by(m.Run.id.desc())
        .limit(1)
    )
    if existing and (not force or existing.status in ("RUNNING", "PENDING")):
        return view(store, existing.id) | {"reused": True}
    used, count = store.db.execute(
        select(func.sum(m.Teaching.bytes), func.count()).where(m.Teaching.user_id == store.uid)
    ).one()
    if (used or 0) >= 512 * 1024**2 or count >= 120:
        raise HTTPException(409, "已达到个人教学存储上限")
    if (
        store.db.scalar(
            select(func.count())
            .select_from(m.Run)
            .where(
                m.Run.user_id == store.uid,
                m.Run.kind == "teaching",
                m.Run.status.in_(["RUNNING", "PENDING"]),
            )
        )
        >= 3
    ):
        raise HTTPException(429, "最多同时生成三节课")
    run = jobs.submit(
        store,
        gid,
        "teaching",
        params | dict(cache=digest),
        key=key + (":" + uuid4().hex if force else ""),
    )
    store.db.expire_all()
    return view(store, run["id"]) | {"reused": False}


def folder(run: m.Run) -> Path:
    return video.ROOT / str(run.user_id) / str(run.id)


def authorized(db, r, t):
    if t.review in ("withdrawn", "pending"):
        return False
    if db.scalar(
        select(m.Material.id)
        .where(m.Material.slug.in_(["melo", "espeak-ng", "teaching"]), m.Material.status == "offline")
        .limit(1)
    ):
        return False
    move = r.context.get("source", {}).get("move")
    if not move:
        return True
    current = cms.catalog(db).get(move["id"])
    asset = db.scalar(select(m.Material).where(m.Material.slug == move["clip"]))
    return bool(
        current
        and current.version == move["version"]
        and asset
        and asset.status == "approved"
        and asset.license
        and t.review == "approved"
    )


def view(store: Store, rid: int, staff=False) -> dict:
    r = store.one(m.Run, m.Run.id == rid, m.Run.kind == "teaching")
    t = store.one(m.Teaching, m.Teaching.run_id == rid)
    permitted = authorized(store.db, r, t)
    state = (
        r.status
        if r.status in ("FAILED", "CANCELLED", "SUCCESS")
        else ("QUALITY_CHECKING" if t.state == "SUCCESS" else t.state)
    )
    ctxt = r.context
    return dict(
        id=rid,
        goal_id=r.goal_id,
        task_id=t.task_id,
        title=ctxt["source"]["topic"],
        state=state,
        mode=r.mode,
        progress=100 if state == "SUCCESS" else t.progress,
        label=STATES[state],
        error=r.error,
        strategy=ctxt["strategy"],
        review=t.review,
        playable=permitted and state == "SUCCESS",
        chapters=t.chapters if permitted or staff else [],
        quality=t.quality,
        seconds=t.seconds,
        bytes=t.bytes,
        versions=ctxt["versions"],
        duration_ms=r.active_ms,
        created_at=r.created_at,
        exercise_id=ctxt["request"]["exercise_id"],
        limitation="本机未配置生成式视频模型，已按分镜合成。" if ctxt["fallback"] else "",
    )


def update(rid: int, state: str, progress: int, **fields):
    with SessionLocal() as db:
        run = db.scalar(select(m.Run).where(m.Run.id == rid).with_for_update())
        if run.status != "RUNNING":
            raise events.Stopped()
        row = db.scalar(select(m.Teaching).where(m.Teaching.run_id == rid))
        row.state = state
        row.progress = progress
        for name, val in fields.items():
            setattr(row, name, val)
        db.commit()
    events.emit(rid, state, STATES[state], detail={"phase": "course", "percent": progress})


def produce(run: m.Run) -> dict:
    rid = run.id
    dest = folder(run)

    def notify(state, progress, **kwargs):
        gateway.remaining()
        update(rid, state, progress, **kwargs)

    notify("ANALYZING", 5)
    f = run.context["source"].copy()
    with SessionLocal() as db:
        store = Store(db, run.user_id)
        row = store.one(m.Teaching, m.Teaching.run_id == rid)
        chapters, quality = row.chapters, row.quality
        if not chapters:
            f["memory"] = [r["content"][:100] for r in memory.search(store, f["topic"], 3)]
            if run.goal_id:
                recent = db.scalars(
                    store.query(
                        m.Task,
                        m.Task.goal_id == run.goal_id,
                        m.Task.active.is_(True),
                        m.Task.status == "DONE",
                    )
                    .order_by(m.Task.day.desc(), m.Task.id.desc())
                    .limit(3)
                )
                f["recent_practice"] = [
                    {"title": t.title, "feedback": t.feedback[:120], "note": t.note[:120]}
                    for t in recent
                ]
            f["materials"] = [
                {
                    k: str(v)[:280] if k == "summary" else v
                    for k, v in item.items()
                    if k in {"title", "id", "revision", "summary"}
                }
                for item in memory.lookup(db, "article", f["topic"], 2, semantic=run.mode != "mock")
            ]
    try:
        if not chapters:
            chapters, quality = author.checked_script(rid, f, run.mode == "mock", notify)
            quality["sources"] = [{k: r[k] for k in ("id", "revision", "title")} for r in f["materials"]]
            notify("STORYBOARD_GENERATING", 32, chapters=chapters, quality=quality)
        notify("MATERIAL_PREPARING", 37)
        report, seconds = video.VideoGateway().render(dest, f, chapters, notify)
        with SessionLocal() as db:
            db.scalar(select(m.Profile).where(m.Profile.user_id == run.user_id).with_for_update())
            row = db.scalar(select(m.Teaching).where(m.Teaching.run_id == rid))
            used = (
                db.scalar(
                    select(func.sum(m.Teaching.bytes)).where(
                        m.Teaching.user_id == run.user_id, m.Teaching.run_id != rid
                    )
                )
                or 0
            )
            size = (dest / "course.mp4").stat().st_size
            if used + size > 512 * 1024**2:
                (dest / "course.mp4").unlink()
                raise gateway.ModelError("已达到个人视频存储上限")
            row.bytes = size
            db.commit()
        notify(
            "SUCCESS",
            100,
            chapters=chapters,
            quality=quality | report,
            seconds=seconds,
            bytes=(dest / "course.mp4").stat().st_size,
        )
        return {"course_id": rid, "seconds": seconds}
    except events.Stopped:
        if dest.is_dir():
            shutil.rmtree(dest)
        raise


def cleanup():
    with SessionLocal() as db:
        cutoff = now() - timedelta(days=2)
        rows = db.scalars(
            select(m.Run).where(
                m.Run.kind == "teaching",
                m.Run.status.in_(["CANCELLED", "FAILED"]),
                m.Run.touched < cutoff,
            )
        )
        for r in rows:
            path = folder(r) / "work"
            if path.is_dir():
                shutil.rmtree(path)


def retry(store: Store, rid: int):
    r = store.one(m.Run, m.Run.id == rid, m.Run.kind == "teaching")
    if store.one(m.Teaching, m.Teaching.run_id == rid).review == "withdrawn":
        raise HTTPException(409, "该课程已下架")
    if r.status == "FAILED":
        jobs.transition(store, rid, "retry", s.Decision())
        return view(store, rid)
    return create(store, Request.model_validate(r.context["request"]), True)
