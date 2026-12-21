import json
import asyncio
from time import monotonic
from redis import Redis, RedisError
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy import select, update
from app.core.config import settings as cfg
from app.core.db import SessionLocal, now
from app.core.log import log
from app.models import Run, Event, Call
from app.repository import public, Store

broker = (
    Redis.from_url(cfg.redis_url, socket_connect_timeout=1, socket_timeout=1) if cfg.redis_url else None
)
STOP = {"FAILED", "SUCCESS", "CANCELLED", "WAITING_CONFIRMATION"}


class Stopped(Exception):
    pass


def emit(rid: int, node: str, message: str, duration_ms: int = 0, detail: dict | None = None) -> None:
    with SessionLocal() as db:
        run = db.get(Run, rid)
        if run.status == "CANCELLED" and node != "Cancel":
            raise Stopped()
        if run.status == "RUNNING":
            db.execute(
                update(Run)
                .where(Run.id == rid, Run.status == "RUNNING")
                .values(node=node, touched=now())
            )
        event = Event(
            run_id=rid,
            node=node,
            status=run.status,
            message=message,
            duration_ms=duration_ms,
            detail=detail or {},
        )
        db.add(event)
        db.commit()
        log(
            "workflow",
            run.status,
            duration_ms,
            agent_run_id=rid,
            workflow_id=run.workflow_id,
            node_name=node,
            request_id=run.request_id,
            user_id=run.user_id,
        )
        if broker:
            try:
                broker.publish(f"events:{rid}", event.id)
            except RedisError:
                log("publish", "fallback")


def describe(store: Store, rid: int) -> dict:
    run = store.one(Run, Run.id == rid)
    calls = [
        public(c) for c in store.db.scalars(select(Call).where(Call.run_id == rid).order_by(Call.id))
    ]
    return public(run) | {
        "events": history(rid, 0),
        "calls": calls,
        "tokens": sum(c["input_tokens"] + c["output_tokens"] for c in calls),
    }


def history(rid: int, cursor: int) -> list[dict]:
    with SessionLocal() as db:
        return [
            public(e)
            for e in db.scalars(
                select(Event).where(Event.run_id == rid, Event.id > cursor).order_by(Event.id)
            )
        ]


def validated_answer(rid: int) -> str:
    with SessionLocal() as db:
        run = db.get(Run, rid)
        return (
            run.output.get("answer", "") if run.kind == "assistant" and run.status == "SUCCESS" else ""
        )


async def stream(rid: int, cursor: int):
    redis = (
        AsyncRedis.from_url(cfg.redis_url, socket_timeout=2, socket_connect_timeout=1)
        if cfg.redis_url
        else None
    )
    pub = redis.pubsub() if redis else None
    subscribed = False
    heartbeat = monotonic()
    try:
        if pub:
            try:
                await pub.subscribe(f"events:{rid}")
                subscribed = True
            except RedisError:
                log("subscribe", "fallback")
        while True:
            events = await asyncio.to_thread(history, rid, cursor)
            for event in events:
                if event["status"] == "SUCCESS" and event["node"] == "Supervisor":
                    # Emit only the validated reply, after commit. Offset-based chunks are
                    # idempotent across reconnections and never enter the event log.
                    answer = await asyncio.to_thread(validated_answer, rid)
                    for pos in range(0, len(answer), 32):
                        delta = json.dumps(
                            dict(offset=pos, text=answer[pos : pos + 32]), ensure_ascii=False
                        )
                        yield f"event: answer\ndata: {delta}\n\n"
                        await asyncio.sleep(0.015)
                cursor = event["id"]
                yield f"id: {cursor}\nevent: progress\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            if events and events[-1]["status"] in STOP:
                break
            if not events:

                def ended() -> bool:
                    with SessionLocal() as db:
                        return db.get(Run, rid).status in STOP

                if await asyncio.to_thread(ended):
                    # The client may have already consumed the terminal event before reconnecting.
                    if not await asyncio.to_thread(history, rid, cursor):
                        break
            if monotonic() - heartbeat >= 12:
                yield ": keep-alive\n\n"
                heartbeat = monotonic()
            if subscribed:
                try:
                    await pub.get_message(ignore_subscribe_messages=True, timeout=1)
                    continue
                except RedisError:
                    subscribed = False
                    log("subscribe", "fallback")
            await asyncio.sleep(0.5)
    finally:
        if pub:
            await pub.aclose()
        if redis:
            await redis.aclose()
