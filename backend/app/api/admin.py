"""Account reporting. All routes have a separate staff identity, never an App token."""

from typing import Annotated, Literal
from fastapi import APIRouter, Cookie, Response, Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app import admin_repository as repo
from app.api.protocol import WrappedRoute
from app.llm.policy import source
from app.core.security import Db
from app.core.staff import COOKIE, StaffAccount, Admin, login, logout, info, audit

router = APIRouter(prefix="/admin", route_class=WrappedRoute)
Page = Annotated[int, Query(ge=1, le=10000)]
Size = Annotated[int, Query(ge=1, le=50)]
Member = Annotated[int | None, Query(ge=1, le=2147483647)]


class Access(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


@router.post("/login")
def signin(
    body: Access, db: Db, response: Response, day100_staff: str = Cookie("", alias=COOKIE)
) -> dict:
    return login(db, body.email, body.password, response, day100_staff) | source(db)


@router.post("/logout")
def signout(
    db: Db, account: StaffAccount, response: Response, day100_staff: str = Cookie("", alias=COOKIE)
) -> dict:
    return logout(db, account, day100_staff, response)


@router.get("/me")
def me(account: StaffAccount, db: Db) -> dict:
    return info(account) | source(db)


@router.get("/overview")
def overview(db: Db, account: StaffAccount, days: int = Query(7, ge=1, le=90)) -> dict:
    return repo.rollup(db, days)


@router.get("/users")
def users(
    db: Db,
    account: StaffAccount,
    page: Page = 1,
    size: Size = 12,
    q: str = Query("", max_length=100),
    group: Literal["", "recent", "demo", "none", "active"] = "",
) -> dict:
    return repo.directory(db, account.role, q.strip(), group, page, size)


@router.get("/users/{uid}")
def member(uid: int, db: Db, account: Admin) -> dict:
    value = repo.member(db, uid)
    audit(db, account, "member", uid)
    db.commit()
    return value


@router.get("/goals")
def plans(
    db: Db,
    account: StaffAccount,
    page: Page = 1,
    size: Size = 12,
    uid: Member = None,
    status: Literal["", "draft", "rejected", "active", "completed", "archived"] = "",
) -> dict:
    return repo.plans(db, status, uid, page, size)


@router.get("/runs")
def runs(
    db: Db,
    account: StaffAccount,
    page: Page = 1,
    size: Size = 12,
    uid: Member = None,
    status: Literal[
        "", "SUCCESS", "RUNNING", "WAITING_CONFIRMATION", "FAILED", "CANCELLED", "PENDING"
    ] = "",
    kind: Literal[
        "", "plan", "review", "daily", "checkin", "memory", "assistant", "summary", "teaching"
    ] = "",
) -> dict:
    return repo.jobs(db, status, kind, uid, page, size)


@router.get("/runs/{rid}")
def diagnostic(rid: int, db: Db, account: StaffAccount) -> dict:
    data = repo.diagnostic(db, rid)
    audit(db, account, "diagnostic", rid)
    db.commit()
    return data


@router.get("/audit")
def audits(db: Db, account: Admin, page: Page = 1, size: Size = 12) -> dict:
    return repo.audits(db, page, size)
