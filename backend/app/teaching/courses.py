"""Teaching queries and moderation transactions. Staff scopes never substitute for private playback."""

from fastapi import HTTPException
from pydantic import Field
from typing import Literal
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import models as m, schemas as s, lessons
from app.core.db import now
from app.core.staff import audit
from app.repository import Store
from app.services import jobs
from app.teaching import service as svc, author


def courses(store: Store, task_id: int | None, page: int, size: int) -> list[dict]:
    stmt = store.query(m.Teaching).with_only_columns(m.Teaching.run_id)
    if task_id:
        stmt = stmt.where(m.Teaching.task_id == task_id)
    ids = store.db.scalars(stmt.order_by(m.Teaching.id.desc()).offset((page - 1) * size).limit(size))
    return [svc.view(store, rid) for rid in ids]


def cancel(rid: int, store: Store) -> dict:
    store.one(m.Teaching, m.Teaching.run_id == rid)
    jobs.transition(store, rid, "cancel", s.Decision())
    return svc.view(store, rid)


class Feedback(s.Strict):
    category: Literal["feedback", "error", "unsafe"]
    text: str = Field(min_length=1, max_length=400)


def feedback(rid: int, body: Feedback, store: Store) -> dict:
    t = store.one(m.Teaching, m.Teaching.run_id == rid, lock=True)
    t.feedback = [*t.feedback[-19:], body.model_dump() | dict(time=now().isoformat())]
    store.db.commit()
    return {"submitted": True}


class Ask(s.Strict):
    message: str = Field(min_length=1, max_length=900)
    chapter: int = Field(ge=1, le=8)
    seconds: float = Field(ge=0, le=7200)
    conversation_id: int | None = Field(None, gt=0)


def ask(rid: int, body: Ask, store: Store) -> dict:
    course = svc.view(store, rid)
    chapters = course["chapters"]
    if (
        len(chapters) < body.chapter
        or body.seconds > course["seconds"] + 1
        or course["state"] == "CANCELLED"
    ):
        raise HTTPException(409, "请先打开可阅读的课程章节")
    run = store.one(m.Run, m.Run.id == rid)
    ctx = dict(
        course_id=rid,
        topic=course["title"],
        level=run.context["source"]["level"],
        chapter=body.chapter,
        seconds=round(body.seconds, 1),
        script=[dict(number=i, title=c["title"], text=c["text"]) for i, c in enumerate(chapters, 1)],
        current=chapters[body.chapter - 1],
    )
    example = run.context["source"].get("example")
    if example:
        code, result = author.verify_code(example)
        ctx["verified"] = {"source": code, "stdout": result}
        if example == "decorator":
            ctx["verified"]["closure"] = (
                "已检查 call 的自由变量为 fn，其闭包单元当前引用原函数 greet。保留的是对变量的访问，不是冻结值副本。"
            )
    return jobs.submit(
        store,
        run.goal_id,
        "assistant",
        dict(message=body.message, conversation_id=body.conversation_id, lesson_context=ctx),
    )


def report(db: Session, actor: m.Staff, page: int, size: int) -> list[dict]:
    result = []
    for row in db.scalars(
        select(m.Teaching).order_by(m.Teaching.id.desc()).offset((page - 1) * size).limit(size)
    ):
        info = svc.view(Store(db, row.user_id), row.run_id)
        info.pop("chapters")
        if actor.role != "admin":
            info["title"] = "用户专属课程"
            info["quality"].pop("sources", None)
        info["feedback"] = (
            row.feedback
            if actor.role == "admin"
            else [
                {"time": v["time"], "text": "详细内容仅管理员可见", "category": v["category"]}
                for v in row.feedback
            ]
        )
        info["user_id"] = row.user_id
        info["versions"] = {k: v for k, v in info["versions"].items() if k not in ("memory", "articles")}
        result.append(info)
    return result


def owner(db: Session, rid: int) -> Store:
    t = db.scalar(select(m.Teaching).where(m.Teaching.run_id == rid))
    if not t:
        raise HTTPException(404, "教学任务不存在")
    return Store(db, t.user_id)


def moderate(rid: int, action: str, db: Session, actor: m.Staff) -> dict:
    store = owner(db, rid)
    t = store.one(m.Teaching, m.Teaching.run_id == rid, lock=True)
    r = store.one(m.Run, m.Run.id == rid)
    if action == "regenerate":
        if t.review == "withdrawn":
            raise HTTPException(409, "请先修订已下架的内容")
        audit(db, actor, "teaching.regenerate", rid)
        new = svc.create(store, svc.Request.model_validate(r.context["request"]), True)
        db.commit()
        return {"id": new["id"]}
    if action == "approve":
        if (
            r.status != "SUCCESS"
            or t.review != "pending"
            or r.context["strategy"] != "motion"
            or not t.quality.get("requires_professional")
        ):
            raise HTTPException(409, "仅可审核已完成的待审动作")
        t.review = "approved"
        if not svc.authorized(db, r, t):
            raise HTTPException(409, "请先复核授权、动作版本与专业素材")
    else:
        t.review = "withdrawn"
    audit(db, actor, "teaching." + action, rid)
    db.commit()
    return {"review": t.review}


def public_availability(db: Session) -> dict:
    records = {a.slug: a for a in db.scalars(select(m.Material))}
    return {
        "reviewed": {
            key: bool(key in records and records[key].status == "approved" and records[key].license)
            for key in lessons.MOTION
        },
        "illustrations": not (
            "illustrations" in records and records["illustrations"].status == "offline"
        ),
    }


def inventory(db: Session) -> dict:
    registered = {a.slug: a for a in db.scalars(select(m.Material))}
    builtin = {k: ("动作视频", "CC0 · namnq/workout-free-videos") for k in sorted(lessons.MOTION)}
    builtin.update(
        {
            "illustrations": ("动作图片", "CC0 · open-exercise-illustrations"),
            "melo": ("中文音频", "MeloTTS · MIT"),
            "espeak-ng": ("英文音频", "eSpeak NG · GPL-3.0"),
            "teaching": ("教学脚本", author.VERSION),
        }
    )
    result = {}
    for key, (category, license) in builtin.items():
        a = registered.get(key)
        result[key] = dict(
            slug=key,
            category=category,
            license=a.license if a else license,
            revision=a.revision if a else 1,
            status=a.status if a else ("pending" if key in lessons.MOTION else "active"),
        )
    return result


class Asset(s.Strict):
    license: str = Field(min_length=3, max_length=240)
    status: Literal["approved", "offline", "active", "pending"]
    revision: int = Field(ge=1)


def review_asset(slug: str, body: Asset, db: Session, actor: m.Staff) -> dict:
    current = inventory(db).get(slug)
    if not current:
        raise HTTPException(404, "素材不存在")
    if (slug in lessons.MOTION and body.status == "active") or (
        slug not in lessons.MOTION and body.status in {"pending", "approved"}
    ):
        raise HTTPException(422, "该素材类型不支持该审核状态")
    a = db.scalar(select(m.Material).where(m.Material.slug == slug).with_for_update())
    if body.revision != (a.revision if a else 1):
        raise HTTPException(409, "素材已更新，请刷新")
    if not a:
        a = m.Material(slug=slug, category=current["category"])
        db.add(a)
    a.status = body.status
    a.license = body.license
    a.staff_id = actor.id
    a.revision = body.revision + 1
    db.flush()
    audit(db, actor, "teaching.asset." + body.status, a.id)
    db.commit()
    return inventory(db)[slug]
