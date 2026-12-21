from collections import defaultdict
from datetime import date, timedelta
from sqlalchemy import select
from app.repository import Store, public
from app import models as m


def local_day(goal: m.Goal, day: date) -> int:
    return (day - goal.start).days + 1


def capacity(store: Store, goal: m.Goal, start: date, end: date) -> dict[str, int]:
    profile = store.profile
    overrides = {
        c.day + timedelta(1): c.available
        for c in store.db.scalars(
            store.query(
                m.Checkin,
                m.Checkin.goal_id == goal.id,
                m.Checkin.day.between(start - timedelta(1), end - timedelta(1)),
            )
        )
    }
    limits = {}
    while start <= end:
        normal = min(goal.minutes, profile.minutes if start.weekday() < 5 else profile.weekend)
        limits[str(start)] = min(normal, overrides.get(start, normal))
        start += timedelta(1)
    return limits


def between(store: Store, gid: int, start: date, end: date) -> list[m.Task]:
    return list(
        store.db.scalars(
            store.query(
                m.Task, m.Task.goal_id == gid, m.Task.active, m.Task.day.between(start, end)
            ).order_by(m.Task.day, m.Task.slot)
        )
    )


def roadmap(store: Store, gid: int, number: int | None = None) -> dict:
    v = store.version(gid, number)
    phases = list(
        store.db.scalars(select(m.Phase).where(m.Phase.version_id == v.id).order_by(m.Phase.first))
    )
    return public(v) | {"phases": [public(p) for p in phases], "weeks": v.document["weeks"]}


def statistics(store: Store, gid: int, end: date | None = None, days: int = 100) -> dict:
    goal = store.goal(gid)
    end = end or store.today()
    start = max(goal.start, end - timedelta(days - 1)) if days < 100 else goal.start
    tasks = between(store, gid, start, end)
    checkins = list(
        store.db.scalars(
            store.query(m.Checkin, m.Checkin.goal_id == gid, m.Checkin.day.between(start, end)).order_by(
                m.Checkin.day
            )
        )
    )
    series = defaultdict(lambda: dict(minutes=0, actual=0, planned=0, done=0, checked=False))
    done = [t for t in tasks if t.status == "COMPLETED"]
    for task in tasks:
        point = series[str(task.day)]
        point["minutes"] += task.minutes
        point["actual"] += task.actual
        point["planned"] += 1
        point["done"] += int(task.status == "COMPLETED")
    for c in checkins:
        series[str(c.day)].update(checked=True, actual=c.actual)
    actual = sum(d["actual"] for d in series.values())
    planned = sum(t.minutes for t in tasks)
    day = local_day(goal, end)
    weeks = []
    for i in range(0, min(day, 100), 7):
        selected = [
            d for key, d in series.items() if i < local_day(goal, date.fromisoformat(key)) <= i + 7
        ]
        count = sum(d["planned"] for d in selected)
        weeks.append(
            dict(
                week=i // 7 + 1,
                rate=round(100 * sum(d["done"] for d in selected) / count) if count else 0,
                count=count,
            )
        )
    stages = []
    if goal.status in ("active", "completed"):
        for stage in roadmap(store, gid)["phases"]:
            selected = [t for t in tasks if stage["first"] <= local_day(goal, t.day) <= stage["last"]]
            stages.append(
                dict(
                    title=stage["title"],
                    reached=stage["reached"],
                    last=stage["last"],
                    planned=len(selected),
                    done=sum(t.status == "COMPLETED" for t in selected),
                )
            )
    missed = 0
    for i in range(max(0, (end - start).days + 1)):
        p = series.get(str(end - timedelta(i)))
        if not p or p["done"] == p["planned"]:
            break
        missed += 1
    return dict(
        start=str(start),
        end=str(end),
        day=max(0, min(day, 100)),
        remaining=max(0, min(100, 100 - day)),
        done=len(done),
        planned=len(tasks),
        rate=round(100 * len(done) / len(tasks), 1) if tasks else 0,
        minutes=planned,
        actual=actual,
        delta=actual - planned,
        streak_missed=missed,
        checked=len(checkins),
        deferred=sum(t.status == "DEFERRED" for t in tasks),
        achievements=[t.title for t in done[-8:]],
        difficulties=[c.difficulty for c in checkins if c.difficulty][-7:],
        series=dict(series),
        weeks=weeks,
        stages=stages,
        milestones=sum(s["reached"] for s in stages),
        available=checkins[-1].available if checkins and checkins[-1].day == end else None,
    )


def dashboard(store: Store, gid: int) -> dict:
    goal = store.goal(gid)
    day = store.today()
    data = statistics(store, gid, day)
    plan = roadmap(store, gid) if goal.status in ("active", "completed") else None
    return dict(
        goal=public(goal),
        plan=plan,
        stats=data,
        adjustments=plan["number"] - 1 if plan else 0,
        today=str(day),
        tasks=[public(t) for t in between(store, gid, day, day)],
        week=statistics(store, gid, day, 7),
        reviews=store.rows(m.Review, m.Review.goal_id == gid, limit=15),
        checkins=store.rows(m.Checkin, m.Checkin.goal_id == gid),
        notices=store.rows(m.Notice, limit=10),
        versions=[
            dict(number=v.number, reason=v.reason, created_at=v.created_at)
            for v in store.db.scalars(
                select(m.Version)
                .where(m.Version.plan_id == plan["plan_id"])
                .order_by(m.Version.number.desc())
            )
        ]
        if plan
        else [],
    )
