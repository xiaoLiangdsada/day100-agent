from typing import Annotated, Literal
from fastapi import APIRouter, Path, Query
from app import ai_repository as repo
from app.services import ai
from app.llm import policy
from app.api.protocol import WrappedRoute
from app.core.security import Db
from app.core.staff import Admin, StaffAccount, audit

router = APIRouter(prefix="/admin/ai", route_class=WrappedRoute)
Key = Annotated[int, Path(gt=0, le=2147483647)]
Mode = Literal["mock", "openai"]
Filter = Annotated[int | None, Query(gt=0, le=2147483647)]


@router.get("/config")
def configuration(db: Db, actor: Admin) -> dict:
    return repo.configuration(db)


@router.post("/models")
def create(body: policy.Model, db: Db, actor: Admin) -> dict:
    return ai.save_model(db, actor, body)


@router.put("/models/{ident}")
def edit(ident: Key, body: policy.Model, db: Db, actor: Admin) -> dict:
    return ai.save_model(db, actor, body, ident)


@router.post("/models/{ident}/test")
def check(ident: Key, body: ai.Check, db: Db, actor: Admin) -> dict:
    return ai.check(db, actor, ident, body)


@router.put("/routing")
def routing(body: policy.Policy, db: Db, actor: Admin) -> dict:
    return ai.apply(db, actor, body)


@router.get("/prompts/{node}")
def prompts(node: str, db: Db, actor: Admin) -> list[dict]:
    return ai.history(db, node)


@router.post("/prompts/{node}")
def draft(node: str, body: ai.Draft, db: Db, actor: Admin) -> dict:
    return ai.draft(db, actor, node, body)


@router.post("/prompts/{node}/{version}/test")
def trial(node: str, version: Key, body: ai.TestPrompt, db: Db, actor: Admin) -> dict:
    return ai.trial(db, actor, node, version, body)


@router.post("/prompts/{node}/{version}/publish")
def publish(node: str, version: Key, db: Db, actor: Admin) -> dict:
    return ai.publish(db, actor, node, version)


@router.get("/calls")
def calls(
    db: Db,
    actor: Admin,
    mode: Mode = "openai",
    page: int = Query(1, ge=1, le=10000),
    size: int = Query(15, ge=1, le=50),
    node: str = Query("", max_length=80),
    rid: Filter = None,
    uid: Filter = None,
) -> dict:
    return repo.calls(db, mode, page, size, node, rid, uid)


@router.get("/dashboard")
def dashboard(
    db: Db, actor: StaffAccount, mode: Mode = "openai", days: int = Query(7, ge=1, le=90)
) -> dict:
    return repo.dashboard(db, mode, days)


@router.get("/trace/{rid}")
def trace(rid: Key, db: Db, actor: Admin) -> dict:
    result = repo.trace(db, rid)
    audit(db, actor, "ai_trace", rid)
    db.commit()
    return result
