from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Response, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.models import User, Profile, Refresh
from app.repository import Store
from app.core.config import settings as cfg
from app.core.db import session, now
from app.core.log import identity

hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False)
Db = Annotated[Session, Depends(session)]


def verified_user_id(token: str) -> int | None:
    try:
        payload = jwt.decode(
            token,
            cfg.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
            issuer="day100",
        )
        return int(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
        return None


def current(
    request: Request, db: Db, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> Store:
    uid = verified_user_id(cred.credentials) if cred else None
    if not uid:
        raise HTTPException(401, "请重新登录")
    if not db.get(User, uid):
        raise HTTPException(401, "账号不存在")
    identity.set(uid)
    request.state.user_id = uid
    return Store(db, uid)


Account = Annotated[Store, Depends(current)]


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def tokens(db: Session, uid: int, response: Response) -> dict:
    raw = token_urlsafe(48)
    db.add(Refresh(user_id=uid, digest=digest(raw), expires=now() + timedelta(days=14)))
    signed = jwt.encode(
        {"sub": str(uid), "iss": "day100", "exp": now() + timedelta(minutes=20)},
        cfg.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    db.commit()
    response.set_cookie(
        "day_refresh",
        raw,
        httponly=True,
        samesite="strict",
        secure=cfg.secure_cookie,
        max_age=1209600,
        path="/api/v1/auth",
    )
    return {"token": signed}


def grant_playback(store: Store, rid: int, response: Response) -> None:
    # Native video requests cannot attach the App's in-memory Authorization header.
    token = jwt.encode(
        {
            "iss": "day100-media",
            "aud": "course",
            "sub": str(store.uid),
            "rid": rid,
            "exp": now() + timedelta(minutes=30),
        },
        cfg.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    response.set_cookie(
        "day_course",
        token,
        httponly=True,
        samesite="strict",
        secure=cfg.secure_cookie,
        max_age=1800,
        path=f"/api/v1/auth/media/{rid}",
    )


def playback_store(db: Session, rid: int, ticket: str, session_token: str) -> Store:
    denied = HTTPException(401, "播放授权已过期，请重新打开课程")
    try:
        claims = jwt.decode(
            ticket,
            cfg.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer="day100-media",
            audience="course",
            options={"require": ["sub", "exp", "rid", "aud", "iss"]},
        )
        uid = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError) as exc:
        raise denied from exc
    # Rotation preserves playback, logout and switching accounts invalidate the grant.
    if (
        claims["rid"] != rid
        or not session_token
        or not db.scalar(
            select(Refresh.id).where(
                Refresh.user_id == uid,
                Refresh.digest == digest(session_token),
                Refresh.revoked.is_(False),
                Refresh.expires > now(),
            )
        )
    ):
        raise denied
    identity.set(uid)
    return Store(db, uid)


def native_playback_grant(store: Store, rid: int, session_token: str, peer: str) -> str:
    """Fallback scoped to one movie, current login and network peer, never an App credential."""
    sid = store.db.scalar(
        select(Refresh.id).where(
            Refresh.user_id == store.uid,
            Refresh.digest == digest(session_token),
            Refresh.revoked.is_(False),
            Refresh.expires > now(),
        )
    )
    if not sid or not peer:
        raise HTTPException(401, "请重新登录")
    return jwt.encode(
        {
            "iss": "day100-native",
            "aud": "read-mp4",
            "sid": sid,
            "rid": rid,
            "peer": digest(peer),
            "exp": now() + timedelta(minutes=4),
        },
        cfg.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def native_playback_store(db: Session, rid: int, token: str, peer: str, session_token: str) -> Store:
    denied = HTTPException(401, "本次播放授权无效")
    try:
        claims = jwt.decode(
            token,
            cfg.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer="day100-native",
            audience="read-mp4",
            options={"require": ["iss", "aud", "sid", "rid", "peer", "exp"]},
        )
        sid = int(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError) as exc:
        raise denied from exc
    if not peer or claims["peer"] != digest(peer) or claims["rid"] != rid:
        raise denied
    stmt = select(Refresh.user_id).where(
        Refresh.id == sid, Refresh.revoked.is_(False), Refresh.expires > now()
    )
    if session_token:
        stmt = stmt.where(Refresh.digest == digest(session_token))
    uid = db.scalar(stmt)
    if not uid:
        raise denied
    identity.set(uid)
    return Store(db, uid)


def authenticate(
    db: Session, email: str, password: str, response: Response, name: str | None = None
) -> dict:
    existing = db.scalar(select(User).where(User.email == email.lower()))
    if name is not None:
        if existing:
            raise HTTPException(409, "邮箱已注册")
        user = User(email=email.lower(), password_hash=hasher.hash(password))
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, name=name))
    else:
        user = existing
        try:
            if not user or not hasher.verify(user.password_hash, password):
                raise HTTPException(401, "邮箱或密码错误")
        except VerifyMismatchError:
            raise HTTPException(401, "邮箱或密码错误")
    user.last_login = now()
    return tokens(db, user.id, response)


def rotate(db: Session, raw: str, response: Response, logout: bool = False) -> dict:
    uid = db.scalar(
        update(Refresh)
        .where(Refresh.digest == digest(raw), Refresh.revoked.is_(False), Refresh.expires > now())
        .values(revoked=True)
        .returning(Refresh.user_id)
    )
    if logout:
        response.delete_cookie("day_refresh", path="/api/v1/auth")
        db.commit()
        return {}
    if uid is None:
        raise HTTPException(401, "登录已过期")
    return tokens(db, uid, response)
