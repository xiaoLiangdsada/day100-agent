"""Explicit, read-only aggregate and directory queries. Never serialize a customer ORM entity."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from sqlalchemy import select, func, or_, case, distinct
from sqlalchemy.orm import Session
from app import models as m
from app.core.db import now, postgres

TZ = ZoneInfo("Asia/Shanghai")


def iso(v):
    if v is None:
        return None
    if isinstance(v, datetime) and not v.tzinfo:
        v = v.replace(tzinfo=ZoneInfo("UTC"))
    return v.isoformat()


def today():
    return now().astimezone(TZ).date()


def midnight(day: date):
    return datetime.combine(day, datetime.min.time(), TZ).astimezone(ZoneInfo("UTC"))


def bucket(column):
    if postgres:
        return func.to_char(func.timezone("Asia/Shanghai", column), "YYYY-MM-DD")
    return func.date(column, "+8 hours")


def pagination(db: Session, query, page: int, size: int):
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    items = [
        {k: iso(v) if isinstance(v, date) else v for k, v in row.items()}
        for row in db.execute(query.limit(size).offset((page - 1) * size)).mappings()
    ]
    return dict(total=total, page=page, size=size, items=items)


def rollup(db: Session, days: int):
    end = today()
    start = end - timedelta(days - 1)
    first = midnight(start)
    series = {
        str(start + timedelta(i)): dict(
            day=str(start + timedelta(i)), members=0, checkins=0, done=0, runs=0, failed=0
        )
        for i in range(days)
    }

    def fill(query, *names):
        for day, *values in db.execute(query):
            if str(day) in series:
                series[str(day)].update(zip(names, values))

    def count(model, *criteria):
        return db.scalar(select(func.count()).select_from(model).where(*criteria))

    dates = bucket(m.User.created_at)
    fill(
        select(dates, func.count(m.User.id)).where(m.User.created_at >= first).group_by(dates), "members"
    )
    fill(
        select(m.Checkin.day, func.count())
        .where(m.Checkin.day.between(start, end))
        .group_by(m.Checkin.day),
        "checkins",
    )
    fill(
        select(m.Task.day, func.count())
        .where(m.Task.active, m.Task.status == "COMPLETED", m.Task.day.between(start, end))
        .group_by(m.Task.day),
        "done",
    )
    dates = bucket(m.Run.created_at)
    fill(
        select(dates, func.count(m.Run.id), func.sum(case((m.Run.status == "FAILED", 1), else_=0)))
        .where(m.Run.created_at >= first)
        .group_by(dates),
        "runs",
        "failed",
    )
    status = {s: n for s, n in db.execute(select(m.Goal.status, func.count()).group_by(m.Goal.status))}
    run_status = {
        s: n
        for s, n in db.execute(
            select(m.Run.status, func.count()).where(m.Run.created_at >= first).group_by(m.Run.status)
        )
    }
    # No free-form goal directions or titles in aggregate results.
    category = case(
        (m.Goal.training.is_not(None), "健身训练"),
        (m.Goal.direction.in_(["编程开发", "学习成长", "内容创作"]), m.Goal.direction),
        else_="其他方向",
    )
    directions = {
        s: n
        for s, n in db.execute(
            select(category, func.count()).where(m.Goal.status == "active").group_by(category)
        )
    }
    calls, tokens = db.execute(
        select(
            func.count(m.Call.id), func.coalesce(func.sum(m.Call.input_tokens + m.Call.output_tokens), 0)
        ).where(m.Call.created_at >= first)
    ).one()

    def total(key):
        return sum(row[key] for row in series.values())

    return dict(
        start=str(start),
        end=str(end),
        series=list(series.values()),
        members=count(m.User),
        demos=count(m.User, m.User.demo),
        new=total("members"),
        checkins=total("checkins"),
        checked_users=db.scalar(
            select(func.count(distinct(m.Checkin.user_id))).where(m.Checkin.day.between(start, end))
        ),
        done=total("done"),
        planned=count(m.Task, m.Task.active, m.Task.day.between(start, end)),
        sets=count(m.TrainingSet, m.TrainingSet.created_at >= first),
        goals=status,
        directions=directions,
        runs=total("runs"),
        run_status=run_status,
        calls=calls,
        tokens=tokens,
        generated_at=iso(now()),
    )


def directory(db: Session, role: str, q: str, group: str, page: int, size: int):
    goals = (
        select(
            m.Goal.user_id,
            func.count().label("goals"),
            func.sum(case((m.Goal.status == "active", 1), else_=0)).label("active"),
        )
        .group_by(m.Goal.user_id)
        .subquery()
    )
    checks = (
        select(
            m.Checkin.user_id,
            func.max(m.Checkin.day).label("last_checkin"),
            func.count().label("checkins"),
        )
        .group_by(m.Checkin.user_id)
        .subquery()
    )
    query = (
        select(
            m.User.id,
            m.User.demo,
            m.User.created_at,
            m.User.last_login,
            func.coalesce(goals.c.goals, 0).label("goals"),
            func.coalesce(goals.c.active, 0).label("active"),
            checks.c.last_checkin,
            func.coalesce(checks.c.checkins, 0).label("checkins"),
        )
        .outerjoin(goals, goals.c.user_id == m.User.id)
        .outerjoin(checks, checks.c.user_id == m.User.id)
    )
    if role == "admin":
        query = query.add_columns(m.Profile.name, m.User.email).join(
            m.Profile, m.Profile.user_id == m.User.id
        )
    if q:
        number = int(q) if q.isascii() and q.isdigit() and len(q) < 10 else -1
        cond = m.User.id == number
        if role == "admin":
            cond = or_(
                cond,
                m.Profile.name.icontains(q, autoescape=True),
                m.User.email.icontains(q, autoescape=True),
            )
        query = query.where(cond)
    if group == "active":
        query = query.where(goals.c.active > 0)
    if group == "demo":
        query = query.where(m.User.demo)
    if group == "none":
        query = query.where(goals.c.user_id.is_(None))
    if group == "recent":
        query = query.where(checks.c.last_checkin >= today() - timedelta(6))
    result = pagination(db, query.order_by(m.User.id.desc()), page, size)
    for item in result["items"]:
        if role == "admin":
            local, domain = item["email"].rsplit("@", 1)
            item["email"] = local[:2] + "***@" + domain
        else:
            item.update(name=f"用户 #{item['id']}", email=None)
    return result


def member(db: Session, uid: int) -> dict:
    row = (
        db.execute(
            select(
                m.User.id,
                m.Profile.name,
                m.User.email,
                m.User.demo,
                m.User.created_at,
                m.User.last_login,
                m.Profile.timezone,
            )
            .join(m.Profile, m.Profile.user_id == m.User.id)
            .where(m.User.id == uid)
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "用户不存在")

    def stats(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(model.user_id == uid, *where))

    goals = list(
        db.execute(
            select(m.Goal.id, m.Goal.title, m.Goal.status, m.Goal.start, m.Goal.minutes, m.Plan.version)
            .outerjoin(m.Plan, m.Plan.goal_id == m.Goal.id)
            .where(m.Goal.user_id == uid)
            .order_by(m.Goal.id.desc())
            .limit(20)
        ).mappings()
    )
    return dict(
        **row,
        goals=[dict(g) for g in goals],
        sets=stats(m.TrainingSet),
        checkins=stats(m.Checkin),
        completed=stats(m.Task, m.Task.active, m.Task.status == "COMPLETED"),
        runs=stats(m.Run),
        goal_count=stats(m.Goal),
    )


def plans(db: Session, status: str, uid: int | None, page: int, size: int):
    summary = (
        select(
            m.Task.goal_id,
            func.count().label("planned"),
            func.sum(case((m.Task.status == "COMPLETED", 1), else_=0)).label("done"),
        )
        .where(m.Task.active, m.Task.day <= today())
        .group_by(m.Task.goal_id)
        .subquery()
    )
    query = (
        select(
            m.Goal.id,
            m.Goal.user_id,
            m.Goal.start,
            m.Goal.status,
            m.Plan.version,
            m.Goal.minutes,
            m.Goal.training.is_not(None).label("fitness"),
            func.coalesce(summary.c.planned, 0).label("planned"),
            func.coalesce(summary.c.done, 0).label("done"),
        )
        .outerjoin(m.Plan, m.Goal.id == m.Plan.goal_id)
        .outerjoin(summary, summary.c.goal_id == m.Goal.id)
    )
    if uid:
        query = query.where(m.Goal.user_id == uid)
    if status:
        query = query.where(m.Goal.status == status)
    return pagination(db, query.order_by(m.Goal.id.desc()), page, size)


def jobs(db: Session, status: str, kind: str, uid: int | None, page: int, size: int):
    calls = (
        select(
            m.Call.run_id,
            func.count().label("calls"),
            func.sum(m.Call.input_tokens + m.Call.output_tokens).label("tokens"),
        )
        .group_by(m.Call.run_id)
        .subquery()
    )
    query = select(
        m.Run.id,
        m.Run.user_id,
        m.Run.goal_id,
        m.Run.kind,
        m.Run.mode,
        m.Run.status,
        m.Run.created_at,
        m.Run.ended,
        func.coalesce(calls.c.calls, 0).label("calls"),
        func.coalesce(calls.c.tokens, 0).label("tokens"),
    ).outerjoin(calls, calls.c.run_id == m.Run.id)
    if uid:
        query = query.where(m.Run.user_id == uid)
    if status:
        query = query.where(m.Run.status == status)
    if kind:
        query = query.where(m.Run.kind == kind)
    return pagination(db, query.order_by(m.Run.id.desc()), page, size)


def diagnostic(db: Session, rid: int) -> dict:
    run = (
        db.execute(
            select(
                m.Run.id,
                m.Run.kind,
                m.Run.mode,
                m.Run.status,
                m.Run.created_at,
                m.Run.ended,
                m.Run.attempts,
            ).where(m.Run.id == rid)
        )
        .mappings()
        .first()
    )
    if not run:
        raise HTTPException(404, "运行不存在")
    nodes = db.execute(
        select(m.Event.node, m.Event.status, m.Event.duration_ms, m.Event.created_at)
        .where(m.Event.run_id == rid)
        .order_by(m.Event.id)
        .limit(150)
    ).mappings()
    calls = db.execute(
        select(
            m.Call.node,
            m.Call.model,
            m.Call.status,
            m.Call.input_tokens,
            m.Call.output_tokens,
            m.Call.duration_ms,
        )
        .where(m.Call.run_id == rid)
        .order_by(m.Call.id)
        .limit(50)
    ).mappings()
    return dict(**run, nodes=[dict(n) for n in nodes], calls=[dict(c) for c in calls])


def audits(db: Session, page: int, size: int):
    return pagination(
        db,
        select(
            m.StaffAudit.id,
            m.Staff.name,
            m.Staff.role,
            m.StaffAudit.action,
            m.StaffAudit.target_id,
            m.StaffAudit.created_at,
        )
        .join(m.Staff, m.Staff.id == m.StaffAudit.staff_id)
        .order_by(m.StaffAudit.id.desc()),
        page,
        size,
    )
