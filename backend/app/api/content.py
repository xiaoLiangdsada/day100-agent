"""Employee publishing endpoints. Customer access uses the published projection."""

from typing import Annotated
from fastapi import APIRouter, Path, Query, Response, Request
from starlette.concurrency import run_in_threadpool

from app import content_types as s, content_repository as repo
from app.api.protocol import WrappedRoute
from app.core.security import Db
from app.core.staff import StaffAccount, Admin
from app.services import content
from app.lessons import LESSONS, MOVES

router = APIRouter(route_class=WrappedRoute)
Page = Annotated[int, Query(ge=1, le=10000)]
Size = Annotated[int, Query(ge=1, le=50)]
ID = Annotated[int, Path(ge=1, le=2147483647)]


@router.get("/admin/content-options")
def options(db: Db, account: StaffAccount) -> dict:
    return dict(
        hosts=sorted(s.HOSTS),
        exercises=repo.choices(db),
        lessons={k: v["title"] for k, v in LESSONS.items()},
        clips={k: v["title"] for k, v in MOVES.items()},
    )


@router.get("/admin/content/exercise/{ident}/impact")
def impact(ident: ID, db: Db, account: StaffAccount) -> dict:
    return repo.impact(db, ident)


@router.post("/admin/content/exercise/{ident}/replace")
def replace(ident: ID, body: s.Replacement, db: Db, actor: Admin) -> dict:
    return content.replace(db, actor, ident, body)


@router.get("/admin/content/{kind}")
def browse(
    kind: s.Kind,
    db: Db,
    account: StaffAccount,
    q: str = Query("", max_length=100),
    state: s.State | None = None,
    group: str = Query("", max_length=80),
    page: Page = 1,
    size: Size = 10,
) -> dict:
    return repo.listing(db, kind, q.strip(), state or "", page, size, group)


@router.post("/admin/content/{kind}")
def create(kind: s.Kind, body: s.Edit, db: Db, actor: Admin) -> dict:
    return content.save(db, actor, kind, body)


@router.post("/admin/content/{kind}/batch")
def batch(kind: s.Kind, body: s.Batch, db: Db, actor: Admin) -> dict:
    return content.transition(db, actor, kind, body)


@router.get("/admin/content/{kind}/{ident}")
def detail(kind: s.Kind, ident: ID, db: Db, account: StaffAccount) -> dict:
    return repo.staff_view(repo.item(db, kind, ident))


@router.put("/admin/content/{kind}/{ident}")
def update(kind: s.Kind, ident: ID, body: s.Edit, db: Db, actor: Admin) -> dict:
    return content.save(db, actor, kind, body, ident)


@router.delete("/admin/content/{kind}/{ident}")
def remove(
    kind: s.Kind, ident: ID, db: Db, actor: Admin, revision: int = Query(ge=1, le=2147483647)
) -> dict:
    ref = s.Reference(id=ident, revision=revision)
    return content.transition(db, actor, kind, s.Batch(action="delete", items=[ref]))


@router.get("/admin/content/{kind}/{ident}/history")
def history(
    kind: s.Kind, ident: ID, db: Db, account: StaffAccount, page: Page = 1, size: Size = 10
) -> dict:
    return repo.history(db, repo.item(db, kind, ident), page, size)


@router.post("/admin/content/{kind}/{ident}/revert")
def revert(kind: s.Kind, ident: ID, body: s.Revert, db: Db, actor: Admin) -> dict:
    return content.revert(db, actor, kind, ident, body)


@router.post("/admin/media")
async def upload(request: Request, db: Db, actor: Admin) -> dict:
    return await run_in_threadpool(content.upload, db, actor, await request.body())


def picture(db: Db, token: str, internal: bool) -> Response:
    data = repo.picture(db, token, internal=internal)
    return Response(data, media_type="image/webp")


@router.get("/admin/media/{token}")
def preview(token: str, db: Db, account: StaffAccount) -> Response:
    return picture(db, token, True)


@router.get("/media/{token}")
def public_picture(token: str, db: Db) -> Response:
    return picture(db, token, False)
