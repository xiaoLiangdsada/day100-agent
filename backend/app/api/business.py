from datetime import date
from typing import Literal, Annotated
from fastapi import APIRouter, Query, Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from pydantic import BaseModel
from app import models as m, schemas as s
from app.agents import memory
from app.core.security import Account
from app.repository import public
from app.services import plans, progress, jobs, events, training
from app.fitness import program
from app.fitness.catalog import Exercise
from app import content_repository as content

from app.api.protocol import WrappedRoute

router = APIRouter(route_class=WrappedRoute)
Page = Annotated[int, Query(ge=1, le=10000)]
Size = Annotated[int, Query(ge=1, le=100)]


@router.post("/goals")
def create(body: s.GoalIn, store: Account) -> dict:
    return jobs.create_goal(store, body)


@router.get("/goals")
def goals(store: Account, page: Page = 1, size: Size = 50) -> list[dict]:
    return store.rows(m.Goal, limit=size, page=page)


@router.get("/goals/{gid}")
def board(gid: int, store: Account) -> dict:
    return progress.dashboard(store, gid)


@router.get("/goals/{gid}/versions/{number}")
def plan(gid: int, number: int, store: Account) -> dict:
    return progress.roadmap(store, gid, number)


@router.post("/goals/{gid}/milestones/{pid}")
def milestone(gid: int, pid: int, store: Account) -> dict:
    store.goal(gid, lock=True)
    current = store.version(gid)
    phase = store.db.scalar(select(m.Phase).where(m.Phase.id == pid, m.Phase.version_id == current.id))
    if not phase:
        raise HTTPException(404, "里程碑不存在")
    phase.reached = True
    store.db.commit()
    return public(phase)


@router.get("/goals/{gid}/tasks")
def tasks(gid: int, day: date, store: Account) -> list[dict]:
    store.goal(gid)
    return [public(t) for t in progress.between(store, gid, day, day)]


@router.get("/exercises")
def exercises(store: Account) -> list[Exercise]:
    return list(content.catalog(store.db).values())


@router.get("/tasks/{tid}/exercises/{key}")
def historical_exercise(tid: int, key: str, store: Account) -> Exercise:
    task = store.one(m.Task, m.Task.id == tid)
    part = next((p for p in task.workout if p["exercise_id"] == key), None)
    if not part:
        raise HTTPException(404, "该行动没有这个动作")
    return content.snapshot(store.db, [task])[key, part.get("exercise_revision") or 1]


@router.get("/content")
def app_content(store: Account) -> dict:
    return content.feed(store.db, store.today())


@router.get("/content/training")
def training_options(store: Account) -> list[dict]:
    return program.options(store.db)


@router.get("/content/articles/{ident}")
def read_article(ident: int, store: Account) -> dict:
    return content.article(store.db, ident)


@router.get("/goals/{gid}/brief")
def brief(gid: int, store: Account, day: date | None = None) -> dict:
    return training.brief(store, gid, day or store.today())


@router.get("/goals/{gid}/training")
def history(gid: int, store: Account, days: int = Query(7, ge=1, le=100)) -> dict:
    return training.overview(store, gid, store.today(), days, detail=True)


@router.post("/tasks/{tid}/sets")
def record(tid: int, body: s.LogSet, store: Account) -> dict:
    return training.record(store, tid, body)


@router.delete("/tasks/{tid}/sets/{sid}")
def undo(tid: int, sid: int, store: Account, revision: int = Query(ge=0)) -> dict:
    return training.undo(store, tid, sid, revision)


@router.patch("/tasks/{tid}")
def edit(tid: int, body: s.EditTask, store: Account) -> dict:
    return plans.edit(store, tid, body)


@router.post("/goals/{gid}/checkins")
def checkin(gid: int, body: s.Diary, store: Account) -> dict:
    return jobs.record_day(store, gid, body)


@router.get("/goals/{gid}/adjustments")
def adjustments(gid: int, store: Account, page: Page = 1, size: Size = 30) -> list[dict]:
    return store.rows(m.Adjustment, m.Adjustment.goal_id == gid, limit=size, page=page)


@router.post("/goals/{gid}/jobs/{kind}")
def submit(
    gid: int,
    kind: Literal["plan", "daily", "review", "assistant", "summary"],
    body: s.Command,
    store: Account,
) -> dict:
    if kind == "assistant" and not body.message:
        raise HTTPException(422, "请输入问题")
    return jobs.submit(store, gid, kind, body.model_dump())


@router.get("/runs")
def runs(
    store: Account,
    gid: int | None = None,
    page: Page = 1,
    size: Size = 30,
    kind: Literal["assistant"] | None = None,
) -> list[dict]:
    filters = [m.Run.goal_id == gid] if gid else []
    if kind:
        filters.append(m.Run.kind == kind)
    filters.append(
        ~m.Run.conversation_id.in_(
            store.query(m.Conversation, m.Conversation.deleted.is_(True)).with_only_columns(
                m.Conversation.id
            )
        )
        | m.Run.conversation_id.is_(None)
    )
    return store.rows(m.Run, *filters, limit=size, page=page)


@router.get("/runs/{rid}")
def detail(rid: int, store: Account) -> dict:
    return events.describe(store, rid)


@router.post("/runs/{rid}/{action}")
def transition(
    rid: int, action: Literal["cancel", "retry", "resume"], body: s.Decision, store: Account
) -> dict:
    return jobs.transition(store, rid, action, body)


@router.get("/runs/{rid}/events")
def stream(
    rid: int, store: Account, cursor: int = Query(0, ge=0), last_event_id: int = Header(0, ge=0)
) -> StreamingResponse:
    store.one(m.Run, m.Run.id == rid)
    store.db.close()
    return StreamingResponse(
        events.stream(rid, max(cursor, last_event_id)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


class Note(BaseModel):
    content: s.Text
    category: Literal[
        "fact",
        "preference",
        "goal",
        "habit",
        "ability",
        "knowledge",
        "difficulty",
        "achievement",
        "decision",
        "explicit",
    ] = "fact"


@router.get("/memories")
def memories(store: Account, page: Page = 1, size: Size = 50) -> list[dict]:
    return store.rows(m.Memory, limit=size, page=page)


@router.post("/memories")
def remember(body: Note, store: Account) -> dict:
    entry = memory.save(store, body.content, "用户填写", category=body.category)
    store.db.commit()
    return public(entry)


@router.put("/memories/{mid}")
def update_memory(mid: int, body: Note, store: Account) -> dict:
    entry = store.one(m.Memory, m.Memory.id == mid)
    entry.content = body.content[:1000]
    entry.source = "用户修订"
    entry.confirmed = True
    entry.confidence = 1
    if "category" in body.model_fields_set:
        entry.category = body.category
    spec = memory.encoder(store.db) if not store.db.get(m.User, store.uid).demo else None
    entry.embedding = memory.embed(entry.content, spec)
    entry.space = memory.space(spec)
    store.db.commit()
    return public(entry)


@router.delete("/memories/{mid}")
def forget(mid: int, store: Account) -> dict:
    store.db.delete(store.one(m.Memory, m.Memory.id == mid))
    store.db.commit()
    return {}


@router.get("/notifications")
def notifications(store: Account, page: Page = 1, size: Size = 20) -> list[dict]:
    return store.rows(m.Notice, limit=size, page=page)


@router.post("/notifications/{nid}/seen")
def read_notice(nid: int, store: Account) -> dict:
    notice = store.one(m.Notice, m.Notice.id == nid)
    notice.seen = True
    store.db.commit()
    return public(notice)
