from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import re
from app.agents import memory
from uuid import uuid4
from time import sleep, monotonic

from fastapi import HTTPException
from sqlalchemy import update, select
from sqlalchemy.exc import IntegrityError, OperationalError
from app import models as m
from app.core.db import SessionLocal, now
from app.core.config import settings as cfg
from app.core.log import trace, log
from app.repository import Store, public
from app.schemas import Decision, GoalIn, Diary
from app.services.events import emit, Stopped
from app.services.plans import checkin
from app.agents.workflows import execute
from app.llm.gateway import ModelError, Transient, deadline
from app.llm import policy

pool = ThreadPoolExecutor(max_workers=4)


def dispatch(rid: int) -> None:
    if cfg.dispatch == "celery":
        from app.workers import work

        try:
            work.delay(rid)
        except Exception as exc:
            log("enqueue", "retry_on_beat", error_code=type(exc).__name__, agent_run_id=rid)
    elif cfg.dispatch == "thread":
        pool.submit(run_job, rid)
    else:
        run_job(rid)


def submit(
    store: Store,
    gid: int | None,
    kind: str,
    params: dict | None = None,
    key: str = "",
    day: date | None = None,
) -> dict:
    from app.services import dialogues

    goal = store.goal(gid, lock=kind == "daily") if gid is not None else None
    if goal is None and kind not in ("assistant", "teaching"):
        raise HTTPException(404, "目标不存在")
    demo = store.db.get(m.User, store.uid).demo
    if kind not in ("plan", "memory", "assistant", "teaching") and goal.status != "active":
        raise HTTPException(409, "请先确认计划")
    if kind == "plan" and not key:
        queued = store.db.scalar(
            store.query(
                m.Run,
                m.Run.goal_id == gid,
                m.Run.kind == "plan",
                m.Run.status.in_(["PENDING", "RUNNING", "WAITING_CONFIRMATION"]),
            )
        )
        if queued:
            return public(queued)
    if kind == "plan" and goal.status != "draft":
        raise HTTPException(409, "已有生效计划")
    day = day or store.today()
    params = params or {}
    thread = None
    if kind == "assistant":
        thread = dialogues.choose(store, gid, params.get("conversation_id"))
        params = params | {
            "conversation_id": thread.id,
            "thread_id": thread.thread_id,
            "has_goal": bool(goal and goal.status == "active"),
        }
    if not key:
        token = params.get("nonce") or (
            uuid4().hex if kind == "assistant" else sha256(str(params).encode()).hexdigest()[:24]
        )
        key = f"{kind}:{gid}:{day}:{token}"
        if thread:
            key += f":thread:{thread.id}"
    old = store.db.scalar(store.query(m.Run, m.Run.dedup == key))
    if old:
        return public(old)
    if thread:
        dialogues.ensure_idle(store, thread.id)
        if thread.title == "新对话":
            thread.title = params["message"][:32]
    # An interactive refresh can collide with the scheduled daily window.
    # The goal lock serializes this check and insert on PostgreSQL.
    if kind == "daily":
        pending = store.db.scalar(
            store.query(
                m.Run,
                m.Run.goal_id == gid,
                m.Run.kind == "daily",
                m.Run.context["asof"].as_string() == str(day),
                m.Run.status.in_(["PENDING", "RUNNING"]),
            ).order_by(m.Run.id)
        )
        if pending:
            return public(pending)
    runtime = policy.release(store.db, demo)
    if (
        kind == "plan"
        and goal.outcome.strip()
        and goal.level.strip()
        and runtime["policy"]["mode"] != "mock"
    ):
        # Persist the chosen path across worker restarts and approvals.
        params = params | {"quick_plan": True}
    try:
        run = store.add(
            m.Run,
            goal_id=gid,
            conversation_id=thread.id if thread else None,
            kind=kind,
            dedup=key,
            request_id=trace.get() or uuid4().hex,
            context=params | {"asof": str(day)},
            mode=runtime["policy"]["mode"],
            runtime=runtime,
        )
        if kind == "teaching":
            store.add(
                m.Teaching,
                run_id=run.id,
                task_id=params.get("task_id"),
                review="pending" if params["strategy"] == "motion" else "private",
            )
        store.db.commit()
    except IntegrityError:
        store.db.rollback()
        return public(store.one(m.Run, m.Run.dedup == key))
    emit(run.id, "Queue", "已加入队列")
    dispatch(run.id)
    store.db.refresh(run)
    return public(run)


def create_goal(store: Store, body: GoalIn) -> dict:
    if not store.today() - timedelta(99) <= body.start <= store.today() + timedelta(365):
        raise HTTPException(422, "开始日期必须在过去 99 天或未来一年内")
    digest = sha256(body.model_dump_json(exclude_none=True).encode()).hexdigest()
    key = "goal:" + digest
    old = store.db.scalar(store.query(m.Run, m.Run.dedup == key))
    if old and old.output.get("rejected"):
        old.dedup = key + ":rejected:" + str(old.id)
        store.db.flush()
    elif old:
        return public(old)
    goal = store.add(m.Goal, **body.model_dump())
    return submit(store, goal.id, "plan", key=key, day=body.start)


def apply_preferences(store: Store, fields: dict) -> None:
    profile = store.profile
    changed = any(getattr(profile, k) != fields[k] for k in ("minutes", "weekend"))
    for k, v in fields.items():
        setattr(profile, k, v)
    store.db.commit()
    if changed:
        goals = list(store.db.scalars(store.query(m.Goal, m.Goal.status == "active")))
        for goal in goals:
            submit(
                store,
                goal.id,
                "review",
                {"message": "个人时间偏好发生变化", "availability_only": True},
                key=f"preferences:{goal.id}:{trace.get() or uuid4().hex}",
            )


def record_day(store: Store, gid: int, body: Diary) -> dict:
    key = f"checkin:{gid}:{body.day}"
    old = store.db.scalar(store.query(m.Run, m.Run.dedup == key))
    if old:
        return public(old)
    entry = checkin(store, gid, body)
    return submit(store, gid, "checkin", {"entry": entry.id}, key, body.day)


def transition(store: Store, rid: int, action: str, body: Decision) -> dict:
    run = store.one(m.Run, m.Run.id == rid, lock=True)
    if run.conversation_id:
        from app.services import dialogues

        dialogues.thread(store, run.conversation_id)
    expected = run.status
    if action == "cancel":
        if expected not in ("RUNNING", "PENDING", "WAITING_CONFIRMATION") or run.node == "Persist":
            raise HTTPException(409, "该状态不能取消")
        run.status = "CANCELLED"
        run.ended = now()
        adjustment = store.db.scalar(store.query(m.Adjustment, m.Adjustment.run_id == rid))
        if adjustment:
            adjustment.status = "cancelled"
        store.db.commit()
        emit(rid, "Cancel", "运行已取消")
        return public(run)
    if action == "resume":
        if expected != "WAITING_CONFIRMATION":
            raise HTTPException(409, "当前无需确认")
        if body.gate and run.output.get("gate") != body.gate:
            raise HTTPException(409, "审批页面已过期，请刷新")
        if run.output["type"] == "clarify" and not body.answer:
            raise HTTPException(422, "请补充目标信息")
        if run.output["type"] == "approve" and body.answer:
            raise HTTPException(409, "请单独确认当前方案")
        if run.output.get("base", 0) != body.version:
            raise HTTPException(409, "版本不符")
        if body.accept and run.output.get("verdict", {}).get("blocked"):
            raise HTTPException(422, "未通过强制校验，不能生效")
        if body.accept and run.kind == "review" and store.version(run.goal_id).number != body.version:
            raise HTTPException(409, "计划已经更新，请重新发起复盘")
        run.decision = body.model_dump() | {"gate": run.output.get("gate", "")}
    elif expected != "FAILED" or run.attempts >= 6:
        raise HTTPException(409, "当前不可重试")
    if action == "retry" and "内容已更新" in run.error:
        run.context = run.context | dict(regenerate=run.attempts)
        run.decision = {}
        run.output = {}
        if run.kind == "review":
            adjustment = store.db.scalar(store.query(m.Adjustment, m.Adjustment.run_id == rid))
            if adjustment:
                adjustment.status = "regenerating"
    run.status = "PENDING"
    run.ended = None
    run.error = ""
    store.db.commit()
    emit(
        rid,
        "Resume",
        "准备恢复工作流",
        detail={
            "phase": "decision",
            "outcome": (
                "retry"
                if action == "retry"
                else "clarify"
                if body.answer
                else "accepted"
                if body.accept
                else "rejected"
            ),
        },
    )
    dispatch(rid)
    store.db.refresh(run)
    return public(run)


def followups(rid: int) -> None:
    with SessionLocal() as db:
        run = db.get(m.Run, rid)
        store = Store(db, run.user_id)
        if run.kind == "assistant":
            message = run.context.get("message", "").strip()
            explicit = re.match(
                r"^(?:请帮我记住|请记住|记住我|以后请|记一下)[，,：: ]*(.{2,500})$", message
            )
            if explicit and not re.search(
                r"密码|密钥|口令|令牌|sk-|Bearer |API.?key|不要记住|别记住", message, re.I
            ):
                memory.save(store, message, "用户明确表达", rid=rid, category="explicit")
                db.commit()
        if run.kind == "assistant" and run.output.get("propose"):
            proposal = submit(
                store,
                run.goal_id,
                "review",
                {"message": run.context["message"], "minutes": run.output.get("minutes")},
                key=f"chat:{rid}",
            )
            run.output = run.output | {"proposal_id": proposal["id"]}
            db.commit()
        if run.kind == "review":
            r = db.scalar(store.query(m.Review, m.Review.run_id == rid))
            data = (r.report | {"actual": r.stats["actual"], "period_end": str(r.end)}) if r else {}
        elif run.kind == "checkin":
            entry = store.one(m.Checkin, m.Checkin.id == run.context["entry"])
            data = public(entry)
            goal = store.goal(run.goal_id)
            if (
                entry.day == store.today()
                and entry.available != goal.minutes
                and (entry.day - goal.start).days < 99
            ):
                proposal = submit(
                    store,
                    run.goal_id,
                    "review",
                    {"message": "按次日可投入时间重新分配任务", "availability_only": True},
                    key=f"availability:{rid}",
                )
                run.output = run.output | {"proposal_id": proposal["id"]}
                db.commit()
        elif run.kind == "plan" and run.output.get("version"):
            data = store.goal(run.goal_id).analysis | {
                "preference": store.profile.preference,
                "minutes": store.profile.minutes,
            }
        else:
            return
        if data:
            submit(
                store,
                run.goal_id,
                "memory",
                {"source": f"{run.kind} #{rid}", "data": data},
                key=f"memory:{rid}",
            )


def run_job(rid: int) -> None:
    for retry in range(3):
        with SessionLocal() as db:
            claim = db.execute(
                update(m.Run)
                .where(m.Run.id == rid, m.Run.status == "PENDING")
                .values(status="RUNNING", attempts=m.Run.attempts + 1, touched=now())
            )
            db.commit()
            if claim.rowcount != 1:
                return
            run = db.get(m.Run, rid)
            db.expunge(run)
        error = ""
        started = monotonic()
        token = deadline.set(
            started + run.runtime.get("policy", {}).get("timeout", 720) - run.active_ms / 1000
        )
        try:
            emit(rid, "Supervisor", "开始执行")
            status, output = execute(run)
        except Stopped:
            return
        except Exception as exc:
            log(
                "worker",
                "error",
                error_code=type(exc).__name__,
                agent_run_id=rid,
                workflow_id=run.workflow_id,
                user_id=run.user_id,
                request_id=run.request_id,
            )
            transient = isinstance(exc, (OperationalError, Transient, TimeoutError))
            status = "PENDING" if transient and retry < 2 else "FAILED"
            error = (
                str(exc.detail)
                if isinstance(exc, HTTPException)
                else str(exc)
                if isinstance(exc, (ModelError, Transient))
                else "工作流执行失败（" + type(exc).__name__ + "）"
            )
            output = {}
        finally:
            deadline.reset(token)
        with SessionLocal() as db:
            current = db.scalar(select(m.Run).where(m.Run.id == rid).with_for_update())
            if current.status != "RUNNING":
                return
            if status == "SUCCESS" or status == "WAITING_CONFIRMATION":
                current.output = output
            current.active_ms += round((monotonic() - started) * 1000)
            current.error = error
            current.status = status
            if status in ("WAITING_CONFIRMATION", "SUCCESS"):
                current.decision = {}
            if status in ("SUCCESS", "FAILED"):
                current.ended = now()
            db.commit()
        if status == "PENDING":
            emit(rid, "Retry", "暂时不可用，正在重试")
            sleep(0.25 * 2**retry)
            continue
        if status in ("SUCCESS", "WAITING_CONFIRMATION"):
            try:
                followups(rid)
            except Exception as exc:
                log("followup", "failed", agent_run_id=rid, error_code=type(exc).__name__)
        emit(
            rid,
            "Supervisor",
            error or ("等待用户确认" if status == "WAITING_CONFIRMATION" else "执行完成"),
            detail={
                "phase": "finish",
                "result": {
                    k: output[k]
                    for k in ("version", "generated", "rejected", "saved", "type")
                    if k in output
                },
                "error": error,
                "waiting": status == "WAITING_CONFIRMATION",
            },
        )
        return
