"""Unit/integration controls. The HTTP double here is not evidence of model quality."""

import json
from datetime import timedelta
import httpx
import pytest
from sqlalchemy import select
from app import models as m
from app.agents import tools, memory
from app.llm import policy, gateway
from app.core.db import SessionLocal, now
from app.repository import Store
from app.schemas import Verdict, GoalIn
from test_content import editor as editor, login
from test_flow import api
from conftest import signup

A = "/admin/ai"
model = {
    "provider": "local-qwen",
    "model": "local-test",
    "format": "json_schema",
    "label": "本地测试",
    "input_price": 3,
    "output_price": 10,
}


def goal(c):
    return dict(
        start=api(c, "/me")["today"],
        title="零基础学 Python",
        level="入门",
        direction="编程开发",
        resources="电脑",
        minutes=20,
        outcome="交付脚本",
    )


def fixture_post(spec, msgs, **kwargs):
    calls = []
    if kwargs.get("definitions"):
        calls = [
            dict(id="call_1", function=dict(name="get_goal_direction", arguments='{"query":"编程开发"}'))
        ]
    return dict(
        content='{"passed":true,"reason":"符合时间预算"}',
        calls=calls,
        reported=True,
        incoming=30,
        outgoing=8,
    )


def register(c, monkeypatch):
    monkeypatch.setattr(gateway, "post", fixture_post)
    row = api(c, A + "/models", model)
    for test in ("connection", "structured", "tools"):
        assert api(c, A + f"/models/{row['id']}/test", dict(test=test, revision=1))["ok"]
    return row["id"]


def test_admin_only_and_endpoint_enforcement(editor):
    c = editor
    data = api(c, A + "/config")
    assert len(data["agents"]) == len(policy.SHAPES) and len(data["tools"]) >= 14
    for payload in [
        dict(api_key="no"),
        dict(base_url="http://localhost"),
        dict(provider="internal"),
        dict(model="sk-not-allowed"),
    ]:
        api(c, A + "/models", model | payload, status=422)
    remote = api(c, A + "/models", model | dict(provider="openai"))
    api(c, A + f"/models/{remote['id']}/test", dict(test="connection", revision=1), status=409)
    api(c, A + "/routing", dict(mode="openai", default=remote["id"]), "PUT", 409)
    login(c, "operator")
    for path in ("/config", "/calls", "/trace/1", "/prompts/Planning"):
        api(c, A + path, status=403)
    api(c, A + "/models", model, status=403)
    assert api(c, A + "/dashboard")["count"] == 0


def test_model_revision_pinning_and_disable(editor, monkeypatch):
    c = editor
    mid = register(c, monkeypatch)
    rule = dict(mode="openai", default=mid, routes={"Evaluation": mid})
    api(c, A + "/routing", rule | dict(routes={"Bad": mid}), "PUT", 422)
    api(c, A + "/routing", rule, "PUT")
    assert api(c, "/me")["model_source"] == "本地测试"
    api(c, A + "/routing", rule, "PUT", 409)
    with SessionLocal() as db:
        frozen = policy.release(db)
        assert policy.release(db, True)["policy"]["mode"] == "mock"
    api(c, A + f"/models/{mid}", model | dict(revision=1, enabled=False), "PUT", 409)
    api(c, A + f"/models/{mid}", model | dict(revision=1, temperature=0.9), "PUT")
    with SessionLocal() as db:
        assert policy.route(frozen, "Evaluation")["temperature"] == 0.2
        assert policy.route(policy.release(db), "Evaluation")["temperature"] == 0.9
    api(c, A + "/routing", dict(revision=1), "PUT")
    api(c, A + f"/models/{mid}", model | dict(revision=2, enabled=False), "PUT")
    assert api(c, "/me")["mode"] == "mock"


def test_prompt_test_publish_restore_and_pin(editor, monkeypatch):
    c = editor
    mid = register(c, monkeypatch)
    path = A + "/prompts/Evaluation"
    v1 = api(c, path)[0]["body"]
    for text in (v1 + "{{other}}", v1 + "{{schema}}", v1.replace("{{context}}", "")):
        api(c, path, dict(body=text, base=1), status=422)
    assert api(c, path, dict(body="请检查时间和步骤。" + v1, base=1))["version"] == 2
    api(c, path + "/2/publish", {}, status=409)
    r = api(c, "/goals", goal(c))
    assert api(c, path + "/2/test", dict(model_id=mid))["ok"]
    api(c, path + "/2/publish", {})
    api(c, path + "/2/test", dict(model_id=mid), status=409)
    with SessionLocal() as db:
        assert db.get(m.Run, r["id"]).runtime["prompts"]["Evaluation"] == 1
        assert policy.release(db)["prompts"]["Evaluation"] == 2
    assert api(c, path, dict(body=v1, base=2))["version"] == 3
    assert [v["state"] for v in api(c, path)] == ["draft", "published", "archived"]
    assert v1 not in str(api(c, A + "/config")["history"])


def test_integration_events_no_raw_input(editor):
    c = editor
    r = api(c, "/goals", goal(c) | dict(description="private-unique-member-text"))
    rid = r["id"]
    saved = api(c, f"/runs/{rid}/resume", dict(gate=r["output"]["gate"]))
    trace = api(c, A + f"/trace/{rid}")
    assert saved["status"] == "SUCCESS" and trace["summary"]["version"] == 1
    assert trace["active_ms"] and trace["ended"]
    assert {"decision", "tool", "interrupt", "complete", "model", "finish"} <= {
        v["phase"] for v in trace["events"]
    }
    assert any(i.get("route") == "Persist" for i in trace["events"])
    logs = api(c, A + f"/calls?mode=mock&rid={rid}")
    assert logs["total"] > 0 and all(i["run_id"] == rid for i in logs["items"])
    assert "private-unique-member-text" not in json.dumps([trace, logs])
    assert api(c, A + "/dashboard?mode=mock")["count"] >= logs["total"]
    assert api(c, A + "/dashboard?mode=openai")["count"] == 0


def test_tool_schema_and_cms_scope(editor):
    c = editor
    r = api(c, "/goals", goal(c))
    for name, params in (
        ("search_exercises", {"user_id": 1}),
        ("sql", {}),
        ("get_goal_direction", {"query": 123}),
        ("get_goal_direction", {"query": "x", "k": 99}),
    ):
        with pytest.raises(ValueError):
            tools.model_invoke(r["id"], "Analysis", policy.ALLOWED["Analysis"], name, params)
    found = tools.model_invoke(
        r["id"], "Analysis", policy.ALLOWED["Analysis"], "get_goal_direction", {"query": "编程开发"}
    )
    assert found[0]["kind"] == "direction"
    assert tools.invoke(r["id"], "get_goal_direction", id=found[0]["id"], revision=999) == []
    assert tools.invoke(r["id"], "get_exercise_detail", id=found[0]["id"]) == []


def test_user_memory_isolation_and_fallback(editor, monkeypatch):
    c = editor
    r = api(c, "/goals", goal(c))
    api(c, f"/runs/{r['id']}/resume", {})
    msg = "请记住我喜欢晚上练习"
    api(c, "/goals/1/jobs/assistant", dict(message=msg))
    assert any(m["content"] == msg and m["source"] == "用户明确表达" for m in api(c, "/memories"))

    def broken(*_):
        raise httpx.ReadTimeout("no service")

    monkeypatch.setattr(memory, "vectorize", broken)
    assert memory.embed(msg, {"provider": "local-embedding"}) is None
    assert tools.invoke(r["id"], "search_user_memory", query="晚上")[0]["content"] == msg
    signup(c, "another@example.org")
    other = api(c, "/goals", goal(c))
    assert tools.invoke(other["id"], "search_user_memory", query=msg) == []


@pytest.mark.parametrize("restriction", [dict(max_steps=5), dict(max_tools=2), dict(max_calls=1)])
def test_deterministic_limits_no_plan(editor, restriction):
    c = editor
    api(c, A + "/routing", restriction, "PUT")
    r = api(c, "/goals", goal(c))
    assert r["status"] == "FAILED"
    assert not api(c, "/goals/1")["plan"]
    assert "failed_at" in api(c, A + f"/trace/{r['id']}")["summary"]


def test_transport_accounting_policy_and_daily_quota(editor, monkeypatch):
    c = editor
    mid = register(c, monkeypatch)
    api(c, A + "/routing", dict(mode="openai", default=mid, daily_tokens=5000), "PUT")
    with SessionLocal() as db:
        s = Store(db, 1)
        g = s.add(m.Goal, **GoalIn(**(goal(c) | {"start": s.today() - timedelta(days=1)})).model_dump())
        db.flush()
        run = s.add(
            m.Run,
            goal_id=g.id,
            mode="openai",
            kind="plan",
            status="RUNNING",
            runtime=policy.release(db),
            dedup="unit",
            request_id="unit",
        )
        db.commit()
        rid = run.id
    assert gateway.generate(rid, "Evaluation", {}, Verdict, lambda: {})["passed"]
    board = api(c, A + "/dashboard")
    assert board["tokens"] == 38 and board["cost"] == 0.00017 and board["count"] == 1
    spec = policy.route(run.runtime, "Evaluation")
    with pytest.raises(gateway.ModelError, match="今日"):
        gateway.reserve(rid, spec, "Evaluation", 1, run.runtime["policy"], 0, "output", 4980)
    with SessionLocal() as db:
        assert db.scalar(select(m.Call)).metrics["usage"] and db.get(
            m.Run, rid
        ).created_at <= now().replace(tzinfo=None)


def test_daily_cron_and_app_share_inflight_window(editor, monkeypatch):
    from app.services import jobs, plans

    c = editor
    r = api(c, "/goals", goal(c))
    api(c, f"/runs/{r['id']}/resume", {})
    monkeypatch.setattr(jobs, "dispatch", lambda _: None)
    one = api(c, "/goals/1/jobs/daily", dict(nonce="tap"))
    with SessionLocal() as db:
        s = Store(db, 1)
        cron = jobs.submit(s, 1, "daily", key="scheduler")
        assert cron["id"] == one["id"]
        run = db.get(m.Run, one["id"])
        before = db.scalar(select(m.Task.id).order_by(m.Task.id.desc()))
        result = plans.persist(
            s, run, {"asof": str(s.today()), "base": 1, "window": {"limits": {"stale": 30}}}
        )
        assert result == dict(version=1, generated=0)
        assert db.scalar(select(m.Task.id).order_by(m.Task.id.desc())) == before
