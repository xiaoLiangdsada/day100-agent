"""Browser console identity is independent from customer JWTs and refresh tokens."""

from datetime import timedelta
from secrets import token_urlsafe
from typing import Annotated

from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, HTTPException, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import models as m
from app.core.config import settings
from app.core.db import now
from app.core.log import trace
from app.core.security import Db, digest, hasher

COOKIE = settings.staff_cookie
PATH = "/api/v1/admin"
TTL = 8 * 3600


def actor(db: Db, day100_staff: str = Cookie(default="", alias=COOKIE)) -> m.Staff:
    session = (
        db.scalar(
            select(m.Staff)
            .join(m.StaffSession, m.StaffSession.staff_id == m.Staff.id)
            .where(
                m.StaffSession.digest == digest(day100_staff),
                m.StaffSession.expires > now(),
                m.Staff.enabled,
            )
        )
        if day100_staff
        else None
    )
    if not session:
        raise HTTPException(401, "请使用后台账号登录")
    return session


StaffAccount = Annotated[m.Staff, Depends(actor)]


def administrator(account: StaffAccount) -> m.Staff:
    if account.role != "admin":
        raise HTTPException(403, "仅管理员可查看此内容")
    return account


Admin = Annotated[m.Staff, Depends(administrator)]


def audit(db: Session, staff: m.Staff, action: str, target: int | None = None):
    db.add(
        m.StaffAudit(staff_id=staff.id, action=action, target_id=target, request_id=trace.get() or "")
    )


def info(staff: m.Staff) -> dict:
    return dict(id=staff.id, name=staff.name, role=staff.role, mode=settings.llm_provider)


def login(db: Session, email: str, password: str, response: Response, prior: str) -> dict:
    account = db.scalar(select(m.Staff).where(m.Staff.email == email.lower(), m.Staff.enabled))
    try:
        if not account or not hasher.verify(account.password_hash, password):
            raise HTTPException(401, "后台账号或密码不正确")
    except VerifyMismatchError:
        raise HTTPException(401, "后台账号或密码不正确") from None
    raw = token_urlsafe(48)
    db.execute(
        delete(m.StaffSession).where(
            (m.StaffSession.digest == digest(prior)) | (m.StaffSession.expires <= now())
        )
    )
    db.add(
        m.StaffSession(staff_id=account.id, digest=digest(raw), expires=now() + timedelta(seconds=TTL))
    )
    audit(db, account, "login")
    db.commit()
    response.set_cookie(
        COOKIE,
        raw,
        path=PATH,
        max_age=TTL,
        httponly=True,
        samesite="strict",
        secure=settings.secure_cookie,
    )
    return info(account)


def logout(db: Session, account: m.Staff, raw: str, response: Response) -> dict:
    db.execute(
        delete(m.StaffSession).where(
            m.StaffSession.staff_id == account.id, m.StaffSession.digest == digest(raw)
        )
    )
    audit(db, account, "logout")
    db.commit()
    response.delete_cookie(
        COOKIE, path=PATH, httponly=True, samesite="strict", secure=settings.secure_cookie
    )
    return {}
