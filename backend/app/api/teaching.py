"""Private course endpoints and separate staff-only moderation."""

from typing import Literal
from fastapi import Request, APIRouter, Query, HTTPException, Response, Cookie
from fastapi.responses import FileResponse
from app import models as m
from app.api.protocol import WrappedRoute
from app.core.security import (
    native_playback_store,
    native_playback_grant,
    Account,
    Db,
    grant_playback,
    playback_store,
)
from app.core.staff import StaffAccount, Admin, audit
from app.repository import Store
from app.teaching import service as svc, courses as courses_service

router = APIRouter(route_class=WrappedRoute)


@router.get("/teaching-assets/availability")
def availability(store: Account) -> dict:
    return courses_service.public_availability(store.db)


@router.get("/teaching")
def courses(
    store: Account,
    task_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1, le=10000),
    size: int = Query(20, ge=1, le=40),
) -> list[dict]:
    return courses_service.courses(store, task_id, page, size)


@router.post("/teaching")
def start(body: svc.Request, store: Account) -> dict:
    return svc.create(store, body)


@router.get("/teaching/{rid}")
def detail(rid: int, store: Account) -> dict:
    return svc.view(store, rid)


@router.post("/teaching/{rid}/retry")
def retry(rid: int, store: Account) -> dict:
    return svc.retry(store, rid)


@router.post("/teaching/{rid}/cancel")
def cancel(rid: int, store: Account) -> dict:
    return courses_service.cancel(rid, store)


@router.post("/teaching/{rid}/feedback")
def feedback(rid: int, body: courses_service.Feedback, store: Account) -> dict:
    return courses_service.feedback(rid, body, store)


@router.post("/teaching/{rid}/ask")
def ask(rid: int, body: courses_service.Ask, store: Account) -> dict:
    return courses_service.ask(rid, body, store)


def media_response(store: Store, rid: int, preview: bool = False) -> FileResponse:
    info = svc.view(store, rid)
    path = svc.folder(store.one(m.Run, m.Run.id == rid)) / "course.mp4"
    allowed = (
        info["playable"]
        if not preview
        else info["strategy"] == "motion"
        and info["state"] == "SUCCESS"
        and info["review"] in {"pending", "approved"}
    )
    if not allowed or not path.is_file():
        raise HTTPException(404, "视频暂不可用")
    return FileResponse(
        path,
        media_type="video/mp4",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/teaching/{rid}/video")
def video(rid: int, store: Account) -> FileResponse:
    return media_response(store, rid)


@router.post("/teaching/{rid}/playback")
def authorize_video(rid: int, store: Account, response: Response) -> dict:
    media_response(store, rid)
    grant_playback(store, rid, response)
    return {"ready": True}


@router.post("/auth/media/{rid}/native")
def native(
    rid: int,
    store: Account,
    request: Request,
    day_refresh: str = Cookie(""),
    day_course: str = Cookie(""),
) -> dict:
    if playback_store(store.db, rid, day_course, day_refresh).uid != store.uid:
        raise HTTPException(401, "会话已变更")
    media_response(store, rid)
    peer = request.client.host if request.client else ""
    return {"play": native_playback_grant(store, rid, day_refresh, peer)}


@router.get("/auth/media/{rid}")
@router.head("/auth/media/{rid}")
def stream_video(
    rid: int,
    db: Db,
    request: Request,
    day_course: str = Cookie(""),
    day_refresh: str = Cookie(""),
    play: str = Query("", max_length=1024),
) -> FileResponse:
    if play:
        peer = request.client.host if request.client else ""
        return media_response(native_playback_store(db, rid, play, peer, day_refresh), rid)
    return media_response(playback_store(db, rid, day_course, day_refresh), rid)


@router.get("/admin/teaching")
def report(
    db: Db, actor: StaffAccount, page: int = Query(1, ge=1, le=10000), size: int = Query(25, ge=1, le=50)
) -> list[dict]:
    return courses_service.report(db, actor, page, size)


@router.get("/admin/teaching/{rid}/preview")
def preview(rid: int, db: Db, actor: Admin) -> FileResponse:
    store = courses_service.owner(db, rid)
    response = media_response(store, rid, True)
    audit(db, actor, "teaching.preview", rid)
    db.commit()
    return response


@router.post("/admin/teaching/{rid}/{action}")
def moderate(
    rid: int, action: Literal["approve", "withdraw", "regenerate"], db: Db, actor: Admin
) -> dict:
    return courses_service.moderate(rid, action, db, actor)


@router.get("/admin/teaching-assets")
def assets(db: Db, actor: StaffAccount) -> list[dict]:
    return list(courses_service.inventory(db).values())


@router.put("/admin/teaching-assets/{slug}")
def review_asset(slug: str, body: courses_service.Asset, db: Db, actor: Admin) -> dict:
    return courses_service.review_asset(slug, body, db, actor)
