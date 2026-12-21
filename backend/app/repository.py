from datetime import date, datetime, UTC
from zoneinfo import ZoneInfo
from typing import Any
from fastapi import HTTPException
from sqlalchemy import select, inspect
from sqlalchemy.orm import Session
from app import models as m
from app.core.db import now


def public(row: m.Row) -> dict:
    private = {
        "password_hash",
        "digest",
        "user_id",
        "embedding",
        "runtime",
        "space",
        "context",
        "decision",
        "dedup",
        "nonce",
        "through",
    }

    def encode(value: Any) -> Any:
        if isinstance(value, datetime):
            return value.replace(tzinfo=value.tzinfo or UTC).isoformat()
        return value.isoformat() if isinstance(value, date) else value

    return {
        key: encode(getattr(row, key))
        for key in inspect(row).mapper.column_attrs.keys()
        if key not in private
    }


class Store:
    def __init__(self, db: Session, uid: int):
        self.db, self.uid = db, uid

    def query[T: m.Owned](self, model: type[T], *conditions):
        return select(model).where(model.user_id == self.uid, *conditions)

    def one[T: m.Owned](self, model: type[T], *conditions, lock: bool = False) -> T:
        stmt = self.query(model, *conditions)
        value = self.db.scalar(stmt.with_for_update() if lock else stmt)
        if not value:
            raise HTTPException(404, "记录不存在")
        return value

    def rows[T: m.Owned](
        self, model: type[T], *conditions, limit: int = 100, page: int = 1
    ) -> list[dict]:
        q = (
            self.query(model, *conditions)
            .order_by(model.id.desc())
            .limit(limit)
            .offset((page - 1) * limit)
        )
        return [public(v) for v in self.db.scalars(q)]

    def add[T: m.Owned](self, model: type[T], **values) -> T:
        obj = model(user_id=self.uid, **values)
        self.db.add(obj)
        self.db.flush()
        return obj

    @property
    def profile(self) -> m.Profile:
        return self.one(m.Profile)

    def local(self) -> datetime:
        return now().astimezone(ZoneInfo(self.profile.timezone))

    def today(self) -> date:
        return self.local().date()

    def goal(self, gid: int, lock: bool = False) -> m.Goal:
        return self.one(m.Goal, m.Goal.id == gid, lock=lock)

    def version(self, gid: int, number: int | None = None) -> m.Version:
        plan = self.one(m.Plan, m.Plan.goal_id == gid)
        doc = self.db.scalar(
            select(m.Version).where(
                m.Version.plan_id == plan.id, m.Version.number == (number or plan.version)
            )
        )
        if not doc:
            raise HTTPException(404, "版本不存在")
        return doc
