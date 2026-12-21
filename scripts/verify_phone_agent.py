"""Opt-in QA fixture for the isolated phone stack only. All test inputs are synthetic."""

import argparse
from datetime import datetime, timedelta
import ipaddress
import json
import secrets
import subprocess
from zoneinfo import ZoneInfo

import verify_local_agent as v

# Provision inside the local demo container. Public registration remains closed.
PROVISION = """
import json,sys
from app import models as m
from app.core.security import hasher
from app.core.db import SessionLocal
from sqlalchemy import select
email,password=json.load(sys.stdin)
with SessionLocal() as db:
    assert db.scalar(select(m.User).where(m.User.demo))
    user=m.User(email=email,password_hash=hasher.hash(password))
    db.add(user)
    db.flush()
    db.add(m.Profile(user_id=user.id,name="手机健身体验"))
    db.commit()
"""


def connect():
    directory = v.root / "phone"
    origin = (directory / "download" / "origin.txt").read_text("utf-8").strip()
    ip = ipaddress.IPv4Address(origin.split("//")[1].split(":")[0])
    assert ip.is_private and not ip.is_loopback and origin == f"http://{ip}:8101"
    v.root = directory
    v.out = directory / "ai"
    v.out.mkdir(exist_ok=True)
    v.admin.base_url = "http://127.0.0.1:8103/api/v1/admin/"
    v.app.base_url = origin + "/api/v1/"
    # Do not probe any cloud model or alter the primary database.
    v.models.pop("local-deepseek")


def prepare():
    cfg = v.console()
    if cfg["policy"]["mode"] == "mock":
        v.setup(cfg)
        v.activate(v.api(v.admin, "ai/config"))
    v.local_only(v.api(v.admin, "ai/config"))
    login = v.out / "login.txt"
    if not login.exists():
        email = "qa-local-" + secrets.token_hex(4) + "@example.com"
        password = secrets.token_urlsafe(16)
        subprocess.run(
            ["docker", "exec", "-i", "day100-phone-backend-1", "python", "-c", PROVISION],
            input=json.dumps([email, password]).encode(),
            check=True,
        )
        login.write_text(email + "\n" + password + "\n", encoding="utf-8")
    today = v.user()
    local = datetime.now(ZoneInfo("Asia/Shanghai"))
    start = today + timedelta(days=int(local.hour == 23 and local.minute >= 50))
    body = dict(
        title="百日居家力量训练",
        description="在家练习，用实际组数记录进度",
        minutes=25,
        level="入门",
        direction="健身训练",
        outcome="掌握基础动作，养成每周三次的练习习惯",
        resources="徒手与稳定的训练空间",
        start=str(start),
        training={"focus": "全身均衡", "gear": "徒手", "frequency": 3},
    )
    r = v.wait(v.api(v.app, "goals", body))
    if r["status"] == "WAITING_CONFIRMATION":
        out = r["output"]
        assert out["type"] == "approve" and out["verdict"]["passed"] and not out["verdict"]["blocked"]
        assert len(out["tasks"]) == 7 and out["tasks"][0]["workout"]
        assert {"exercise", "routine"} <= {s["kind"] for s in out["tasks"][0]["sources"]}
        r = v.resume(r)
    assert r["status"] == "SUCCESS" and r["output"]["version"] == 1
    print("phone plan approved", start, r["tokens"])


def progress():
    v.local_only(v.console())
    today = v.user()
    gid = v.api(v.app, "goals")[0]["id"]
    path = f"goals/{gid}"
    board = v.api(v.app, path)
    assert board["goal"]["start"] == str(today)
    task = board["tasks"][0]
    brief = v.api(v.app, path + "/brief")
    if not brief["sets"]:
        first = task["workout"][0]
        brief = v.api(
            v.app,
            f"tasks/{task['id']}/sets",
            dict(
                exercise_id=first["exercise_id"],
                number=1,
                value=first["target"],
                effort="适中",
                nonce="phone-qa-set-001",
                revision=task["revision"],
            ),
        )
    assert brief["sets"] == 1 and brief["next"]
    r = v.wait(
        v.api(
            v.app,
            path + "/jobs/assistant",
            dict(nonce="phone-qa-progress", message="我今天训练到哪里了？请告诉我下一项先练哪个。"),
        )
    )
    response = r["output"]
    assert (
        response["brief"]["sets"] == 1
        and response["brief"]["next"]["exercise_id"] == brief["next"]["exercise_id"]
    )
    print("recorded", brief["sets"], "of", brief["total_sets"], "next", brief["next"]["name"])
    v.report(gid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=("prepare", "progress"))
    step = parser.parse_args().step
    connect()
    if step == "prepare":
        prepare()
    else:
        progress()
