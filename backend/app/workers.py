from datetime import timedelta
from celery import Celery
from celery.signals import worker_process_init
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.core.config import settings as cfg
from app.core.db import engine, SessionLocal, now
from app.core.log import log
from app import models as m
from app.repository import Store
from app.services import jobs, progress
from app.services.events import emit

celery = Celery("day100", broker=cfg.redis_url or "memory://")
celery.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=840,
    task_time_limit=900,
    timezone="UTC",
    broker_transport_options={"visibility_timeout": 1200},
    beat_schedule={"every-minute": {"task": "day100.tick", "schedule": 60.0}},
)


@worker_process_init.connect
def reset_pool(**_) -> None:
    engine.dispose(close=False)


@celery.task(name="day100.run")
def work(rid: int) -> None:
    jobs.run_job(rid)


def notify(store: Store, key: str, message: str) -> None:
    if not store.db.scalar(store.query(m.Notice, m.Notice.dedup == key)):
        try:
            store.add(m.Notice, dedup=key, message=message)
            store.db.commit()
        except IntegrityError:
            store.db.rollback()
            log("notice", "duplicate")


def schedule(gid: int) -> None:
    with SessionLocal() as db:
        goal = db.get(m.Goal, gid)
        if cfg.llm_provider != "mock" and db.get(m.User, goal.user_id).demo:
            return
        store = Store(db, goal.user_id)
        local = store.local()
        day = local.date()
        index = progress.local_day(goal, day)
        if index < 1:
            return
        if index > 100:
            jobs.submit(store, gid, "summary", key=f"final:{gid}")
            return
        jobs.submit(store, gid, "daily", key=f"daily:{gid}:{day}")
        if local.strftime("%H:%M") < store.profile.reminder:
            return
        key = f"{gid}:{day}"
        if not db.scalar(store.query(m.Checkin, m.Checkin.goal_id == gid, m.Checkin.day == day)):
            notify(store, "diary:" + key, "今天还没有打卡，记录一下「" + goal.title + "」的进展。")
        if index % 7 == 0:
            review = jobs.submit(store, gid, "review", key="weekly:" + key)
            notify(store, "weekly:" + key, "本周复盘已发起，可在运行记录中查看 #" + str(review["id"]))
        if index >= cfg.inactive_days and not db.scalar(
            store.query(
                m.Task,
                m.Task.goal_id == gid,
                m.Task.day.between(day - timedelta(cfg.inactive_days - 1), day),
                m.Task.status == "COMPLETED",
            )
        ):
            notify(store, "inactive:" + key, "最近没有完成记录，可在复盘中心重新安排时间。")


def recover() -> None:
    with SessionLocal() as db:
        cutoff = now() - timedelta(minutes=16)
        stale = list(
            db.scalars(
                select(m.Run)
                .where(m.Run.status == "RUNNING", m.Run.touched < cutoff)
                .with_for_update(skip_locked=True)
            )
        )
        for run in stale:
            run.status = "FAILED" if run.attempts >= 6 else "PENDING"
            run.error = "Worker 中断，已达到重试上限" if run.status == "FAILED" else ""
            run.touched = now()
        pending = list(
            db.scalars(
                select(m.Run.id).where(
                    m.Run.status == "PENDING", m.Run.touched < now() - timedelta(minutes=1)
                )
            )
        )
        db.commit()
        for run in stale:
            emit(run.id, "Recovery", run.error or "恢复超时工作流")
            if run.status == "PENDING":
                pending.append(run.id)
        for rid in pending:
            jobs.dispatch(rid)


@celery.task(name="day100.tick")
def tick() -> None:
    recover()
    from app.teaching.service import cleanup

    try:
        cleanup()
    except Exception as exc:
        log("course_cleanup", "retry_on_beat", error_code=type(exc).__name__)
    from app.agents.memory import index_batch

    try:
        with SessionLocal() as db:
            index_batch(db)
    except Exception as exc:
        log("cms_index", "retry_on_beat", error_code=type(exc).__name__)
    with SessionLocal() as db:
        gids = list(db.scalars(select(m.Goal.id).where(m.Goal.status == "active")))
    for gid in gids:
        try:
            schedule(gid)
        except Exception as exc:
            log("schedule", "error", error_code=type(exc).__name__)
