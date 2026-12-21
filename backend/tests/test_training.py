from datetime import date, timedelta
import json

import httpx
import pytest

from app.core.config import settings
from app.fitness import program
from app.content_repository import catalog
from app.core.db import SessionLocal
from app.llm import gateway
from app.repository import Store
from conftest import signup
from test_flow import api


def create(c, **prefs):
    day = api(c, "/me")["today"]
    goal = dict(
        title="百日力量练习",
        direction="健身训练",
        level="入门",
        outcome="学会规范动作",
        training=prefs,
        minutes=25,
        start=day,
    )
    run = api(c, "/goals", goal)
    assert run["status"] == "WAITING_CONFIRMATION", run
    assert len(run["output"]["tasks"]) == 7
    assert api(c, f"/runs/{run['id']}/resume", {})["status"] == "SUCCESS"
    return run["goal_id"]


@pytest.fixture
def fit(user):
    create(user)
    return user


def ask(c, text, gid=1):
    r = api(c, f"/goals/{gid}/jobs/assistant", dict(message=text))
    assert r["status"] == "SUCCESS", r
    return r["output"]


def log(b, **patch):
    row = b["next"]
    return (
        dict(
            exercise_id=row["exercise_id"],
            value=row["target"],
            number=row["done"] + 1,
            effort="适中",
            nonce=f"exercise-{row['task_id']}-{row['revision']}",
            revision=row["revision"],
        )
        | patch
    )


def test_sets_and_coach(fit):
    c = fit
    message = "我今天训练到哪里了？"
    first = ask(c, message)
    b = first["brief"]
    assert b["phase"]["title"] == "动作入门" and b["version"] == 1
    assert b["sets"] == 0 and "原地踏步" in first["action"]
    tid = b["next"]["task_id"]
    path = f"/tasks/{tid}/sets"
    api(c, path, log(b, exercise_id="bodyweight-squat"), status=409)
    api(c, path, log(b, kg=25), status=422)
    api(c, f"/tasks/{tid}", dict(revision=0, status="COMPLETED"), "PATCH", 409)
    payload = log(b, value=180)
    after = api(c, path, payload)
    assert api(c, path, payload) == after
    api(c, path, log(b, nonce="changed-123"), status=409)
    assert after["sets"] == 1 and after["next"]["exercise_id"] == "arm-circles"
    b = api(c, path + "/" + str(after["last_set"]) + "?revision=1", method="DELETE")
    assert b["sets"] == 0
    for _ in range(3):
        b = api(c, path, log(b))
    reply = ask(c, message)
    assert reply["brief"]["sets"] == 3 and "徒手深蹲" in reply["action"] and "2/2" in reply["action"]
    assert reply["brief"]["rows"][2]["records"][0]["value"] == 6
    assert ask(c, "这个动作怎么做？")["exercise_id"] == "bodyweight-squat"
    assert ask(c, "明天练什么？")["brief"]["recovery"]
    assert ask(c, "昨天练什么？")["brief"]["index"] == 0
    assert not ask(c, "请不要调整计划")["propose"]
    safety = ask(c, "膝盖疼，帮我调整计划")
    assert not safety["exercise_id"] and not safety["propose"] and "停止" in safety["answer"]
    while b["next"]:
        b = api(c, path, log(b, actual=19 if b["sets"] + 1 == b["total_sets"] else None))
    assert b["done"] == len(b["rows"]) and b["actual"] == 19 and b["sets"] == b["total_sets"]
    assert "打卡" in ask(c, message)["action"]
    board = api(c, "/goals/1")
    assert board["stats"]["done"] == 1 and board["stats"]["actual"] == 19
    hist = api(c, "/goals/1/training")
    assert hist["sessions"] == 1 and hist["sets"] == b["sets"]
    r = api(
        c,
        "/goals/1/checkins",
        dict(day=b["day"], completed="按实完成", actual=19, score=4, available=15),
    )
    assert "实记" in r["output"]["achievements"]
    api(
        c,
        path + "/" + str(b["last_set"]) + "?revision=" + str(b["rows"][0]["revision"]),
        method="DELETE",
        status=409,
    )
    assert "已打卡" in ask(c, message)["action"]


def test_isolation_and_review(fit):
    b = api(fit, "/goals/1/brief")
    tid = b["next"]["task_id"]
    path = f"/tasks/{tid}/sets"
    for _ in range(2):
        b = api(fit, path, log(b, effort="吃力"))
    assert "休息" in ask(fit, "先练哪个")["action"]
    proposal = ask(fit, "帮我调整未来计划，每天改为 15 分钟")
    review = api(fit, "/runs/" + str(proposal["proposal_id"]))
    assert review["status"] == "WAITING_CONFIRMATION"
    assert all(t["minutes"] <= 15 for t in review["output"]["tasks"])
    assert any("轻量" in t["title"] for t in review["output"]["tasks"])
    assert api(fit, "/goals/1/brief")["version"] == 1
    assert api(fit, f"/runs/{review['id']}/resume", dict(version=1))["status"] == "SUCCESS"
    now = api(fit, "/goals/1/brief")
    assert now["version"] == 2 and now["sets"] == 2
    api(fit, f"/tasks/{tid}", dict(revision=2, status="SKIPPED"), "PATCH")
    assert ask(fit, "训练进度")["brief"]["next"] is None
    assert api(fit, "/goals/1/training")["sets"] == 2
    create(fit, focus="核心")
    assert ask(fit, "训练进度", 2)["brief"]["sets"] == 0
    signup(fit, "other@example.com")
    for p in ["/goals/1/brief", "/goals/1/training"]:
        api(fit, p, status=404)
    api(fit, path, log(b), status=404)
    assert not api(fit, "/runs?kind=assistant&gid=1")


def test_previous_session_and_early_end(fit, monkeypatch):
    b = api(fit, "/goals/1/brief")
    day = date.fromisoformat(b["day"])
    assert "没有找到" in ask(fit, "上次训练做了什么？")["answer"]
    tid = b["next"]["task_id"]
    for value in (220, 45, 5):
        b = api(fit, f"/tasks/{tid}/sets", log(b, value=value))
    api(
        fit,
        "/goals/1/checkins",
        dict(day=b["day"], completed="尚未结束", actual=2, score=4, available=25),
        status=409,
    )
    api(fit, f"/tasks/{tid}", dict(revision=3, status="SKIPPED", actual=7, note="时间不足"), "PATCH")
    assert api(fit, "/goals/1/training")["sessions"] == 0
    monkeypatch.setattr(Store, "today", lambda self: day + timedelta(2))
    reply = ask(fit, "上次深蹲做了多少次？")
    assert reply["brief"]["day"] == str(day) and "5 次" in reply["answer"]
    assert "没有找到" in ask(fit, "上次哑铃弯举多少公斤？")["answer"]
    assert ask(fit, "今天训练到哪里了")["brief"]["sets"] == 0


def test_recovery_checkin(fit, monkeypatch):
    day = date.fromisoformat(api(fit, "/me")["today"]) + timedelta(1)
    monkeypatch.setattr(Store, "today", lambda self: day)
    body = dict(day=str(day), completed="恢复记录", score=4, actual=2, available=25)
    api(fit, "/goals/1/checkins", body | {"recovery_revision": 1}, status=409)
    result = api(fit, "/goals/1/checkins", body | {"recovery_revision": 0})
    assert result["status"] == "SUCCESS"
    b = api(fit, "/goals/1/brief")
    assert b["recovery"] and b["checked"] and b["done"] == 1 and b["sets"] == 0 and b["actual"] == 2
    assert "恢复日" in ask(fit, "今天练什么？")["answer"]


def test_rate_quota_per_signed_account(user, monkeypatch):
    monkeypatch.setattr(settings, "requests_per_minute", 1)
    api(user, "/me")
    api(user, "/me", status=429)
    signup(user, "next@example.com")
    api(user, "/me")
    api(user, "/me", status=429)


def test_real_gateway_context(fit, monkeypatch):
    b = api(fit, "/goals/1/brief")
    api(fit, f"/tasks/{b['next']['task_id']}/sets", log(b, value=196))
    ask(fit, "如何做深蹲")
    prompts = []

    def response(url, **kwargs):
        context = json.loads(kwargs["json"]["messages"][1]["content"])
        prompts.append(context)
        data = (
            {"topic": "progress", "when": "today"}
            if len(prompts) == 1
            else {"answer": "先完成手臂画圈，留意肩膀放松。"}
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(data)}}]})

    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(gateway.httpx, "post", response)
    out = ask(fit, "今天我练到哪了？")
    assert len(prompts) == 2
    assert prompts[1]["conversation"][-1]["question"] == "如何做深蹲"
    facts = prompts[1]["facts"]
    assert facts["brief"]["rows"][0]["records"][0]["value"] == 196
    assert facts["brief"]["objective"] and facts["brief"]["phase"] and facts["week"]
    assert "手臂" in out["answer"] and out["exercise_id"] == "arm-circles"


@pytest.mark.parametrize("focus", ["上肢", "下肢", "核心", "全身均衡"])
@pytest.mark.parametrize("gear", ["哑铃", "长弹力带", "徒手"])
def test_schedule(focus, gear):
    day = date(2026, 1, 1)
    for cap in [0, 5, 10, 15, 20, 25, 60]:
        limits = {str(day + timedelta(i)): cap for i in range(100)}
        goal = dict(
            start=str(day), training=dict(frequency=2, focus=focus, gear=gear, standing_only=True)
        )
        with SessionLocal() as db:
            tasks = program.tasks(goal, limits, db=db)
            exercises = catalog(db)
        assert len(tasks) == (100 if cap else 0)
        for t in tasks:
            assert t["minutes"] <= cap
            ids = [r["exercise_id"] for r in t["workout"]]
            assert not ids or (len(ids) == len(set(ids)) and ids[0] == "marching-in-place")
            assert all(
                exercises[k].gear in (gear, "徒手", "墙面")
                and k not in ("glute-bridge", "knee-plank", "bird-dog", "dead-bug")
                for k in ids
            )
