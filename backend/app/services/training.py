"""Plan snapshots shared by the assistant, training player and activity history."""

from collections import defaultdict
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app import models as m, schemas as s
from app.content_repository import snapshot
from app.repository import Store
from app.services.progress import between, local_day, capacity


def logs(store: Store, gid: int, tasks: list[m.Task]) -> dict[int, list[m.TrainingSet]]:
    ids = [t.id for t in tasks if t.workout]
    grouped = defaultdict(list)
    if ids:
        query = store.query(m.TrainingSet, m.TrainingSet.goal_id == gid, m.TrainingSet.task_id.in_(ids))
        for row in store.db.scalars(query.order_by(m.TrainingSet.id)):
            grouped[row.task_id].append(row)
    return grouped


def rows_for(task: m.Task, sets: list[m.TrainingSet], versions: dict) -> list[dict]:
    base = dict(
        task_id=task.id,
        revision=task.revision,
        minutes=task.minutes,
        priority=task.priority,
        kind=task.kind,
    )
    if not task.workout:
        return [
            dict(
                **base,
                name=task.title,
                status=task.status,
                first=task.steps[0],
                criteria=task.criteria,
                actual=task.actual,
            )
        ]
    rows = []
    for item in task.workout:
        key = item["exercise_id"]
        ex = versions[key, item.get("exercise_revision") or 1]
        entries = [
            dict(id=r.id, number=r.number, value=r.value, kg=r.kg, effort=r.effort)
            for r in sets
            if r.exercise_id == key
        ]
        status = "IN_PROGRESS" if entries else "PENDING"
        if len(entries) == item["sets"]:
            status = "COMPLETED"
        elif task.status == "SKIPPED":
            status = "SKIPPED"
        rows.append(
            dict(
                **base,
                **item,
                name=ex.name,
                unit=ex.unit,
                gear=ex.gear,
                group=ex.group,
                records=entries,
                done=len(entries),
                status=status,
                first=ex.steps[0],
            )
        )
    return rows


def overview(store: Store, gid: int, day: date, days: int = 7, detail: bool = False) -> dict:
    store.goal(gid)
    tasks = [t for t in between(store, gid, day - timedelta(days - 1), day) if t.workout]
    grouped = logs(store, gid, tasks)
    entries = [r for batch in grouped.values() for r in batch]
    result = dict(
        sessions=sum(t.status == "COMPLETED" for t in tasks),
        started=sum(bool(grouped[t.id]) for t in tasks),
        planned=len(tasks),
        sets=len(entries),
        target=sum(p["sets"] for t in tasks for p in t.workout),
        hard=sum(r.effort == "吃力" for r in entries),
    )
    if detail:
        versions = snapshot(store.db, tasks)
        result["history"] = [
            dict(
                day=str(t.day),
                title=t.title,
                status=t.status,
                actual=t.actual,
                note=t.note,
                rows=rows_for(t, grouped[t.id], versions),
            )
            for t in reversed(tasks)
        ]
    return result


def last_session(store: Store, gid: int, before: date, exercise_id: str = "") -> dict:
    """Look for a recorded session strictly before the given local day, skipping empty plans."""
    store.goal(gid)
    query = store.query(m.TrainingSet, m.TrainingSet.goal_id == gid)
    if exercise_id:
        query = query.where(m.TrainingSet.exercise_id == exercise_id)
    found = store.db.scalar(
        store.query(
            m.Task,
            m.Task.goal_id == gid,
            m.Task.active,
            m.Task.day < before,
            m.Task.id.in_(query.with_only_columns(m.TrainingSet.task_id)),
        )
        .order_by(m.Task.day.desc())
        .limit(1)
    )
    return brief(store, gid, found.day) if found else {}


def brief(store: Store, gid: int, day: date) -> dict:
    goal = store.goal(gid)
    version = store.version(gid)
    d = local_day(goal, day)
    phase = next((p for p in version.document["phases"] if p["first"] <= d <= p["last"]), None)
    tasks = between(store, gid, day, day)
    grouped = logs(store, gid, tasks)
    versions = snapshot(store.db, tasks)
    rows = [row for t in tasks for row in rows_for(t, grouped[t.id], versions)]
    if rows and not goal.training:
        from app.lessons import published_courses, task_lesson

        courses = published_courses(store.db)
        sources = {t.id: t.sources or [] for t in tasks}
        for row in rows:
            row["lesson"] = task_lesson(
                courses,
                {"title": goal.title, "outcome": goal.outcome},
                row["name"],
                row["first"],
                phase,
                sources[row["task_id"]],
            )
    open_rows = [r for r in rows if r["status"] in ("IN_PROGRESS", "PENDING")]
    nxt = min(
        open_rows,
        key=lambda r: (r["status"] != "IN_PROGRESS", ["高", "中", "低"].index(r["priority"])),
        default=None,
    )
    entry = store.db.scalar(store.query(m.Checkin, m.Checkin.goal_id == gid, m.Checkin.day == day))
    workout = next((t for t in tasks if t.workout), None)
    latest = grouped[workout.id][-1] if workout and grouped[workout.id] else None
    week = (d - 1) // 7 + 1 if phase else None
    upcoming = (
        next(
            (
                dict(day=str(t.day), title=t.title)
                for t in between(store, gid, day + timedelta(1), day + timedelta(7))
                if t.workout and t.status == "PENDING"
            ),
            None,
        )
        if goal.training
        else None
    )
    return dict(
        goal_id=gid,
        title=goal.title,
        version=version.number,
        day=str(day),
        index=d,
        week=week,
        phase=phase,
        objective=version.document["weeks"][week - 1] if week else None,
        fitness=bool(goal.training),
        recovery=any(t.kind == "恢复" for t in tasks),
        budget=capacity(store, goal, day, day)[str(day)] if phase else 0,
        minutes=sum(t.minutes for t in tasks),
        actual=entry.actual if entry else sum(t.actual for t in tasks),
        checked=bool(entry),
        rows=rows,
        done=sum(r["status"] == "COMPLETED" for r in rows),
        sets=sum(len(v) for v in grouped.values()),
        total_sets=sum(r.get("sets", 0) for r in rows),
        next=nxt,
        upcoming=upcoming,
        last_set=latest.id if latest else None,
        effort=latest.effort if latest else None,
        stopped=any(t.status == "SKIPPED" for t in tasks),
    )


def locked_task(store: Store, tid: int) -> m.Task:
    task = store.one(m.Task, m.Task.id == tid, m.Task.active)
    goal = store.goal(task.goal_id, lock=True)
    store.db.refresh(task)
    if goal.status != "active" or not task.active or not task.workout or task.day != store.today():
        raise HTTPException(409, "仅可记录当前目标今天的训练")
    return task


def advance(store: Store, task: m.Task, revision: int, **values):
    changed = store.db.execute(
        update(m.Task)
        .where(
            m.Task.id == task.id, m.Task.user_id == store.uid, m.Task.revision == revision, m.Task.active
        )
        .values(**values, revision=revision + 1)
    )
    if not changed.rowcount:
        raise HTTPException(409, "进度已变化，请刷新后重试")


def record(store: Store, tid: int, body: s.LogSet) -> dict:
    task = locked_task(store, tid)
    gid, day = task.goal_id, task.day
    old = store.db.scalar(store.query(m.TrainingSet, m.TrainingSet.nonce == body.nonce))
    data = body.model_dump(exclude={"revision", "actual"})
    if old:
        if old.task_id != tid or any(getattr(old, key) != value for key, value in data.items()):
            raise HTTPException(409, "该请求编号已使用")
        return brief(store, gid, day)
    if task.status not in ("PENDING", "IN_PROGRESS") or task.revision != body.revision:
        raise HTTPException(409, "进度已变化，请刷新后重试")
    completed = logs(store, gid, [task])[tid]
    rows = rows_for(task, completed, snapshot(store.db, [task]))
    current = next((r for r in rows if r["done"] < r["sets"]), None)
    if not current or body.exercise_id != current["exercise_id"] or body.number != current["done"] + 1:
        raise HTTPException(409, "请按计划顺序记录下一组")
    if body.kg is not None and "哑铃" not in current["gear"]:
        raise HTTPException(422, "仅哑铃动作可填写负重")
    if current["unit"] == "次" and body.value > 500:
        raise HTTPException(422, "请核对实际次数")
    final = len(completed) + 1 == sum(p["sets"] for p in task.workout)
    if body.actual and not final:
        raise HTTPException(422, "总时长请在最后一组填写")
    advance(
        store,
        task,
        body.revision,
        status="COMPLETED" if final else "IN_PROGRESS",
        actual=body.actual or task.actual,
    )
    try:
        store.add(m.TrainingSet, task_id=tid, goal_id=gid, **data)
        store.db.commit()
    except IntegrityError:
        store.db.rollback()
        raise HTTPException(409, "该组已记录，请刷新") from None
    return brief(store, gid, day)


def undo(store: Store, tid: int, sid: int, revision: int) -> dict:
    task = locked_task(store, tid)
    gid, day = task.goal_id, task.day
    completed = logs(store, gid, [task])[tid]
    if task.status not in ("IN_PROGRESS", "COMPLETED") or not completed or completed[-1].id != sid:
        raise HTTPException(409, "只能撤销最近一组")
    if store.db.scalar(store.query(m.Checkin, m.Checkin.goal_id == gid, m.Checkin.day == day)):
        raise HTTPException(409, "已打卡的训练不能撤销")
    advance(store, task, revision, status="IN_PROGRESS" if len(completed) > 1 else "PENDING", actual=0)
    store.db.delete(completed[-1])
    store.db.commit()
    return brief(store, gid, day)
