"""Labeled prompts. Mock classifier outputs test orchestration contracts only, never semantic accuracy."""

import json
from pathlib import Path
import pytest
from app.agents import orchestrator as o, tools
from app import schemas as s
from app.core.db import SessionLocal
from app.services.dialogues import compress
from app.llm import gateway
from test_flow import api
from test_training import create, ask
from conftest import signup

CASES = json.loads(Path(__file__).with_name("assistant_cases.json").read_text("utf8"))


@pytest.mark.parametrize("item", CASES, ids=[str(i) + "-" + it["topic"] for i, it in enumerate(CASES)])
def test_route_contract(item, monkeypatch):
    structured = s.Intent(topic=item["topic"], when="today", also=item.get("also", [])).model_dump()
    monkeypatch.setattr(gateway, "generate", lambda *args: structured)
    monkeypatch.setattr(o, "emit", lambda *args, **kw: None)
    x = dict(
        rid=1,
        params=dict(message=item["q"]),
        asof="2026-10-01",
        simulated=False,
        history=[],
        has_goal=True,
    )
    state = x | o.classify(x)
    assert state["intent"]["topic"] == item["topic"]
    private = "progress" in item.get("also", []) or item["topic"] in {
        "progress",
        "history",
        "week",
        "plan",
        "adjust",
        "safety",
        "fitness",
        "review",
        "tutorial",
        "video",
    }
    assert o.route(state) == ("ReadPlan" if private else "ConversationContext")
    if item["topic"] in ("identity", "chat", "knowledge", "unsupported", "clarify", "create"):
        monkeypatch.setattr(tools, "invoke", lambda *a, **kw: pytest.fail("unexpected query"))
        assert o.extra(state) == {"context": {}}


def test_threads_and_permissions(user):
    c = user
    thread = api(c, "/conversations", dict(title="第一轮"))
    base = "/conversations/" + str(thread["id"])
    body = dict(message="你好", nonce="abcd1234")
    r = api(c, base + "/messages", body)
    assert r["status"] == "SUCCESS"
    assert api(c, base + "/messages", body)["id"] == r["id"]
    assert api(c, base + "/messages")[0]["output"]["message_id"] == r["id"]
    new = api(c, "/conversations", dict(title="独立会话"))
    assert api(c, f"/conversations/{new['id']}/messages") == []
    api(c, base, dict(title="已改名"), "PATCH")
    assert any(t["title"] == "已改名" for t in api(c, "/conversations"))
    api(c, base, method="DELETE")
    api(c, base + "/messages", status=404)
    assert not api(c, "/runs?kind=assistant")
    signup(c, "tester2@example.com")
    api(c, f"/conversations/{new['id']}/messages", status=404)
    api(c, f"/conversations/{new['id']}/messages", body, status=404)


def test_disjoint_threads_and_downtime(user, monkeypatch):
    create(user)
    a = api(user, "/conversations", dict(goal_id=1, title="a"))
    b = api(user, "/conversations", dict(goal_id=1, title="b"))
    for t in [a, b]:
        response = api(
            user,
            "/goals/1/jobs/assistant",
            dict(message="查看计划", nonce="same", conversation_id=t["id"]),
        )
        assert response["status"] == "SUCCESS"
        assert tools.invoke(response["id"], "get_conversation") == []

    def offline(*a, **k):
        raise TimeoutError

    monkeypatch.setattr(tools, "invoke", offline)
    out = ask(user, "今天安排")
    assert "暂时无法" in out["answer"] and "brief" not in out


def test_long_context_sources():
    summary = []
    for i in range(80):
        summary = compress(
            summary,
            dict(
                message_id=i,
                question="我的时间是两小时" if i == 0 else f"练习题第{i}道",
                topic="chat" if i == 0 else "study",
                answer="练习",
            ),
        )
    assert (
        summary[0]["user_quote"] == "我的时间是两小时"
        and summary[0]["message_id"] == 0
        and len(summary) <= 18
    )


def test_memory_confidence(user):
    from app.agents import memory
    from app.repository import Store

    with SessionLocal() as db:
        row = memory.save(Store(db, 1), "掌握并发", "推断")
        db.commit()
        assert not memory.search(Store(db, 1), "并发", 3)
        ident = row.id
    api(user, f"/memories/{ident}", dict(content="掌握并发", category="knowledge"), "PUT")
    with SessionLocal() as db:
        assert memory.search(Store(db, 1), "并发", 3)[0]["confirmed"]


@pytest.mark.parametrize(
    "text", ["此调整已生效。", "已将明天的学习时间调整为1小时。", "安排已经生效，可以执行。"]
)
def test_no_unconfirmed_change_claim(text):
    state = dict(
        rid=5,
        params={},
        result={"answer": "每天两小时。" + text, "topic": "memory", "question": "我说过多久？"},
    )
    assert o.verify(state)["result"]["answer"] == "每天两小时。"


def test_recall_never_turns_a_proposal_into_evidence(user, monkeypatch):
    c = user
    t = api(c, "/conversations", {"title": "测试"})
    base = f"/conversations/{t['id']}/messages"
    job = api(c, base, {"message": "我的职业是教师"})

    def validate(rid, node, ctx, *args):
        assert node == "Chat" and ctx["conversation"] == []
        assert "我的职业是教师" in ctx["prior_user"]
        assert "未同意" not in str(ctx)
        return {"answer": "你的职业是教师。"}

    monkeypatch.setattr(gateway, "generate", validate)
    state = dict(
        rid=job["id"],
        intent=s.Intent(topic="memory", when="today").model_dump(),
        simulated=True,
        params=dict(message="职业是什么？"),
        has_goal=False,
        history=[dict(question="我的职业是教师", answer="未同意的建议", topic="create")],
        digest=[
            dict(message_id=1, topic="create", user_quote="曾学英语", assistant_excerpt="未同意的建议")
        ],
    )
    assert o.respond(state)["result"]["answer"] == "你的职业是教师。"
