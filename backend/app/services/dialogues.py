"""Threads contain ordered paid or local assistant runs. Each run is one immutable message pair."""

from fastapi import HTTPException
from sqlalchemy import update
from app import models as m
from app.core.db import now
from app.repository import Store, public


def thread(s: Store, cid: int, lock=False) -> m.Conversation:
    return s.one(m.Conversation, m.Conversation.id == cid, m.Conversation.deleted.is_(False), lock=lock)


def create(s: Store, gid: int | None, title: str) -> m.Conversation:
    if gid is not None:
        s.goal(gid)
    return s.add(m.Conversation, goal_id=gid, title=title)


def conversations(s: Store, gid: int | None, page: int, size: int) -> list[dict]:
    c = m.Conversation
    rows = s.db.scalars(
        s.query(c, c.goal_id == gid, c.deleted.is_(False))
        .order_by(c.touched.desc(), c.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return [{k: v for k, v in public(r).items() if k != "summary"} for r in rows]


def choose(s: Store, gid: int | None, cid: int | None) -> m.Conversation:
    c = m.Conversation
    if cid:
        row = thread(s, cid, True)
        if row.goal_id != gid:
            raise HTTPException(404, "对话不存在")
    else:
        s.one(m.Profile, lock=True)
        row = s.db.scalar(
            s.query(c, c.goal_id == gid, c.deleted.is_(False))
            .order_by(c.touched.desc(), c.id.desc())
            .limit(1)
            .with_for_update()
        )
        if not row:
            row = create(s, gid, "新对话")
    row.touched = now()
    return row


def history(s: Store, cid: int, before: int | None = None, size: int = 30) -> list[dict]:
    thread(s, cid)
    r = m.Run
    filters = [r.conversation_id == cid, r.kind == "assistant"]
    if before:
        filters.append(r.id < before)
    return s.rows(r, *filters, limit=size)


def ensure_idle(s: Store, cid: int):
    if s.db.scalar(
        s.query(m.Run, m.Run.conversation_id == cid, m.Run.status.in_(["PENDING", "RUNNING"])).limit(1)
    ):
        raise HTTPException(409, "本对话正在生成回复，请稍后再操作")


def remove(s: Store, cid: int):
    row = thread(s, cid, True)
    ensure_idle(s, cid)
    row.deleted = True
    row.title = "已删除"
    row.summary = []
    # Retain only metering/trace fields in run history. Never list this thread again.
    s.db.execute(
        update(m.Run)
        .where(m.Run.user_id == s.uid, m.Run.conversation_id == cid)
        .values(output={}, context={})
    )
    s.db.commit()


def pair(r: m.Run) -> dict:
    data = r.output
    return dict(
        message_id=r.id,
        question=data["question"],
        answer=data["answer"],
        exercise_id=data.get("exercise_id"),
        topic=data.get("topic"),
        day=(data.get("brief") or {}).get("day"),
    )


def context(s: Store, run: m.Run) -> tuple[list, list]:
    """Bounded extractive summary, incremental cursor, original source IDs, no inferred preferences."""
    r = m.Run
    if not run.conversation_id:
        return [], []
    row = thread(s, run.conversation_id, True)
    q = s.query(
        r,
        r.kind == "assistant",
        r.conversation_id == row.id,
        r.goal_id == run.goal_id,
        r.status == "SUCCESS",
        r.id < run.id,
    )
    recent = list(reversed(list(s.db.scalars(q.order_by(r.id.desc()).limit(5)))))
    if recent:
        for old in s.db.scalars(q.where(r.id > row.through, r.id < recent[0].id).order_by(r.id)):
            if not old.output.get("question"):
                continue
            row.summary = compress(row.summary, pair(old))
            row.through = old.id
    s.db.commit()
    return [pair(t) for t in recent if t.output.get("question")], [
        x for x in row.summary if x["message_id"] < run.id
    ]


def compress(summary: list, turn: dict) -> list:
    # Quote user statements. Assistant suggestions are never promoted to personal facts.
    kind = turn.get("topic")
    text = turn["question"]
    if kind == "unsupported":
        return summary
    item = dict(message_id=turn["message_id"], user_quote=text[:200], topic=kind)
    if turn.get("day"):
        item["day"] = turn["day"]
    if kind in ("clarify", "create", "plan", "adjust", "study", "tutorial", "video"):
        item["assistant_excerpt"] = turn["answer"][:125]
    if kind in ("chat", "other") and len(text) < 6:
        return summary
    entries = [t for t in summary if t["user_quote"] != item["user_quote"]] + [item]
    # Reserve anchors for early facts, pending constraints and recent decisions.
    anchors = [
        v for v in entries if v["topic"] in ("profile", "memory", "create", "adjust", "clarify", "chat")
    ]
    keep = {v["message_id"] for v in anchors[:4] + anchors[-4:] + entries[:2] + entries[-8:]}
    return [v for v in entries if v["message_id"] in keep]
