from datetime import date, timedelta
from collections import Counter
from fastapi import HTTPException
from sqlalchemy import select, update
from app import models as m, content_repository
from app.repository import Store, public
from app.schemas import Batch, Item, EditTask, Roadmap, Diary
from app.services.progress import local_day, between, capacity


def validate(tasks: list[dict], limits: dict[str, int]) -> None:
    batch = Batch.model_validate({"tasks": tasks})
    totals = Counter()
    seen = set()
    for item in batch.tasks:
        key = str(item.day)
        if (key, item.title) in seen:
            raise ValueError("当天行动重复")
        seen.add((key, item.title))
        totals[key] += item.minutes
        if totals[key] > limits.get(key, 0):
            raise ValueError("超出当日可用时间")
    if any(value > 0 and not totals[k] for k, value in limits.items()):
        raise ValueError("存在未安排的可用日期")


def window(store: Store, goal: m.Goal, kind: str, asof: date, target: int | None = None) -> dict:
    first = goal.start if kind == "plan" else max(goal.start, asof + timedelta(int(kind == "review")))
    last = min(first + timedelta(6), goal.start + timedelta(99))
    limits = capacity(store, goal, first, last)
    existing = between(store, goal.id, first, last)
    before = []
    for task in existing:
        key = str(task.day)
        if kind == "daily" or task.status != "PENDING" or task.slot >= 100:
            if kind == "daily":
                limits.pop(key, None)
            elif key in limits:
                limits[key] = max(0, limits[key] - task.minutes)
        else:
            before.append(public(task))
    if target is not None:
        limits = {k: min(v, target) for k, v in limits.items()}
    return {"limits": limits, "before": before}


def difference(before: list[dict], after: list[dict]) -> dict:
    def keyed(items: list[dict]) -> dict:
        counter = Counter()
        result = {}
        for t in items:
            key = t["day"]
            counter[key] += 1
            result[key, counter[key]] = {
                k: t.get(k, []) if k in ("workout", "sources") else t[k] for k in Item.model_fields
            }
        return result

    old, new = keyed(before), keyed(after)
    return {
        "added": [v for k, v in new.items() if k not in old],
        "removed": [v for k, v in old.items() if k not in new],
        "changed": [{"before": old[k], "after": v} for k, v in new.items() if k in old and old[k] != v],
        "old_minutes": sum(t["minutes"] for t in before),
        "new_minutes": sum(t["minutes"] for t in after),
    }


def persist(store: Store, run: m.Run, state: dict) -> dict:
    db = store.db
    goal = store.goal(run.goal_id, lock=True)
    old = db.scalar(select(m.Version).where(m.Version.run_id == run.id))
    if old:
        return {"version": old.number}
    if run.kind == "daily" and db.scalar(store.query(m.Task, m.Task.run_id == run.id)):
        return {"generated": True}
    base = state["base"]
    asof = date.fromisoformat(state["asof"])
    if run.kind == "review" and asof < store.today():
        raise HTTPException(409, "提案已跨日，请重新复盘")
    fresh = window(store, goal, run.kind, asof, state.get("target"))
    # A concurrent or recovered daily run may already have filled every eligible date.
    # Never use an outdated suggestion to replace existing tasks.
    if run.kind == "daily" and not any(fresh["limits"].values()):
        return {"version": store.version(goal.id).number, "generated": 0}
    if fresh != state["window"]:
        raise HTTPException(409, "任务或时间预算已变化，请重新生成")
    tasks = state["tasks"]
    validate(tasks, fresh["limits"])
    content_repository.check_release(db, tasks)
    road = Roadmap.model_validate(state["road"]).model_dump()
    if run.kind == "daily":
        v = store.version(goal.id)
        if v.number != base:
            raise HTTPException(409, "版本已变化")
        phases = db.scalars(select(m.Phase).where(m.Phase.version_id == v.id)).all()
    else:
        reached = set()
        if run.kind == "plan":
            if goal.status != "draft":
                raise HTTPException(409, "该目标已有计划")
            goal.status = "active"
            goal.analysis = state["analysis"]
            plan = store.add(m.Plan, goal_id=goal.id, version=1)
        else:
            current = store.version(goal.id)
            reached = {
                p.milestone
                for p in db.scalars(
                    select(m.Phase).where(m.Phase.version_id == current.id, m.Phase.reached)
                )
            }
            plan = store.one(m.Plan, m.Plan.goal_id == goal.id)
            result = db.execute(
                update(m.Plan)
                .where(m.Plan.id == plan.id, m.Plan.version == base)
                .values(version=base + 1)
            )
            if result.rowcount != 1:
                raise HTTPException(409, "版本已变化，请重新复盘")
            ids = [t["id"] for t in fresh["before"]]
            db.execute(
                update(m.Task)
                .where(
                    m.Task.id.in_(ids),
                    m.Task.user_id == store.uid,
                    m.Task.status == "PENDING",
                    m.Task.day > store.today(),
                )
                .values(active=False)
            )
            store.one(m.Adjustment, m.Adjustment.run_id == run.id).status = "accepted"
            db.execute(
                update(m.Adjustment)
                .where(
                    m.Adjustment.goal_id == goal.id,
                    m.Adjustment.user_id == store.uid,
                    m.Adjustment.base == base,
                    m.Adjustment.run_id != run.id,
                    m.Adjustment.status == "pending",
                )
                .values(status="superseded")
            )
        v = m.Version(
            plan_id=plan.id,
            run_id=run.id,
            number=base + 1,
            document=road | {"tasks": tasks, "target": state.get("target")},
            reason=state.get("revision", {}).get("reason", "首次确认百日计划"),
        )
        db.add(v)
        db.flush()
        phases = [
            m.Phase(version_id=v.id, **p, reached=p["milestone"] in reached) for p in road["phases"]
        ]
        db.add_all(
            phases
            + [m.Week(version_id=v.id, number=i, objective=w) for i, w in enumerate(road["weeks"], 1)]
        )
        db.flush()
    counter = Counter()
    for raw in tasks:
        task = Item.model_validate(raw)
        d = local_day(goal, task.day)
        phase = next(p for p in phases if p.first <= d <= p.last)
        counter[d] += 1
        db.add(
            m.Task(
                user_id=store.uid,
                goal_id=goal.id,
                version_id=v.id,
                phase_id=phase.id,
                run_id=run.id,
                slot=counter[d],
                **task.model_dump(),
            )
        )
    db.commit()
    return {"version": v.number, "generated": len(tasks)}


def edit(store: Store, tid: int, body: EditTask) -> dict:
    db = store.db
    original = store.one(m.Task, m.Task.id == tid, m.Task.active)
    goal = store.goal(original.goal_id, lock=True)
    db.refresh(original)
    if not original.active or original.revision != body.revision:
        raise HTTPException(409, "请刷新后重试")
    fields = body.model_dump(exclude_none=True, exclude={"revision"})
    status = body.status or original.status
    if original.workout and status != original.status and status != "SKIPPED":
        raise HTTPException(409, "请在训练页逐组记录，未完成可选择结束本次训练")
    if status != original.status and (
        original.status not in ("PENDING", "IN_PROGRESS") or status == "PENDING"
    ):
        raise HTTPException(409, "已结算的任务不能改变状态")
    if status in ("COMPLETED", "IN_PROGRESS") and original.day > store.today():
        raise HTTPException(409, "尚未到任务日期")
    if "link" in body.model_fields_set:
        fields["link"] = str(body.link) if body.link else ""
    if body.postponed_to and body.status != "DEFERRED":
        raise HTTPException(422, "请选择延期操作")
    if body.status == "DEFERRED":
        day = body.postponed_to
        if (
            not day
            or day <= max(original.day, store.today())
            or local_day(goal, day) > 100
            or original.status == "DEFERRED"
        ):
            raise HTTPException(422, "延期日期需在未来且不超出百日范围")
        tasks = between(store, goal.id, day, day)
        if sum(t.minutes for t in tasks) + original.minutes > capacity(store, goal, day, day)[str(day)]:
            raise HTTPException(409, "该日剩余时间不足，请选择其他日期")
        v = store.version(goal.id)
        phase = db.scalar(
            select(m.Phase).where(
                m.Phase.version_id == v.id,
                m.Phase.first <= local_day(goal, day),
                m.Phase.last >= local_day(goal, day),
            )
        )
        copy = {k: getattr(original, k) for k in Item.model_fields if k != "day"}
        store.add(
            m.Task,
            goal_id=goal.id,
            day=day,
            phase_id=phase.id,
            version_id=v.id,
            run_id=original.run_id,
            slot=max([99] + [t.slot for t in tasks]) + 1,
            **copy,
        )
    changed = db.execute(
        update(m.Task)
        .where(
            m.Task.id == tid,
            m.Task.revision == body.revision,
            m.Task.active,
            m.Task.user_id == store.uid,
        )
        .values(**fields, revision=body.revision + 1)
    )
    if not changed.rowcount:
        raise HTTPException(409, "请刷新后重试")
    db.commit()
    return public(original)


def checkin(store: Store, gid: int, body: Diary) -> m.Checkin:
    goal = store.goal(gid, lock=True)
    if goal.status != "active" or not 1 <= local_day(goal, body.day) <= 100 or body.day > store.today():
        raise HTTPException(422, "不在可打卡日期内")
    if (
        goal.training
        and body.day == store.today()
        and any(
            t.workout and t.status in ("PENDING", "IN_PROGRESS")
            for t in between(store, gid, body.day, body.day)
        )
    ):
        raise HTTPException(409, "请先完成训练，或在训练中心提前结束并保留记录")
    if body.recovery_revision is not None:
        if not goal.training or body.day != store.today():
            raise HTTPException(409, "只能在今天的健身目标中确认恢复记录")
        recovery = store.one(
            m.Task, m.Task.active, m.Task.goal_id == gid, m.Task.day == body.day, m.Task.kind == "恢复"
        )
        updated = store.db.execute(
            update(m.Task)
            .where(
                m.Task.user_id == store.uid,
                m.Task.id == recovery.id,
                m.Task.active,
                m.Task.revision == body.recovery_revision,
                m.Task.status.in_(["PENDING", "IN_PROGRESS"]),
            )
            .values(status="COMPLETED", actual=body.actual, revision=body.recovery_revision + 1)
        )
        if not updated.rowcount:
            raise HTTPException(409, "恢复任务已更新，请刷新后重试")
    return store.add(m.Checkin, goal_id=gid, **body.model_dump(exclude={"recovery_revision"}))
