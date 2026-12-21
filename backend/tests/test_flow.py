from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import httpx
import pytest
from pydantic import ValidationError
from app import models as m, workers
from app.repository import Store
from app.services import jobs
from app.core.db import SessionLocal
from app.core.config import settings as cfg
from app.agents import tools, workflows
from app.llm import gateway
from app.schemas import Verdict
from conftest import signup


def api(c, path, body=None, method=None, status=200):
    r = c.request(method or ("POST" if body is not None else "GET"), "/api/v1" + path, json=body)
    assert r.status_code == status, r.text[:300]
    return r.json()["data"]


@pytest.fixture
def active(user):
    day = api(user, "/me")["today"]
    payload = {
        "title": "Java 转型 AI 应用开发",
        "level": "Java",
        "description": "独立部署",
        "direction": "编程开发",
        "outcome": "可运行的项目",
        "minutes": 60,
        "start": day,
    }
    run = api(user, "/goals", payload)
    assert run["id"] == api(user, "/goals", payload)["id"]
    assert run["output"]["type"] == "approve"
    confirmed = api(user, f"/runs/{run['id']}/resume", {})
    assert confirmed["status"] == "SUCCESS", confirmed
    return user


def test_permissions_sse_tools(active):
    run = api(active, "/runs?gid=1")[-1]
    rid = run["id"]
    log = api(active, f"/runs/{rid}")
    first = log["events"][0]["id"]
    assert log["tokens"] == 0 and log["calls"]
    raw = active.get(f"/api/v1/runs/{rid}/events", headers={"Last-Event-ID": str(first)})
    assert "event: progress" in raw.text and f"id: {first}\n" not in raw.text and "SUCCESS" in raw.text
    with pytest.raises(ValidationError):
        tools.invoke(rid, "get_daily_tasks", user_id=2)
    signup(active, "other@example.com")
    for url in ("/goals/1", "/goals/1/versions/1", f"/runs/{rid}", f"/runs/{rid}/events"):
        api(active, url, status=404)
    api(active, "/tasks/1", {"revision": 0}, "PATCH", 404)
    assert not api(active, "/memories")
    assert not api(active, "/runs")


def test_execution(active):
    c = active
    board = api(c, "/goals/1")
    today = board["today"]
    task = board["tasks"][0]
    link = "/tasks/" + str(task["id"])
    api(c, link, {"revision": 0, "status": "IN_PROGRESS"}, "PATCH")
    api(c, link, {"revision": 0, "status": "SKIPPED"}, "PATCH", 409)
    api(c, link, {"revision": 1, "status": "COMPLETED", "actual": 22, "note": "已实现"}, "PATCH")
    diary = dict(day=today, completed="练习", actual=30, difficulty="时间紧", score=4, available=25)
    r = api(c, "/goals/1/checkins", diary)
    assert r["status"] == "SUCCESS" and r["output"]["suggestion"]
    assert api(c, "/goals/1/checkins", diary)["id"] == r["id"]
    review = api(c, "/goals/1/jobs/review", {})
    assert review["status"] == "WAITING_CONFIRMATION", review
    assert review["output"]["diff"]["old_minutes"] > review["output"]["diff"]["new_minutes"]
    data = api(c, "/goals/1")
    assert data["week"]["actual"] == 30 and data["week"]["delta"] == -30 and data["week"]["rate"] == 50
    assert data["reviews"][0]["stats"]["done"] == 1
    assert api(c, f"/runs/{review['id']}/resume", {"version": 1})["status"] == "SUCCESS"
    data = api(c, "/goals/1")
    assert data["plan"]["number"] == 2 and data["tasks"][0]["status"] == "COMPLETED"
    assert api(c, "/goals/1/versions/1")["number"] == 1
    assert len(data["versions"]) == 2
    assert any(x["content"] == "时间紧" for x in api(c, "/memories"))


def test_concurrent_adjustment(active):
    proposals = [api(active, "/goals/1/jobs/review", {"minutes": n, "nonce": str(n)}) for n in (30, 40)]

    def approve(r):
        return active.post(f"/api/v1/runs/{r['id']}/resume", json={"version": 1})

    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(approve, proposals))
    assert sum(r.status_code == 200 and r.json()["data"]["status"] == "SUCCESS" for r in responses) == 1
    assert len(api(active, "/goals/1")["versions"]) == 2


def test_schedule(active):
    with SessionLocal() as db:
        s = Store(db, 1)
        s.profile.reminder = "00:00"
        db.commit()
    workers.tick()
    workers.tick()
    assert len(api(active, "/goals/1")["notices"]) == 1
    assert len([r for r in api(active, "/runs") if r["kind"] == "daily"]) == 1
    with SessionLocal() as db:
        s = Store(db, 1)
        r = jobs.submit(s, 1, "daily", key="later", day=s.today() + timedelta(1))
        assert r["output"]["generated"] == 2
        assert jobs.submit(s, 1, "daily", key="later", day=s.today() + timedelta(1))["id"] == r["id"]
        assert len(s.rows(m.Task)) == 16


def test_graph_retry(user, monkeypatch):
    original = jobs.execute
    calls = []

    def flaky(run):
        calls.append(run.id)
        if len(calls) == 1:
            raise TimeoutError()
        return original(run)

    monkeypatch.setattr(jobs, "execute", flaky)
    day = api(user, "/me")["today"]
    run = api(user, "/goals", dict(start=day, title="新目标", direction="学习", minutes=30))
    assert len(calls) == 2 and run["status"] == "WAITING_CONFIRMATION"
    assert api(user, "/runs/1/cancel", {})["status"] == "CANCELLED"
    assert workflows.evaluate_route({"verdict": {"passed": False}, "fixes": 2}) == "Planning"
    assert workflows.evaluate_route({"verdict": {"passed": False}, "fixes": 3}) == "HumanApproval"


def test_gateway_timeout(user, monkeypatch):
    with SessionLocal() as db:
        s = Store(db, 1)
        g = s.add(
            m.Goal,
            title="示例",
            description="",
            direction="",
            level="",
            outcome="",
            resources="",
            minutes=20,
            difficulties="",
            start=s.today(),
        )
        r = s.add(
            m.Run, goal_id=g.id, status="RUNNING", request_id="x", dedup="y", mode="openai", kind="plan"
        )
        db.commit()
    calls = []

    def failing(*args, **kwargs):
        calls.append(1)
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(cfg, "llm_provider", "openai")
    monkeypatch.setattr(cfg, "llm_max_retries", 1)
    monkeypatch.setattr(httpx, "post", failing)
    with pytest.raises(gateway.Transient):
        gateway.generate(r.id, "Evaluation", {}, Verdict, dict)
    assert len(calls) == 2
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(401))
    with pytest.raises(gateway.ModelError):
        gateway.generate(r.id, "Evaluation", {}, Verdict, dict)
    with SessionLocal() as db:
        assert db.query(m.Call).count() == 3


def test_chat_adjust_reject(active):
    r = api(active, "/goals/1/jobs/assistant", {"message": "帮我调整未来一周的计划"})
    assert r["status"] == "SUCCESS" and r["output"]["proposal_id"]
    p = api(active, "/runs/" + str(r["output"]["proposal_id"]))
    assert p["status"] == "WAITING_CONFIRMATION"
    assert api(active, f"/runs/{p['id']}/resume", {"accept": False, "version": 1})["output"]["rejected"]
    assert api(active, "/goals/1")["plan"]["number"] == 1


def test_deferral_and_skip(active):
    from datetime import date

    board = api(active, "/goals/1")
    today = date.fromisoformat(board["today"])
    day = str(today + timedelta(8))
    api(
        active,
        "/tasks/1",
        {"revision": 0, "status": "DEFERRED", "postponed_to": str(today + timedelta(1))},
        "PATCH",
        409,
    )
    old = api(active, "/tasks/1", {"revision": 0, "status": "DEFERRED", "postponed_to": day}, "PATCH")
    assert old["postponed_to"] == day
    moved = api(active, "/goals/1/tasks?day=" + day)
    assert moved[0]["title"] == board["tasks"][0]["title"] and moved[0]["status"] == "PENDING"
    assert api(active, "/tasks/2", {"revision": 0, "status": "SKIPPED"}, "PATCH")["status"] == "SKIPPED"
    api(active, "/tasks/2", {"revision": 1, "link": "javascript:void(0)"}, "PATCH", 422)


def test_memory_lifecycle(active):
    data = api(active, "/memories", {"content": "晚上练习 Python"})
    assert api(active, "/memories", {"content": "晚上练习 Python"})["id"] == data["id"]
    path = "/memories/" + str(data["id"])
    assert api(active, path, {"content": "喜欢先写测试"}, "PUT")["source"] == "用户修订"
    assert any(
        m["content"] == "喜欢先写测试" for m in tools.invoke(1, "search_user_memory", query="先写测试")
    )
    api(active, path, method="DELETE")
    assert not any(m["id"] == data["id"] for m in api(active, "/memories"))


def test_preference_triggers_proposal(active):
    profile = api(active, "/me")
    profile.update(minutes=20, weekend=20, timezone="Asia/Tokyo")
    api(active, "/me", profile, "PUT")
    r = next(r for r in api(active, "/runs") if r["kind"] == "review")
    assert r["status"] == "WAITING_CONFIRMATION"
    assert max(r["output"]["window"]["limits"].values()) == 20
    assert api(active, "/goals/1")["plan"]["number"] == 1
    api(active, f"/runs/{r['id']}/resume", {"version": 1, "gate": "expired"}, status=409)
    assert (
        api(active, f"/runs/{r['id']}/resume", {"version": 1, "gate": r["output"]["gate"]})["status"]
        == "SUCCESS"
    )


def test_evaluator_retry_then_human(user, monkeypatch):
    original = gateway.generate

    def reject(rid, node, context, shape, mock):
        if node == "Evaluation":
            return {"passed": False, "reason": "需要复核验收难度"}
        return original(rid, node, context, shape, mock)

    monkeypatch.setattr(gateway, "generate", reject)
    r = api(
        user,
        "/goals",
        dict(
            title="备考英语",
            direction="学习",
            level="初级",
            description="练习听力",
            outcome="听懂节目",
            minutes=40,
            start=api(user, "/me")["today"],
        ),
    )
    assert r["status"] == "WAITING_CONFIRMATION"
    assert not r["output"]["verdict"]["passed"]
    assert len([c for c in api(user, "/runs/1")["calls"] if c["node"] == "Planning"]) == 3
    assert api(user, "/runs/1/resume", {"version": 0})["status"] == "SUCCESS"


def test_no_adjustment_and_summary(active):
    for tid in (1, 2):
        api(active, f"/tasks/{tid}", {"revision": 0, "status": "COMPLETED", "actual": 30}, "PATCH")
    r = api(active, "/goals/1/jobs/review", {})
    assert r["status"] == "SUCCESS" and not r["output"]["report"]["adjust"]
    assert api(active, "/goals/1/jobs/summary", {})["output"]["result"]
    assert api(active, "/goals/1")["goal"]["summary"]["evidence"]


def test_safety_and_request_limit(user):
    r = api(
        user,
        "/goals",
        dict(title="极端节食", direction="自定义", minutes=30, start=api(user, "/me")["today"]),
    )
    assert r["status"] == "FAILED" and "安全" in r["error"]
    for _ in range(14):
        api(user, "/auth/login", {}, status=422)
    api(user, "/auth/login", {}, status=429)


def test_replay_stale_decision(user):
    r = api(
        user,
        "/goals",
        dict(title="学习外语", direction="学习", minutes=30, start=api(user, "/me")["today"]),
    )
    old = r["output"]["gate"]
    current = api(user, "/runs/1/resume", {"answer": "零基础，每日听写", "gate": old})
    assert current["output"]["gate"] != old
    with SessionLocal() as db:
        run = db.get(m.Run, 1)
        run.decision = {"gate": old, "accept": True, "version": 0}
        # Simulate a crash just after checkpointing the next gate.
        status, value = jobs.execute(run)
        assert status == "WAITING_CONFIRMATION" and value["type"] == "approve"
        assert db.query(m.Plan).count() == 0
