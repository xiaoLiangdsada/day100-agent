from datetime import timedelta

import pytest
from sqlalchemy import select

from app import models as m
from app.core.db import SessionLocal, now
from app.core.security import hasher
from test_flow import api


@pytest.fixture
def accounts(user):
    with SessionLocal() as db:
        for role in ("operator", "admin"):
            db.add(
                m.Staff(
                    name=role,
                    role=role,
                    email=f"{role}@example.org",
                    password_hash=hasher.hash("only-for-this-test"),
                )
            )
        db.commit()
    day = api(user, "/me")["today"]
    goal = dict(
        title="不公开的用户目标",
        direction="健身训练",
        description="个人描述",
        outcome="坚持运动",
        level="入门",
        minutes=24,
        start=day,
    )
    rid = api(user, "/goals", goal)["id"]
    api(user, f"/runs/{rid}/resume", {})
    api(user, "/goals/1/jobs/assistant", {"message": "私人问题123"})
    api(user, "/memories", {"content": "私人记忆123"})
    return user


def staff(c, role):
    return api(c, "/admin/login", {"email": role + "@example.org", "password": "only-for-this-test"})


def test_console_permissions(accounts):
    c = accounts
    for route in ["me", "overview", "users", "users/1", "goals", "audit", "runs", "runs/1"]:
        api(c, "/admin/" + route, status=401)
    api(
        c,
        "/auth/register",
        dict(email="self@example.org", password="password", name="x", role="admin"),
        status=422,
    )
    api(c, "/admin/login", dict(email="sky@example.com", password="test-pass-123"), status=401)
    api(c, "/auth/login", dict(email="admin@example.org", password="only-for-this-test"), status=401)
    c.headers.pop("Authorization")
    c.cookies.clear()
    assert staff(c, "operator")["role"] == "operator"
    api(c, "/me", status=401)
    api(c, "/goals", status=401)
    api(c, "/admin/users/1", status=403)
    api(c, "/admin/audit", status=403)
    assert api(c, "/admin/users?q=sky")["total"] == 0
    for route in ["overview", "users", "goals", "runs", "runs/1"]:
        data = str(api(c, "/admin/" + route))
        assert all(
            x not in data
            for x in (
                "sky@",
                "小林",
                "私人问题",
                "个人描述",
                "私人记忆",
                "不公开的用户目标",
                "password_hash",
                "dedup",
                "digest",
            )
        )
    assert api(c, "/admin/users?group=active")["total"] == 1
    api(c, "/admin/users?size=51", status=422)
    api(c, "/admin/users?page=0", status=422)
    api(c, "/admin/users/1", {}, method="PATCH", status=405)
    api(c, "/admin/logout", {})
    api(c, "/admin/me", status=401)


def test_console_reporting_and_audit(accounts):
    c = accounts
    staff(c, "admin")
    report = api(c, "/admin/overview?days=7")
    assert report["members"] == 1 and report["new"] == 1 and len(report["series"]) == 7
    assert report["directions"]["健身训练"] == 1 and report["goals"]["active"] == 1
    assert report["runs"] == sum(r["runs"] for r in report["series"])
    assert report["tokens"] == 0
    users = api(c, "/admin/users?q=sky")
    assert users["total"] == 1 and "***" in users["items"][0]["email"]
    assert api(c, "/admin/users?q=%25")["total"] == 0
    data = api(c, "/admin/users/1")
    assert data["email"] == "sky@example.com" and data["goals"][0]["version"] == 1
    assert "私人记忆" not in str(data)
    assert api(c, "/admin/goals?status=active&uid=1")["total"] == 1
    assert api(c, "/admin/goals?status=completed")["total"] == 0
    run = api(c, "/admin/runs?kind=assistant")["items"][0]
    diag = api(c, f"/admin/runs/{run['id']}")
    assert diag["nodes"] and diag["calls"] and "私人问题" not in str(diag)
    api(c, "/admin/users/888", status=404)
    assert [a["action"] for a in api(c, "/admin/audit")["items"]] == ["diagnostic", "member", "login"]
    assert c.get("/api/v1/admin/users", headers={"Origin": "http://127.0.0.1:8102"}).status_code == 403
    assert c.get("/api/v1/admin/me").headers["cache-control"] == "no-store"
    with SessionLocal() as db:
        db.scalar(select(m.StaffSession)).expires = now() - timedelta(seconds=1)
        db.commit()
    api(c, "/admin/me", status=401)
    staff(c, "admin")
    with SessionLocal() as db:
        db.scalar(select(m.Staff).where(m.Staff.role == "admin")).enabled = False
        db.commit()
    api(c, "/admin/users", status=401)
