from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, Response, Cookie
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.llm.policy import source
from app.core.security import Account, Db, authenticate, rotate
from app.models import User
from app.services.jobs import apply_preferences
from app.repository import public

from app.api.protocol import WrappedRoute

router = APIRouter(route_class=WrappedRoute)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Register(Login):
    model_config = {"extra": "forbid"}
    name: str = Field(min_length=1, max_length=40, pattern=r".*\S.*")


class Preferences(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    direction: str = Field(max_length=80)
    level: str = Field(max_length=200)
    minutes: int = Field(ge=5, le=720)
    weekend: int = Field(ge=0, le=720)
    timezone: str = Field(max_length=60)
    reminder: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    preference: str = Field(max_length=500)
    theme: Literal["light", "dark"]

    @field_validator("timezone")
    @classmethod
    def tz(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("时区不存在")
        return value


@router.post("/auth/register")
def register(body: Register, response: Response, db: Db) -> dict:
    return authenticate(db, body.email, body.password, response, body.name)


@router.post("/auth/login")
def login(body: Login, response: Response, db: Db) -> dict:
    return authenticate(db, body.email, body.password, response)


@router.post("/auth/refresh")
def refresh(response: Response, db: Db, day_refresh: str = Cookie("")) -> dict:
    return rotate(db, day_refresh, response)


@router.post("/auth/logout")
def logout(response: Response, db: Db, day_refresh: str = Cookie("")) -> dict:
    return rotate(db, day_refresh, response, True)


@router.get("/me")
def me(store: Account) -> dict:
    user = store.db.get(User, store.uid)
    return public(store.profile) | {
        "email": user.email,
        "demo": user.demo,
        **source(store.db, user.demo),
        "today": store.today().isoformat(),
    }


@router.put("/me")
def preferences(body: Preferences, store: Account) -> dict:
    apply_preferences(store, body.model_dump())
    return me(store)
