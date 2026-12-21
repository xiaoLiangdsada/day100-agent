from fastapi import APIRouter, Query
from pydantic import Field
from app import schemas as s
from app.api.protocol import WrappedRoute
from app.core.security import Account
from app.repository import public
from app.services import dialogues as d, jobs

router = APIRouter(route_class=WrappedRoute, prefix="/conversations")


class Title(s.Strict):
    title: str = Field(min_length=1, max_length=60)


class New(Title):
    goal_id: int | None = Field(None, gt=0)


class Message(s.Strict):
    message: str = Field(min_length=1, max_length=1200)
    nonce: str = Field("", max_length=64)


@router.get("")
def conversations(
    store: Account,
    gid: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1, le=10000),
    size: int = Query(50, ge=1, le=100),
) -> list[dict]:
    return d.conversations(store, gid, page, size)


@router.post("")
def new(body: New, store: Account) -> dict:
    row = d.create(store, body.goal_id, body.title)
    store.db.commit()
    return public(row)


@router.patch("/{cid}")
def rename(cid: int, body: Title, store: Account) -> dict:
    row = d.thread(store, cid, True)
    row.title = body.title
    store.db.commit()
    return public(row)


@router.delete("/{cid}")
def remove(cid: int, store: Account) -> dict:
    d.remove(store, cid)
    return {}


@router.get("/{cid}/messages")
def history(
    cid: int, store: Account, before: int | None = Query(None, gt=0), size: int = Query(30, ge=1, le=100)
) -> list[dict]:
    return d.history(store, cid, before, size)


@router.post("/{cid}/messages")
def ask(cid: int, body: Message, store: Account) -> dict:
    return jobs.submit(
        store, d.thread(store, cid).goal_id, "assistant", body.model_dump() | {"conversation_id": cid}
    )
