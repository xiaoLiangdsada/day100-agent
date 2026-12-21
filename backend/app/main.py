import time
from uuid import uuid4
from collections import Counter
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis import Redis, RedisError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.core.db import engine, SessionLocal
from app.llm.policy import config as routing
from app.core.config import settings as cfg
from app.core.log import trace, log
from app.core.security import verified_user_id
from app.api import auth, business, admin, content, ai, dialogues, teaching
from app.api.protocol import reply
from starlette.concurrency import run_in_threadpool

app = FastAPI(title="Day100", version="0.1")
admin_origins = cfg.admin_origins.split(",")
app_origins = [
    o for o in (cfg.allowed_origins + "," + cfg.app_origins).split(",") if o and o not in admin_origins
]
origins = app_origins + admin_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "PUT", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
)
cache = (
    Redis.from_url(cfg.redis_url, socket_timeout=1, socket_connect_timeout=1) if cfg.redis_url else None
)
counts = Counter()


@app.exception_handler(HTTPException)
async def api_error(_: Request, exc: HTTPException) -> JSONResponse:
    return reply(exc.status_code, str(exc.detail))


@app.exception_handler(IntegrityError)
async def duplicate(_: Request, exc: IntegrityError) -> JSONResponse:
    return reply(409, "记录已存在或数据版本冲突")


@app.exception_handler(RequestValidationError)
async def bad_input(_: Request, exc: RequestValidationError) -> JSONResponse:
    return reply(422, "请检查输入字段 " + ", ".join(str(e["loc"][-1]) for e in exc.errors()))


def hits(key: str) -> int:
    if cache:
        try:
            return cache.pipeline().incr(key).expire(key, 65).execute()[0]
        except RedisError:
            log("limit", "fallback")
    if len(counts) > 10000:
        counts.clear()
    counts[key] += 1
    return counts[key]


@app.middleware("http")
async def boundary(request: Request, call_next):
    trace.set(uuid4().hex)
    start = time.monotonic()
    auth_path = request.url.path.endswith(("/login", "/register"))
    # Nginx is a shared peer. Only cryptographically verified subjects get separate counters.
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    uid = verified_user_id(token) if not auth_path and scheme.lower() == "bearer" else None
    peer = request.client.host if request.client else "-"
    bucket = f"user:{uid}" if uid else f"peer:{peer}"
    key = f"rate:{bucket}:{auth_path}:{int(time.time() / 60)}"
    try:
        if await run_in_threadpool(hits, key) > (15 if auth_path else cfg.requests_per_minute):
            return reply(429, "请求太频繁，请稍后重试")
        admin_path = request.url.path.startswith("/api/v1/admin/")
        client = request.headers.get("x-day100-client")
        if (
            client
            and request.url.path.startswith("/api/")
            and client != ("admin" if admin_path else "app")
        ):
            return reply(404, "路径不存在")
        if (
            admin_path
            and request.headers.get("origin")
            and request.headers["origin"] not in admin_origins
        ):
            return reply(403, "该来源不可访问管理端")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("origin") and request.headers["origin"] not in (
                admin_origins if admin_path else app_origins
            ):
                return reply(403, "请求来源不在白名单")
            limit = 2097152 if request.url.path == "/api/v1/admin/media" else 131072
            if int(request.headers.get("content-length", "0")) > limit:
                return reply(413, "请求过大")
            data = bytearray()
            async for chunk in request.stream():
                data.extend(chunk)
                if len(data) > limit:
                    return reply(413, "请求过大")
            request._body = bytes(data)
        response = await call_next(request)
    except Exception as exc:
        log("request", "FAILED", error_code=type(exc).__name__)
        return reply(500, "服务暂时不可用")
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Request-ID"] = trace.get()
    response.headers["X-Content-Type-Options"] = "nosniff"
    log(
        "request",
        str(response.status_code),
        int(1000 * (time.monotonic() - start)),
        user_id=getattr(request.state, "user_id", 0),
    )
    return response


@app.get("/health")
def health() -> JSONResponse:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    with SessionLocal() as db:
        return reply(200, "success", {"mode": routing(db)["mode"]})


app.include_router(admin.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")
app.include_router(content.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(business.router, prefix="/api/v1")
app.include_router(teaching.router, prefix="/api/v1")
app.include_router(dialogues.router, prefix="/api/v1")
