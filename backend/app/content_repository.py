"""Shared content reads. Public feeds never include drafts, staff ids or private account data."""

from datetime import date
from fastapi import HTTPException
from app.lessons import clip_for
from sqlalchemy import select, func, tuple_, or_
from sqlalchemy.orm import Session

from app import models as m
from app.content_types import Kind
from app.fitness.catalog import Exercise

C = m.Content
V = m.ContentRevision


def lock_edits(db: Session) -> None:
    """Serialize short staff edits on PostgreSQL, including publish-by-name and reference changes."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(100, 4)))


def live(db: Session, *kinds: str) -> list[m.Content]:
    return list(
        db.scalars(select(C).where(C.kind.in_(kinds), C.state == "published").order_by(C.rank, C.id))
    )


def choices(db: Session) -> list[dict]:
    rows = db.scalars(select(C).where(C.kind == "exercise", C.state != "deleted").order_by(C.rank, C.id))
    return [
        dict(
            key=r.key,
            title=r.title,
            state=r.state,
            **{k: r.payload[k] for k in ("group", "gear", "standing", "unit", "frames")},
        )
        for r in rows
    ]


def picture(db: Session, token: str, *, internal: bool) -> bytes:
    query = select(m.Picture.data).where(m.Picture.token == token)
    data = db.scalar(query if internal else query.where(m.Picture.released))
    if not data:
        raise HTTPException(404, "图片不存在")
    return data


def exercise(row: m.Content | m.ContentRevision) -> Exercise:
    return Exercise(
        id=row.key,
        version=row.revision,
        name=row.title,
        **(row.payload | {"clip": clip_for(row.key, row.title, row.payload)}),
    )


def catalog(db: Session) -> dict[str, Exercise]:
    return {row.key: exercise(row) for row in live(db, "exercise")}


def snapshot(db: Session, tasks: list[m.Task]) -> dict[tuple[str, int], Exercise]:
    """Pre-migration plans refer to release 1 of the original exercise."""
    keys = {(p["exercise_id"], p.get("exercise_revision") or 1) for t in tasks for p in t.workout}
    if not keys:
        return {}
    records = db.scalars(select(V).where(tuple_(V.key, V.revision).in_(keys), V.state == "published"))
    result = {(r.key, r.revision): exercise(r) for r in records}
    if len(result) != len(keys):
        raise HTTPException(409, "该训练的动作版本不完整，请联系管理员")
    return result


def eligible(ex: Exercise, recipe: dict) -> bool:
    return ex.gear in ("徒手", "墙面", recipe["gear"]) and (not recipe["standing_only"] or ex.standing)


def slots(recipe: dict) -> list[str]:
    return recipe["warmups"] + recipe["moves"] + [recipe["cooldown"]]


def invalid_slot(key: str, recipe: dict, ex: Exercise) -> str:
    if not eligible(ex, recipe):
        return f"{ex.name} 与器械或姿势不匹配"
    if key in recipe["warmups"] and (ex.group != "热身" or ex.unit != "秒"):
        return f"{ex.name} 需要是按秒记录的热身动作"
    if key == recipe["cooldown"] and (ex.group != "拉伸" or ex.unit != "秒"):
        return f"{ex.name} 需要是按秒记录的拉伸动作"
    if key in recipe["moves"] and ex.group in ("热身", "拉伸"):
        return f"{ex.name} 不能用作主训练"
    return ""


def issues(recipe: dict, exercises: dict[str, Exercise]) -> list[str]:
    problems = []
    for i, key in enumerate(slots(recipe)):
        ex = exercises.get(key)
        problem = invalid_slot(key, recipe, ex) if ex else f"第 {i + 1} 个动作未上架"
        if problem:
            problems.append(problem)
    return problems


def item(db: Session, kind: Kind, ident: int, *, lock: bool = False) -> m.Content:
    query = select(C).where(C.kind == kind, C.id == ident)
    row = db.scalar(query.with_for_update() if lock else query)
    if not row:
        raise HTTPException(404, "未找到这条内容")
    return row


def referencing(db: Session, key: str) -> list[m.Content]:
    return [r for r in live(db, "routine") if key in slots(r.payload)]


def substituted(recipe: dict, old: str, new: str) -> dict:
    def swap(k: str) -> str:
        return new if k == old else k

    return recipe | dict(
        warmups=list(map(swap, recipe["warmups"])),
        moves=list(map(swap, recipe["moves"])),
        cooldown=swap(recipe["cooldown"]),
    )


def compatible(
    origin: m.Content, target: m.Content, routines: list[m.Content], exercises: dict[str, Exercise]
) -> bool:
    if origin.key == target.key or target.state != "published" or not routines:
        return False
    if any(origin.payload[k] != target.payload[k] for k in ("group", "unit")):
        return False
    return all(
        target.key not in slots(r.payload)
        and not issues(substituted(r.payload, origin.key, target.key), exercises)
        for r in routines
    )


def impact(db: Session, ident: int) -> dict:
    origin = item(db, "exercise", ident)
    routines = referencing(db, origin.key)
    pool = live(db, "exercise")
    exercises = {c.key: exercise(c) for c in pool}

    def ref(r: m.Content) -> dict:
        return dict(id=r.id, revision=r.revision, title=r.title)

    return dict(
        revision=origin.revision,
        routines=[ref(r) for r in routines],
        candidates=[
            ref(c) | dict(gear=c.payload["gear"], muscle=c.payload["muscle"])
            for c in pool
            if compatible(origin, c, routines, exercises)
        ],
    )


def staff_view(row: m.Content, staff: str | None = None) -> dict:
    return dict(
        id=row.id,
        key=row.key,
        title=row.title,
        kind=row.kind,
        rank=row.rank,
        state=row.state,
        payload=row.payload,
        revision=row.revision,
        updated_at=row.updated_at,
        editor=staff,
    )


def listing(db: Session, kind: Kind, q: str, state: str, page: int, size: int, group: str) -> dict:
    constraints = [C.kind == kind]
    if q:
        constraints.append(
            or_(
                C.title.icontains(q, autoescape=True),
                C.key.icontains(q, autoescape=True),
                *[
                    C.payload[key].as_string().icontains(q, autoescape=True)
                    for key in ("english", "muscle", "gear", "category", "focus", "summary")
                ],
            )
        )
    group_key = {
        "exercise": "group",
        "routine": "focus",
        "article": "category",
        "prompt": "scope",
        "banner": "scope",
        "direction": "icon",
    }[kind]
    if group:
        constraints.append(C.payload[group_key].as_string() == group)
    counts = dict(db.execute(select(C.state, func.count()).where(*constraints).group_by(C.state)).all())
    query = (
        select(C, m.Staff.name)
        .outerjoin(m.Staff, m.Staff.id == C.updated_by)
        .where(*constraints, C.state == state if state else C.state != "deleted")
        .order_by(C.rank, C.id)
    )
    items = [
        staff_view(row, name) for row, name in db.execute(query.offset((page - 1) * size).limit(size))
    ]
    if kind == "exercise":
        routines = live(db, "routine")
        for row in items:
            row["references"] = sum(row["key"] in slots(r.payload) for r in routines)
    if kind == "routine":
        exercises = catalog(db)
        for row in items:
            row["warnings"] = issues(row["payload"], exercises)
    groups = db.scalars(select(C.payload[group_key].as_string()).where(C.kind == kind).distinct())
    return dict(
        items=items,
        groups=sorted(v for v in groups if v),
        counts=counts,
        page=page,
        size=size,
        total=counts.get(state, 0) if state else sum(v for k, v in counts.items() if k != "deleted"),
    )


def history(db: Session, row: m.Content, page: int, size: int) -> dict:
    query = (
        select(V, m.Staff.name)
        .outerjoin(m.Staff, m.Staff.id == V.staff_id)
        .where(V.key == row.key)
        .order_by(V.revision.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return dict(
        total=row.revision,
        page=page,
        size=size,
        items=[
            dict(
                title=r.title,
                rank=r.rank,
                state=r.state,
                revision=r.revision,
                action=r.action,
                updated_at=r.created_at,
                editor=name,
                payload=r.payload,
            )
            for r, name in db.execute(query)
        ],
    )


def feed(db: Session, today: date) -> dict:
    result = {k: [] for k in ("direction", "prompt", "banner", "article")}
    for row in live(db, *result):
        data = row.payload.copy()
        if row.kind == "banner" and not (
            (data.get("start") or "0000") <= str(today) <= (data.get("end") or "9999")
        ):
            continue
        if row.kind == "article":
            data.pop("body")
            data.pop("link")
        result[row.kind].append(dict(id=row.id, title=row.title, revision=row.revision, **data))
    return result


def article(db: Session, ident: int) -> dict:
    row = item(db, "article", ident)
    if row.state != "published":
        raise HTTPException(404, "教程已下架")
    return dict(title=row.title, **row.payload)


def check_release(db: Session, tasks: list[dict]) -> None:
    wanted = {}
    for task in tasks:
        for ref in task.get("sources", []):
            wanted[ref["key"]] = ref["revision"]
        for part in task.get("workout", []):
            wanted[part["exercise_id"]] = part.get("exercise_revision") or 1
            if part.get("routine_key"):
                wanted[part["routine_key"]] = part["routine_revision"]
    if not wanted:
        return
    current = dict(
        db.execute(
            select(C.key, C.revision)
            .where(C.key.in_(wanted), C.state == "published")
            .order_by(C.id)
            .with_for_update()
        ).all()
    )
    if current != wanted:
        raise HTTPException(409, "审批期间教程、方向或训练内容已更新，请重新生成计划再确认")
